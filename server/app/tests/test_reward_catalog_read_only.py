from sqlalchemy import select
from app.models import Reward, Redemption
from app.seed import seed
from app.tests.test_operations import h, member

def official(db):
    return [(r.id, r.title, r.cost) for r in db.scalars(select(Reward).where(Reward.user_id.is_(None)).order_by(Reward.id))]

def test_catalog_is_ready_after_explicit_seed_and_member_reads_never_initialize(client):
    actor = member(client, None, "read-catalog@example.invalid")
    factory = client.app.state.session_factory
    with factory() as db:
        before = official(db)
    for _ in range(2):
        resp = client.get("/api/v1/v3/rewards", headers=h(actor["access_token"]))
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert len(data) == 5
    with factory() as db:
        after = official(db)
        assert after == before, (len(before), len(after))
        assert [r[2] for r in before] == [50,80,150,200,300]
        custom = Reward(user_id=actor["user"]["id"], title="模拟私人奖项", cost=17)
        db.add(custom)
        db.commit()
        custom_id = custom.id
        seed(db, client.app.state.settings, echo=lambda *_: None)
        assert official(db) == before and db.get(Reward, custom_id).cost == 17
        assert db.query(Redemption).count() == 0
    data = client.get("/api/v1/v3/rewards", headers=h(actor["access_token"])).json()["data"]
    assert [r["id"] for r in data] == [r[0] for r in before] + [custom_id]


def test_uninitialized_catalog_refuses_without_fake_entries_or_writes(tmp_path):
    from types import SimpleNamespace
    import pytest
    from app.database import Base, make_database
    from app.errors import ApiError
    from app.reward_catalog_seed import ensure_default_rewards
    from app.routers.v3 import list_rewards
    engine, sessions = make_database("sqlite:///" + str(tmp_path/"uninitialized.sqlite"))
    Base.metadata.create_all(engine)
    with sessions() as db:
        with pytest.raises(ApiError) as error:
            list_rewards(user=SimpleNamespace(id=1), db=db)
        assert error.value.status == 503 and not official(db)
        ensure_default_rewards(db)
        db.commit()
        before = official(db)
        ensure_default_rewards(db)
        db.commit()
        assert len(before) == 5 and before == official(db)
