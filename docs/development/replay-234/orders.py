"""Worker for run.py. Use a fresh interpreter for each archived server."""

import json
import os
import sqlite3
import sys
from pathlib import Path

MODES = {"manual": "manual-orders", "sandbox": "orders"}
EMAIL = "member@test.com"
MANIFEST = Path("../orders.json")


def data(response):
    assert response.status_code == 200, (response.request.url.path, response.status_code)
    return response.json()["data"]


def issue(client, admin, user):
    from app.tests.test_marketing import create_campaign, publish

    for index, value in enumerate(({"days": 1, "units": 1}, {"percent_off": 20})):
        campaign = create_campaign(
            client, admin, code=f"legacy_{index}", activity_type="membership_discount",
            reward_type="coupon", reward_value={"kind": "discount", **value},
        )
        publish(client, admin, campaign["id"])
        path = f"/api/v1/marketing/campaigns/{campaign['id']}/claim"
        claim = data(client.post(path, headers=user, json={"idempotency_key": f"claim-old-{index}"}))
        assert claim["status"] == "granted"


def snapshot(db):
    for table in ("commerce_manual_ledger", "commerce_ledger", "commerce_payments"):
        assert db.execute(f"select count(*) from {table}").fetchone() == (0,), table
    return [
        db.execute(f"select order_no, amount_cents, status from {table} order by id").fetchall()
        for table in ("commerce_manual_orders", "commerce_orders")
    ]


def page_lists(db, records, member, operator):
    """Project only fields used by the three views, keeping absent fields absent."""
    def project(rows):
        result = []
        for index, label in enumerate(("legacy", "valid"), start=1):
            code = records[label]
            item = rows[code]
            owner, = db.execute("select user_id from marketing_coupons where code = ?", (code,)).fetchone()
            assert owner is not None, "expected a member-bound coupon"
            value = item["value"]
            row = {
                "id": index, "code": label.upper(), "kind": item["kind"], "status": item["status"],
                "value": {k: value[k] for k in ("kind", "percent_off", "days", "units") if k in value},
            }
            if "user_id" in item:
                if item["user_id"] is not None:
                    assert item["user_id"] == owner
                row["user_id"] = 101 if item["user_id"] is not None else None
            result.append(row)
        return result

    return {"member": project(member), "operator": project(operator)}


