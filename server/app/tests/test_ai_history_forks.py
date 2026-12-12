import pytest
from sqlalchemy import select
from test_ai_isolated_wallet import enable_free_ai, wallet, wallet_database
from test_ai_platform_gateway import AI, data, upstream

from app.errors import ApiError
from app.models import AIMessage, User
from app.models.ai import AIHistoryFork, AIHistoryForkPair
from app.schemas.ai import AIPlatformChatInput
from app.services import ai_wallet
from app.services.ai_history_forks import fork_at, read_fork


def test_owned_fork_keeps_root_run_completion_out_of_frozen_ancestry(wallet, upstream):
    client, _, member, other, uid, model, sessions = wallet
    enable_free_ai(wallet, token_limit=5000)
    cid = data(client.post(AI + "/conversations", headers=member, json={"title": "fixture"}))["id"]
    with sessions.begin() as db:
        for role, content in [
            ("user", "q1"),
            ("assistant", "a1"),
            ("user", "q2"),
            ("assistant", "a2"),
        ]:
            db.add(AIMessage(conversation_id=cid, role=role, content=content))
        db.flush()
        answers = list(
            db.scalars(
                select(AIMessage.id)
                .where(AIMessage.conversation_id == cid, AIMessage.role == "assistant")
                .order_by(AIMessage.id)
            )
        )

    def messages():
        return [
            r["content"]
            for r in data(client.get(f"{AI}/conversations/{cid}", headers=member))["messages"]
        ]

    assert messages() == ["q1", "a1", "q2", "a2"]
    # Use the existing wallet state machine, not a provider: reserve, claim, then
    # complete its actual placeholder after opening a fork in another transaction.
    with sessions() as db:
        db.info["settings"] = client.app.state.settings
        run, _, _ = ai_wallet.begin_run(
            db,
            db.get(User, uid),
            AIPlatformChatInput(model_id=model, conversation_id=cid, content="q3"),
            "late-root",
        )
        rid = run.id
        assert ai_wallet.claim_dispatch(db, uid, rid)
    with sessions.begin() as db:
        fork = fork_at(db, uid, cid, answers[0])
        nested = fork_at(db, uid, cid, answers[0], parent_id=fork)
        stranger = db.scalar(select(User.id).where(User.id != uid))
        for owner, parent, answer in [(stranger, None, answers[0]), (uid, fork, answers[1])]:
            with pytest.raises(ApiError) as deny:
                fork_at(db, owner, cid, answer, parent_id=parent)
            assert deny.value.status == 404
        with pytest.raises(ApiError):
            read_fork(db, stranger, cid, fork)
    with sessions() as db:
        done = ai_wallet.finish(db, uid, rid, result=("a3", 1, 1, False, "fixture-chat"))
        assert done.state == "succeeded" and done.debited == 0
    with sessions() as db:
        assert read_fork(db, uid, cid, fork) == read_fork(db, uid, cid, nested) == [("q1", "a1")]
        assert db.get(AIHistoryFork, nested).parent_id == fork
        assert len(db.scalars(select(AIHistoryForkPair)).all()) == 2
    assert messages() == ["q1", "a1", "q2", "a2", "q3", "a3"] and upstream[0] == []
    assert client.get(f"{AI}/conversations/{cid}", headers=other).status_code == 404
    assert (
        client.post(f"{AI}/conversations/{cid}/branches", headers=member, json={}).status_code
        == 404
    )

    # Derived pointers must not turn a removed source message into a retained copy.
    with sessions.begin() as db:
        db.delete(db.get(AIMessage, answers[0]))
    with sessions() as db:
        with pytest.raises(ApiError) as unavailable:
            read_fork(db, uid, cid, fork)
        assert unavailable.value.status == 404
