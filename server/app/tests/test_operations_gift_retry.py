from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest

from app.models import CommerceProduct, User
from app.models.operations import CommerceManualLedger, CommerceManualOrder, GiftReceipt
from app.models.system import Audit
from app.routers import operations
from app.tests.conftest import login
from app.tests.test_operations import h, member

URL = "/api/v1/admin/commerce/manual-orders/gift"


@pytest.mark.parametrize("sku,account", [("vip_monthly", "membership"), ("study-pack", "token")])
def test_gift_retry(client, monkeypatch, sku, account):
    headers = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    recipient = h(member(client, headers)["access_token"])
    session = client.app.state.session_factory
    with session() as db:
        uid = db.query(User).filter_by(email="manual@test.com").one().id
        actor = db.query(User).filter_by(email="admin@test.com").one().id
        if account == "token":
            db.add(
                CommerceProduct(
                    sku=sku,
                    kind="token",
                    title="学习包",
                    price_cents=500,
                    token_units=500,
                    token_valid_days=7,
                    active=1,
                )
            )
            db.commit()
    payload = dict(user_id=uid, sku=sku)

    def post(**changes):
        return client.post(URL, headers=headers, json=payload | changes)

    def assert_upgrade_required(response):
        assert response.status_code == 400
        assert response.json()["detail"] == "gift_client_upgrade_required"
        assert "刷新" in response.json()["message"]

    assert_upgrade_required(post())
    assert_upgrade_required(post(expected_version=1))
    payload["request_id"] = str(uuid4())
    assert_upgrade_required(post())
    for invalid in (None, False, 0, "1"):
        assert post(expected_version=invalid).status_code == 400
    with session() as db:
        assert db.query(GiftReceipt).count() == 0
        assert db.query(CommerceManualOrder).filter_by(user_id=uid).count() == 0
        assert db.query(Audit).filter_by(action="admin.commerce.manual.gift").count() == 0
    payload["expected_version"] = 1

    def fail(*args, **kwargs):
        raise RuntimeError("audit failure")

    with monkeypatch.context() as patch:
        patch.setattr(operations, "audit", fail)
        with pytest.raises(RuntimeError, match="audit failure"):
            post()
    with session() as db:
        assert db.get(GiftReceipt, payload["request_id"]) is None
        assert not db.query(CommerceManualOrder).filter_by(user_id=uid).count()
        assert db.get(User, uid).vip_until is None
    barrier = Barrier(2)

    def submit():
        barrier.wait(timeout=10)
        result = post()
        assert result.status_code == 200, result.text
        return result.json()["data"]["order_no"]

    with ThreadPoolExecutor(2) as pool:
        futures = [pool.submit(submit) for _ in range(2)]
        a, b = [future.result(timeout=30) for future in futures]
    assert a == b == post().json()["data"]["order_no"]
    path = URL + "/" + payload["request_id"]
    assert (
        client.get(path, headers=headers, params={"user_id": uid}).json()["data"]["order_no"] == a
    )
    assert client.get(path, headers=recipient, params={"user_id": uid}).status_code == 403
    assert client.get(path, headers=headers, params={"user_id": actor}).status_code == 404
    assert post(note="另一份授权").status_code == 409
    assert post(user_id=actor).status_code == 409
    with session() as db:
        order = db.query(CommerceManualOrder).filter_by(user_id=uid).one()
        assert order.order_no == a
        binding = order.idempotency_key
        assert (
            db.query(CommerceManualLedger).filter_by(order_id=order.id, account=account).count()
            == 1
        )
        audit = db.query(Audit).filter_by(action="admin.commerce.manual.gift", user_id=uid).one()
        assert audit.actor_id == actor and audit.detail == a
    assert (
        client.post(
            "/api/v1/commerce/manual-orders",
            headers=recipient,
            json={"idempotency_key": binding, "sku": sku},
        ).status_code
        == 409
    )
    assert post(request_id=str(uuid4())).json()["data"]["order_no"] != a
    other = h(member(client, headers, "other-admin@test.com")["access_token"])
    with session.begin() as db:
        second = db.query(User).filter_by(email="other-admin@test.com").one()
        second.role = "admin"
        second_id = second.id
        product = db.query(CommerceProduct).filter_by(sku=sku).one()
        product.active = 0
        product.version += 1
    assert post().json()["data"]["order_no"] == a
    assert client.get(path, headers=other, params={"user_id": uid}).status_code == 404
    assert client.post(URL, headers=other, json=payload).status_code == 409
    action = "admin.commerce.manual.gift"
    with session.begin() as db:
        db.add(Audit(action=action, actor_id=second_id, user_id=uid, detail=a))
    # A duplicate, a reassigned audit and a missing audit all fail closed.
    for removed_actor in (None, actor, second_id):
        if removed_actor is not None:
            with session.begin() as db:
                db.query(Audit).filter_by(action=action, detail=a, actor_id=removed_actor).delete()
        conflict = client.get(path, headers=headers, params={"user_id": uid})
        assert conflict.status_code == 409
        assert conflict.json()["detail"] == "gift_receipt_inconsistent"
        assert client.get(path, headers=other, params={"user_id": uid}).status_code == 404
        assert post().status_code == 409