def replay(client, admin, user, db, seed):
    def coupons(headers, prefix=""):
        path = f"/api/v1{prefix}/marketing/coupons"
        return {item["code"]: item for item in data(client.get(path, headers=headers))}

    if seed:
        issue(client, admin, user)
        items = coupons(user)
        assert len(items) == 2 and all(c["status"] == "active" for c in items.values())
        records = {}
        for code, item in items.items():
            if "percent_off" in item["value"]:
                assert item["value"]["percent_off"] == 20
                records["valid"] = code
            else:
                assert item["value"] == {"kind": "discount", "days": 1, "units": 1}
                records["legacy"] = code
        assert set(records) == {"legacy", "valid"}
    else:
        records = json.loads(MANIFEST.read_text())
        legacy, valid = records["legacy"], records["valid"]
        assert [len(rows) for rows in snapshot(db)] == [1, 1]
    pages = {}
    failed = False
    for mode, route in MODES.items():
        data(client.put("/api/v1/admin/commerce/config", headers=admin, json={"payment_mode": mode}))
        url = "/api/v1/commerce/" + route

        def order(key, **fields):
            payload = {"sku": "vip_monthly", "idempotency_key": key + "-" + mode, **fields}
            return client.post(url, headers=user, json=payload)

        if seed:
            old = data(order("original"))
            assert old["amount_cents"] == 1900
            records[mode] = old["order_no"]
            continue

        def verify_original():
            original = data(client.get(url + "/" + records[mode], headers=user))
            assert original["order_no"] == records[mode]
            assert original["amount_cents"] == 1900 and original["discount_cents"] == 0

        verify_original()
        before = snapshot(db)
        member_rows = coupons(user)
        admin_rows = coupons(admin, "/admin")
        if os.environ.get("REPLAY_234_PAGES"):
            pages[mode] = page_lists(db, records, member_rows, admin_rows)
        visible = member_rows[legacy]["status"]
        operator = admin_rows[legacy]["status"]
        bad = order("missing-percent", coupon_code=legacy)
        retry = order("missing-percent", coupon_code=legacy)
        assert retry.status_code == bad.status_code and retry.json()["code"] == bad.json()["code"]
        assert snapshot(db) == before
        updated = coupons(user)[legacy]
        after = updated["status"]
        assert after not in ("locked", "used")
        assert not any(updated[key] for key in ("locked_at", "locked_until", "locked_ref", "used_at"))
        print(mode, "legacy:", visible, operator, bad.status_code, bad.json()["code"], after)
        # A new UI or compensation policy still needs separate review.
        if (
            not visible or visible == "active" or not after or after == "active"
            or bad.status_code not in (400, 409, 422) or not bad.json()["code"]
        ):
            failed = True

        good = data(order("valid-percent", coupon_code=valid))
        assert good["amount_cents"] == 1520 and good["discount_cents"] == 380
        assert good["coupon_code"] == valid and coupons(user)[valid]["status"] == "locked"
        same = data(order("valid-percent", coupon_code=valid))
        assert same["order_no"] == good["order_no"]
        data(client.post(url + "/" + good["order_no"] + "/cancel", headers=user))
        released = coupons(user)[valid]
        assert released["status"] == "active"
        assert not any(released[key] for key in ("locked_at", "locked_until", "locked_ref"))
        verify_original()
        assert sum(map(len, snapshot(db))) == sum(map(len, before)) + 1
        print(mode, "control: 1900 - 380 = 1520, retry same order, canceled and released")
    if seed:
        assert [len(rows) for rows in snapshot(db)] == [1, 1]
        MANIFEST.write_text(json.dumps(records))
    elif pages:
        Path("../pages.json").write_text(json.dumps(pages), encoding="utf-8")
    return failed


def main():
    if not __debug__ or not sys.flags.isolated or sys.argv[1:] not in (["seed"], ["check"]):
        sys.exit("Use run.py to create a temporary test fixture.")
    database = Path.cwd().parent / "fixture.sqlite"
    assert database.is_file() and os.environ["DATABASE_URL"] == "sqlite:///" + database.as_posix()
    assert os.environ["ENVIRONMENT"] == "test"
    sys.path.insert(0, str(Path.cwd()))
    from fastapi.testclient import TestClient
    from app.config import Settings
    from app.main import create_app
    from app.seed import seed
    from app.tests.conftest import login
    from app.tests.test_marketing import h, member

    initial = sys.argv[1] == "seed"
    settings = Settings(
        _env_file=None, environment="test", auth_password_only=False, auth_email_domains="",
        mail_console=True, registration_open=True, admin_email="admin@test.com",
        admin_password="Admin2028", volc_api_key="",
    )
    assert settings.database_url == os.environ["DATABASE_URL"]
    app = create_app(settings)
    if initial:
        with app.state.session_factory() as session:
            seed(session, settings, echo=lambda *_: None)
            session.commit()
    with TestClient(app) as client, sqlite3.connect(database) as db:
        admin = h(login(client, settings.admin_email, settings.admin_password)["access_token"])
        account = member(client, admin, EMAIL) if initial else login(client, EMAIL, "Friend2028")
        failed = replay(client, admin, h(account["access_token"]), db, initial)
        assert not db.execute("pragma foreign_key_check").fetchall()
        assert db.execute("pragma integrity_check").fetchall() == [("ok",)]
        print("SQLite revision:", db.execute("select version_num from alembic_version").fetchone()[0])
    app.state.engine.dispose()
    return 3 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
