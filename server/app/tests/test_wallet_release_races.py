"""Real sessions sharing a wallet across a refund, a run and an expiry sweep."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier, Event
from types import SimpleNamespace

import pytest
from sqlalchemy import event, select
from test_ai_isolated_wallet import grant, wallet, wallet_database
from test_ai_platform_gateway import data, upstream
from test_commerce_reservations import approve, request
from test_purchased_credits import create_pack, fulfill, order_pack

from app.errors import ApiError
from app.models import AIConversation, CommercePayment, CommerceRefund, User
from app.models.ai import AIWalletBucket, AIWalletEvent, AIWalletQuote, AIWalletRun
from app.schemas.ai import AIPlatformChatInput
from app.serializers import iso
from app.services import ai_wallet, commerce
from app.services import payment_adapters as pa
from app.time import utcnow


def setup_order(wallet, monkeypatch, units):
    client, _, member, _, _, _, sessions = wallet
    create_pack(wallet)
    order = order_pack(wallet)
    fulfill(wallet, order)
    no = order["order_no"]
    deadline = utcnow() + timedelta(seconds=30)
    with sessions.begin() as db:
        payment = db.scalars(select(CommercePayment)).one()
        payment.provider = "wechat"
        payment.provider_trade_no = "fixture"
        db.scalars(select(AIWalletBucket)).one().expires_at = deadline
    refund = data(request(client, member, no, amount_cents=units, benefit_units=units))["refund_no"]
    adapter = SimpleNamespace(
        create_refund=lambda *args: pa.RefundResult(
            "wechat", refund, "remote", "processing", units, {}
        )
    )
    monkeypatch.setattr(pa, "adapter_for", lambda *args: adapter)
    return no, refund, deadline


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


@pytest.mark.parametrize("read_only", [True, False])
def test_cached_purchase_cannot_overwrite_another_refund_hold(wallet, monkeypatch, read_only):
    client, admin, _, _, uid, _, sessions = wallet
    _, refund, _ = setup_order(wallet, monkeypatch, 300)
    with sessions() as db:
        previous = db.scalars(select(AIWalletBucket)).one()
        db.commit()
        assert data(approve(client, admin, refund, benefit_units=300))["held_units"] == 300
        assert previous.available == 500  # Session uses expire_on_commit=False.
        if read_only:
            current = ai_wallet.balance(db, uid)
            assert (current["available"], current["reserved"]) == (200, 300)
            assert current["next_expiry"]["available"] == 200
        else:
            with pytest.raises(ApiError) as error:
                start(db, wallet)
            assert error.value.status == 402
    with sessions() as db:
        bucket = db.scalars(select(AIWalletBucket)).one()
        assert (bucket.available, bucket.reserved) == (200, 300)
        assert db.scalar(select(AIWalletRun)) is None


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


@pytest.mark.parametrize("outcome", ["failed", "success"])
def test_simultaneous_sweep_cancel_and_refund_only_release_owned_units(
    wallet, monkeypatch, outcome
):
    client, admin, _, _, uid, _, sessions = wallet
    no, refund, deadline = setup_order(wallet, monkeypatch, 50)
    assert data(approve(client, admin, refund, benefit_units=50))["held_units"] == 50
    with sessions() as db:
        run = start(db, wallet)
        amount = run.quoted_max
        assert 0 < amount < 450
        assert deadline < run.expires_at
    now = run.expires_at
    monkeypatch.setattr(ai_wallet, "utcnow", lambda: now)
    monkeypatch.setattr(commerce, "utcnow", lambda: now)
    sync = Barrier(3)
    notice = pa.RefundNotice("final", no, "fixture", 500, refund, "remote", 50, outcome)

    def cancel():
        with sessions() as db:
            sync.wait(timeout=10)
            ai_wallet.finish(db, uid, run.id, reason="canceled")

    def callback():
        with sessions() as db:
            sync.wait(timeout=10)
            commerce._receive_refund(db, None, "wechat", notice)

    def sweep():
        sync.wait(timeout=10)
        ai_wallet.sweep_expired(sessions)

    with ThreadPoolExecutor(max_workers=3) as pool:
        tasks = [pool.submit(task) for task in (cancel, callback, sweep)]
        for task in tasks:
            task.result(timeout=30)
    with sessions() as db:
        commerce._receive_refund(db, None, "wechat", notice)
    ai_wallet.sweep_expired(sessions)
    with sessions() as db:
        original = db.scalars(select(AIWalletBucket)).one()
        assert (original.available, original.reserved) == (0, 0)
        row = db.scalars(select(CommerceRefund)).one()
        assert (row.status, row.held_units) == (outcome, 0)
        report = ai_wallet.reconcile_run(db, run.id)
        assert report["consistent"] and report["reason"] == "expired"
        assert report["ledger_expired_units"] == amount
        assert report["ledger_released_units"] == report["ledger_debited_units"] == 0
        assert ai_wallet.reconcile_buckets(db, uid, 0, 10)["items"][0]["consistent"]
        events = db.scalars(select(AIWalletEvent)).all()
        assert sorted((e.kind, e.reserved_delta) for e in events if e.reserved_delta < 0) == sorted(
            [("expire", -amount), ("expire" if outcome == "failed" else "refund", -50)]
        )
        assert [e.available_delta for e in events if e.available_delta > 0] == [500]
        assert [
            e.available_delta for e in events if e.kind == "expire" and not e.reserved_delta
        ] == [amount - 450]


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
