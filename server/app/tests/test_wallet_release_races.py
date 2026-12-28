"""Real sessions sharing a wallet across a refund, a run and an expiry sweep."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event

import pytest
from sqlalchemy import event, select
from test_ai_isolated_wallet import balance, grant, wallet, wallet_database
from test_ai_platform_gateway import ADMIN, data, upstream

from app.errors import ApiError
from app.models import AIConversation, User
from app.models.ai import AIWalletBucket, AIWalletEvent, AIWalletQuote, AIWalletRun
from app.modules.ai.schemas.ai import AIPlatformChatInput
from app.modules.ai.services import ai_wallet
from app.serializers import iso
from app.time import utcnow


def start(db, wallet, key="run-1", quote_id=None, conversation_id=None):
    client, _, _, _, uid, model_id, _ = wallet
    db.info["settings"] = client.app.state.settings
    return ai_wallet.begin_run(
        db,
        db.get(User, uid),
        AIPlatformChatInput(model_id=model_id, content="ok", conversation_id=conversation_id),
        key,
        quote_id,
    )[0]


def test_cached_run_replays_terminal_receipt_after_other_session_cancels(wallet):
    *_, uid, _, sessions = wallet
    grant(wallet, 500)
    with sessions() as db:
        run = start(db, wallet)
        with sessions() as other:
            ai_wallet.finish(other, uid, run.id, reason="canceled")
        replay = start(db, wallet)
        assert replay.id == run.id and replay.state == "canceled"
        assert ai_wallet.balance(db, uid)["available"] == 500


def test_cached_quote_cannot_be_reused_after_release(wallet):
    client, _, _, _, uid, model_id, sessions = wallet
    grant(wallet, 500)
    with sessions() as db:
        db.info["settings"] = client.app.state.settings
        quote = ai_wallet.create_quote(
            db, uid, AIPlatformChatInput(model_id=model_id, content="ok")
        )
        cached = db.get(AIWalletQuote, quote["quote_id"])
        db.commit()
        with sessions() as other:
            run = start(other, wallet, quote_id=cached.id)
            ai_wallet.finish(other, uid, run.id, reason="canceled")
        with pytest.raises(ApiError) as error:
            start(db, wallet, "run-2", cached.id)
        assert error.value.code == 40923
    with sessions() as db:
        assert db.scalars(select(AIWalletRun)).one().id == run.id
        assert db.get(AIWalletQuote, cached.id).run_id == run.id


def test_cached_run_cannot_cause_false_ledger_mismatch(wallet):
    *_, uid, _, sessions = wallet
    grant(wallet, 500)
    with sessions() as db:
        run = start(db, wallet)
        with sessions() as other:
            ai_wallet.finish(other, uid, run.id, reason="canceled")
        report = ai_wallet.reconcile_run(db, run.id)
        assert report["consistent"] and report["state"] == "canceled"
        assert report["ledger_released_units"] == run.quoted_max


def test_cached_idle_conversation_cannot_replace_an_active_reservation(wallet):
    *_, uid, _, sessions = wallet
    grant(wallet, 1000)
    with sessions() as db:
        thread = AIConversation(user_id=uid)
        db.add(thread)
        db.commit()
        with sessions() as other:
            run = start(other, wallet, conversation_id=thread.id)
        with pytest.raises(ApiError) as error:
            start(db, wallet, "run-2", conversation_id=thread.id)
        assert error.value.code == 40901
    with sessions() as db:
        assert db.get(AIConversation, thread.id).request_token == run.id
        assert db.scalars(select(AIWalletRun)).one().id == run.id
        ai_wallet.finish(db, uid, run.id, reason="canceled")
        assert ai_wallet.balance(db, uid)["available"] == 1000


def test_old_dispatch_and_finish_cannot_clear_a_newer_conversation_owner(wallet):
    *_, uid, _, sessions = wallet
    grant(wallet, 500)
    with sessions() as db:
        run = start(db, wallet)
        thread = db.scalars(select(AIConversation)).one()
        assert thread.request_token == run.id
        db.commit()
        with sessions.begin() as other:
            other.get(AIConversation, thread.id).request_token = "replacement"
        assert ai_wallet.claim_dispatch(db, uid, run.id) is None
        with sessions.begin() as other:
            other.get(AIConversation, thread.id).request_token = "latest"
        ended = ai_wallet.finish(db, uid, run.id, result=("answer", 5, 8, False, None))
        assert ended.reason == "interrupted"
        assert ended.debited == 0
        assert ai_wallet.balance(db, uid)["available"] == 500
        assert thread.request_token == "latest"
    with sessions() as db:
        assert db.get(AIConversation, thread.id).request_token == "latest"


def test_postgres_cancel_waiting_for_wallet_lock_crosses_gift_deadline(wallet, monkeypatch):
    client, _, _, _, uid, _, sessions = wallet
    engine = client.app.state.engine
    if engine.dialect.name != "postgresql":
        pytest.skip("Requires a disposable PostgreSQL wallet database")
    now = utcnow()
    deadline = now + timedelta(seconds=20)
    monkeypatch.setattr(ai_wallet, "utcnow", lambda: now)
    grant(wallet, 500, expires_at=iso(deadline))
    with sessions() as db:
        run = start(db, wallet)
        assert run.expires_at > deadline
    waiting = Event()

    def attempting_lock(conn, cursor, sql, params, context, many):
        if "FROM users" in sql and "FOR UPDATE" in sql:
            waiting.set()

    def cancel():
        with sessions() as db:
            return ai_wallet.finish(db, uid, run.id, reason="canceled")

    with ThreadPoolExecutor(1) as pool:
        with sessions.begin() as owner:
            ai_wallet.lock_wallet(owner, uid)
            event.listen(engine, "before_cursor_execute", attempting_lock)
            try:
                result = pool.submit(cancel)
                assert waiting.wait(timeout=3)
                assert not result.done()
                now = deadline
            finally:
                event.remove(engine, "before_cursor_execute", attempting_lock)
        assert result.result(timeout=8).state == "canceled"
    with sessions() as db:
        report = ai_wallet.reconcile_run(db, run.id)
        assert report["consistent"]
        assert report["ledger_expired_units"] == run.quoted_max
        assert report["ledger_released_units"] == 0
        assert ai_wallet.balance(db, uid)["available"] == 0
        assert db.scalars(select(AIWalletBucket)).one().available == 500 - run.quoted_max
    ai_wallet.sweep_expired(sessions)
    with sessions() as db:
        row = db.scalars(select(AIWalletBucket)).one()
        assert (row.available, row.reserved) == (0, 0)
        assert sum(db.scalars(select(AIWalletEvent.available_delta))) == 0


@pytest.mark.parametrize("reason", [None, "canceled", "usage_unverified", "expired"])
def test_mixed_reservation_only_returns_valid_credit(wallet, monkeypatch, reason):
    client, admin, _, _, uid, model_id, sessions = wallet
    from test_integrated_entitlements import ADMIN as SHOP
    from test_integrated_entitlements import BASE

    member = wallet[2]
    pack = dict(sku="study-pack", kind="token", title="学习包", price_cents=500, token_units=500)
    data(client.put(SHOP + "config", headers=admin, json={"payment_mode": "sandbox"}))
    data(client.post(SHOP + "products", headers=admin, json=pack))
    order = data(
        client.post(
            BASE + "orders",
            headers=member,
            json={"sku": pack["sku"], "idempotency_key": "study-pack-01"},
        )
    )
    assert order["product"]["token_valid_days"] is None
    path = BASE + "orders/" + order["order_no"]
    data(client.post(path + "/pay", headers=member, json={"provider": "sandbox"}))
    data(client.post(path + "/sandbox-pay", headers=member))
    deadline = utcnow() + timedelta(seconds=30)
    gift = grant(wallet, 40, "gift", expires_at=deadline.isoformat() + "Z")["bucket_id"]
    with sessions() as db:
        db.info["settings"] = client.app.state.settings
        run, _, _ = ai_wallet.begin_run(
            db,
            db.get(User, uid),
            AIPlatformChatInput(model_id=model_id, content="ok"),
            "cross-expiry",
        )
        run_id, maximum = run.id, run.quoted_max
        assert run.allocation[0] == {"bucket_id": gift, "units": 40}
        assert maximum > 40
        end = run.expires_at if reason == "expired" else deadline
    monkeypatch.setattr(ai_wallet, "utcnow", lambda: end)
    if reason == "expired":
        ai_wallet.sweep_expired(sessions)
    else:
        with sessions() as db:
            ai_wallet.finish(
                db,
                uid,
                run_id,
                reason=reason,
                result=None if reason else ("answer", 5, 8, False, None),
            )
    with sessions() as db:
        ai_wallet.finish(db, uid, run_id, reason="canceled")
    ai_wallet.sweep_expired(sessions)
    spent = 0 if reason else 13
    assert balance(wallet)["available"] == 500
    assert balance(wallet)["reserved"] == 0
    with sessions() as db:
        bucket = db.get(AIWalletBucket, gift)
        assert (bucket.available, bucket.reserved) == (0, 0)
        rows = db.scalars(select(AIWalletEvent).where(AIWalletEvent.run_id == run_id)).all()
        assert sum(e.reserved_delta for e in rows) == 0
        assert [(e.available_delta, e.reserved_delta) for e in rows if e.kind == "expire"] == [
            (0, spent - 40)
        ]
        assert [e.available_delta for e in rows if e.kind == "release"] == [maximum - 40]
    report = data(client.get(f"{ADMIN}/wallet/reconciliation/runs/{run_id}", headers=admin))
    assert report["consistent"]
    assert report["ledger_expired_units"] == 40 - spent
    assert report["ledger_released_units"] == maximum - 40
    assert report["ledger_debited_units"] == spent

    # A balanced reservation alone must not hide an erroneous credit on expiry.
    with sessions.begin() as db:
        expired = db.scalars(
            select(AIWalletEvent).where(
                AIWalletEvent.kind == "expire", AIWalletEvent.run_id == run_id
            )
        ).one()
        expired.available_delta = 40 - spent
    with sessions() as db:
        assert not ai_wallet.reconcile_run(db, run_id)["consistent"]
