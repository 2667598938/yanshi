from datetime import timedelta

from test_ai_isolated_wallet import enable_free_ai, events, send, wallet, wallet_database
from test_ai_platform_gateway import ADMIN, data, upstream

from app.models.ai import AIFreeReservation
from app.time import utcnow


def test_unmatched_previous_utc_days_remain_visible_to_admin_only(wallet, upstream):
    client, admin, member, _, uid, _, sessions = wallet
    cid, _ = enable_free_ai(wallet, token_limit=5000, budget_minor=50)
    upstream[2]["request_id"] = "synthetic-old-ref"
    run = events(send(wallet, "old"))[-1]["receipt"]
    old_day = (utcnow().date() - timedelta(days=3)).isoformat()
    with sessions.begin() as db:
        db.get(AIFreeReservation, run["run_id"]).day = old_day
    path = ADMIN + "/free-ai/usage/platform/default"
    assert client.get(path, headers=member).status_code == 403
    assert client.get(path).status_code == 401

    def report():
        return data(client.get(path, headers=admin))

    r = report()
    assert r["awaiting_statement"] == 0 and r["requests"] == 0
    assert r["prior_days_unmatched"] == {"count": 1, "oldest_utc_day": old_day}
    assert report() == r
    from sqlalchemy import select

    from app.models import User

    with sessions() as db:
        other = db.scalar(select(User.id).where(User.id != uid))
    other_scope = data(client.get(f"{ADMIN}/free-ai/usage/users/{other}", headers=admin))
    assert other_scope["prior_days_unmatched"] == {"count": 0, "oldest_utc_day": None}
    # Only an actually matched statement clears the prior-day tally.
    payload = {
        "statement_ref": "synthetic",
        "line_ref": "1",
        "provider_request_id": "synthetic-old-ref",
        "currency": "USD",
        "amount_minor": 0,
    }
    statement = f"{ADMIN}/connections/{cid}/statement-entries"
    assert (
        data(
            client.post(
                statement, headers=admin, json={**payload, "currency": "CNY", "line_ref": "wrong"}
            )
        )["status"]
        == "currency_mismatch"
    )
    assert report()["prior_days_unmatched"] == r["prior_days_unmatched"]
    receipt = data(client.post(statement, headers=admin, json=payload))
    assert receipt["free_run_id"] == run["run_id"]
    assert data(client.post(statement, headers=admin, json=payload)) == receipt
    assert report()["prior_days_unmatched"] == {"count": 0, "oldest_utc_day": None}
    assert len(upstream[0]) == 1