def test_receipt_downgrade_guard(tmp_path, monkeypatch):
    from pathlib import Path

    from alembic.config import Config
    from sqlalchemy import create_engine

    from alembic import command

    root = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + (tmp_path / "receipts.sqlite").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    command.upgrade(config, "ba873ad1cd25")
    command.downgrade(config, "-1")
    command.upgrade(config, "ba873ad1cd25")
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.exec_driver_sql("INSERT INTO commerce_gift_receipts VALUES ('key','digest','order')")
    with pytest.raises(RuntimeError, match="拒绝降级"):
        command.downgrade(config, "-1")
    with engine.connect() as conn:
        assert (
            conn.exec_driver_sql("SELECT request_id FROM commerce_gift_receipts").scalar_one()
            == "key"
        )
        assert (
            conn.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one()
            == "ba873ad1cd25"
        )
    engine.dispose()


@pytest.mark.parametrize(
    "damage", ["audit", "duplicate", "receipt", "recipient", "fingerprint", "legacy", "amount"]
)
def test_gift_lost_response_remains_pending(client, damage):
    admin = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    member(client, admin)
    other = h(member(client, admin, "observer@example.com")["access_token"])
    session = client.app.state.session_factory
    with session.begin() as db:
        uid = db.query(User).filter_by(email="manual@test.com").one().id
        second = db.query(User).filter_by(email="observer@example.com").one()
        second.role = "admin"
        other_id = second.id
    key = str(uuid4())
    data = dict(user_id=uid, request_id=key, sku="vip_monthly", expected_version=1)

    def read(headers, request_id=key, target=uid):
        return client.get(f"{URL}/{request_id}", headers=headers, params={"user_id": target})

    unknown = read(other, str(uuid4()))
    assert unknown.status_code == 404
    assert unknown.json()["detail"] == "gift_receipt_unverified"
    assert "不存在" not in unknown.json()["message"]
    assert read(admin).json() == unknown.json()
    sent = client.post(URL, headers=admin, json=data)
    assert sent.is_success
    assert key not in sent.text
    with session.begin() as db:
        receipt = db.get(GiftReceipt, key)
        number = receipt.order_no
        audit = db.query(Audit).filter_by(action="admin.commerce.manual.gift", detail=number).one()
        order = db.query(CommerceManualOrder).filter_by(order_no=number).one()
        binding = order.idempotency_key
        assert binding and key not in binding and binding not in sent.text
        if damage == "legacy":
            order.idempotency_key = None
        elif damage == "amount":
            order.amount_cents = 1
        elif damage == "audit":
            db.delete(audit)
        elif damage == "duplicate":
            db.add(Audit(action=audit.action, actor_id=other_id, user_id=uid, detail=number))
        elif damage == "receipt":
            db.delete(receipt)
        elif damage == "recipient":
            audit.user_id = other_id
        else:
            receipt.fingerprint = "0" * 64

    if damage == "legacy":
        assert read(admin).json()["data"]["order_no"] == number
        assert client.post(URL, headers=admin, json=data).json()["data"]["order_no"] == number
        with session.begin() as db:
            db.query(Audit).filter_by(action="admin.commerce.manual.gift", detail=number).delete()

    def state():
        with session() as db:
            return (
                db.get(User, uid).vip_until,
                db.query(CommerceManualOrder).count(),
                db.query(CommerceManualLedger).count(),
                db.query(GiftReceipt).count(),
                db.query(Audit).filter_by(action="admin.commerce.manual.gift").count(),
            )

    before = state()
    denied = read(other)
    assert denied.status_code == 404 and denied.json() == unknown.json()
    wrong_recipient = read(admin, target=other_id)
    assert wrong_recipient.status_code == 404 and wrong_recipient.json() == unknown.json()
    lost = read(admin)
    retry = client.post(URL, headers=admin, json=data)
    assert (lost.status_code, retry.status_code, state() == before) == (409, 409, True)
    assert lost.json()["detail"] == "gift_receipt_inconsistent"
    assert number not in lost.text
    if damage == "receipt":
        assert client.post(URL, headers=other, json=data).status_code == 409
        assert client.post(URL, headers=admin, json=data | {"user_id": other_id}).status_code == 409
        assert state() == before


@pytest.mark.parametrize("reason", ["version_changed", "permanent_member", "unavailable"])
def test_gift_denial_is_final_for_one_authorization(client, reason):
    admin = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    uid = member(client, admin)["user"]["id"]
    person = member(client, admin, "second@example.com")
    other = h(person["access_token"])
    other_id = person["user"]["id"]
    session = client.app.state.session_factory
    with session.begin() as db:
        db.get(User, other_id).role = "admin"
        db.get(User, uid).vip_permanent = reason == "permanent_member"
        product = db.query(CommerceProduct).filter_by(sku="vip_monthly").one()
        product.active = int(reason != "unavailable")
        product.version = 2 if reason == "version_changed" else 1
    key = str(uuid4())
    data = dict(
        user_id=uid,
        request_id=key,
        sku="vip_monthly",
        expected_version=1,
        note="仅用于测试的授权备注",
    )
    path = f"{URL}/{key}"

    def read(auth=admin, target=uid):
        return client.get(path, headers=auth, params={"user_id": target})

    unknown = read()
    assert unknown.status_code == 404
    assert read().json() == unknown.json()
    with session() as db:
        assert db.get(GiftReceipt, key) is None
    # An input error before reservation proves nothing about earlier submissions.
    assert client.post(URL, headers=admin, json=data | {"expected_version": 0}).status_code == 400
    assert read().json() == unknown.json()
    barrier = Barrier(2)

    def submit(_):
        barrier.wait(timeout=10)
        return client.post(URL, headers=admin, json=data).status_code

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(submit, range(2)))
    assert sorted(results) == ([404, 409] if reason == "unavailable" else [409, 409])
    response = read()
    assert response.status_code == 200, response.text
    assert response.json()["data"] == {
        "request_id": key,
        "user_id": uid,
        "sku": data["sku"],
        "expected_version": 1,
        "status": "not_issued",
        "reason": reason,
        "order_no": None,
    }
    for denied in (read(other), read(target=other_id)):
        assert denied.status_code == 404 and denied.json() == unknown.json()
    with session.begin() as db:
        order = db.query(CommerceManualOrder)
        assert order.count() == db.query(CommerceManualLedger).count() == 0
        assert db.get(User, uid).vip_until is None
        assert db.get(GiftReceipt, key)
        event = db.query(Audit).filter(Audit.action.startswith("admin.commerce.gift_denied.")).one()
        actor = db.query(User).filter_by(email="admin@test.com").one()
        assert (event.user_id, event.actor_id) == (uid, actor.id)
        action = event.action
        assert key not in event.detail and data["note"] not in event.detail
        assert db.query(Audit).filter_by(action="admin.commerce.manual.gift").count() == 0
        db.get(User, uid).vip_permanent = False
        product = db.query(CommerceProduct).filter_by(sku=data["sku"]).one()
        product.active = 1
        version = product.version
    # Restoring eligibility never revives the rejected UUID.
    for auth, payload in [
        (admin, data),
        (admin, data | {"expected_version": version}),
        (other, data),
    ]:
        assert client.post(URL, headers=auth, json=payload).status_code == 409
    fresh = data | {"request_id": str(uuid4()), "expected_version": version}
    assert client.post(URL, headers=admin, json=fresh).is_success
    assert read().json() == response.json()
    with session() as db:
        assert db.query(CommerceManualOrder).count() == db.query(CommerceManualLedger).count() == 1
        assert db.query(Audit).filter_by(action="admin.commerce.manual.gift").count() == 1
        assert db.query(Audit).filter_by(action=action).count() == 1


@pytest.mark.parametrize(
    "damage",
    [
        "audit",
        "duplicate",
        "changed",
        "malformed",
        "fingerprint",
        "receipt",
        "order",
        "gift_audit",
        "actor",
    ],
)
def test_gift_denial_cannot_be_inferred_from_incomplete_evidence(client, monkeypatch, damage):
    admin = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    uid = member(client, admin)["user"]["id"]
    session = client.app.state.session_factory
    key = str(uuid4())
    if damage == "actor":
        alternate = member(client, admin, "alternate@example.com")
        other = h(alternate["access_token"])
        with session.begin() as db:
            db.get(User, alternate["user"]["id"]).role = "admin"
    data = dict(user_id=uid, request_id=key, sku="vip_monthly", expected_version=9)

    def read():
        return client.get(f"{URL}/{key}", headers=admin, params={"user_id": uid})

    def fail(*args, **kwargs):
        raise RuntimeError("fixture audit failure")

    if damage == "audit":
        with monkeypatch.context() as patch:
            patch.setattr(operations, "audit", fail)
            with pytest.raises(RuntimeError, match="fixture audit failure"):
                client.post(URL, headers=admin, json=data)
        with session() as db:
            assert db.get(GiftReceipt, key) is None
        assert read().status_code == 404
    assert client.post(URL, headers=admin, json=data).status_code == 409
    assert read().json()["data"]["status"] == "not_issued"
    with session.begin() as db:
        event = db.query(Audit).filter(Audit.action.startswith("admin.commerce.gift_denied.")).one()
        receipt = db.get(GiftReceipt, key)
        if damage == "audit":
            db.delete(event)
        elif damage == "duplicate":
            db.add(
                Audit(
                    action=event.action, actor_id=event.actor_id, user_id=uid, detail=event.detail
                )
            )
        elif damage == "changed":
            event.detail = event.detail.replace("vip_monthly", "vip_yearly")
        elif damage == "actor":
            event.actor_id = alternate["user"]["id"]
        elif damage == "malformed":
            event.detail = "{"
        elif damage == "fingerprint":
            receipt.fingerprint = "0" * 64
        elif damage == "receipt":
            db.delete(receipt)
        elif damage == "gift_audit":
            db.add(
                Audit(
                    action="admin.commerce.manual.gift",
                    user_id=uid,
                    actor_id=event.actor_id,
                    detail=receipt.order_no,
                )
            )
        else:
            item = db.query(CommerceProduct).filter_by(sku=data["sku"]).one()
            db.add(
                CommerceManualOrder(
                    order_no=receipt.order_no,
                    user_id=uid,
                    product_id=item.id,
                    product_snapshot={},
                    amount_cents=0,
                    source="gift",
                    status="fulfilled",
                )
            )
    assert read().status_code in {404, 409}
    if damage == "actor":
        denied = client.get(f"{URL}/{key}", headers=other, params={"user_id": uid})
        unknown = client.get(f"{URL}/{uuid4()}", headers=other, params={"user_id": uid})
        assert denied.status_code == 404 and denied.json() == unknown.json()
    assert client.post(URL, headers=admin, json=data | {"expected_version": 1}).status_code == 409
    with session() as db:
        assert db.query(CommerceManualLedger).count() == 0
        assert db.get(User, uid).vip_until is None
