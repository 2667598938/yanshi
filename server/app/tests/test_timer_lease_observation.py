"""Synthetic private observation metadata; no ranking or reward calls."""

from datetime import UTC, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.models.session import TimerLeaseObservation
from app.tests.conftest import login
from app.tests.member_fixtures import synthetic_member
from app.time import utcnow


@pytest.mark.parametrize(
    "case", ["observed", "not_renewed", "expired", "previous_generation", "legacy"]
)
def test_member_observations(client, monkeypatch, case):
    account = {"email": "observation@test.com", "nickname": "观察测试", "password": "Friend2028"}
    assert synthetic_member(client, account).status_code == 200
    token = login(client, account["email"], account["password"])["access_token"]
    h = {"Authorization": "Bearer " + token}
    start = utcnow()
    tick = 0
    monkeypatch.setattr("app.routers.timer.utcnow", lambda: start + timedelta(seconds=tick))
    first_ms = int(start.replace(tzinfo=UTC).timestamp() * 1000)
    body = {"session_id": "sample", "device_id": "test-device", "started_at": first_ms - 5000}
    claim = {} if case == "legacy" else {"claim_id": str(uuid4())}

    def call(method, path, extra):
        response = client.request(
            method, "/api/v1/timer/" + path, headers=h, json={**body, **extra}
        )
        assert response.status_code == 200, response.text
        return response.json()["data"]

    lease = call("POST", "start", claim)
    generation = {"generation": lease["generation"]} if claim else {}
    tick = 3
    if case != "not_renewed":
        call("PUT", "heartbeat", generation)
    tick = 4
    if case == "observed":
        call("POST", "start", claim)  # normal duplicate; observation dates must not be reset
    if case in ("expired", "previous_generation"):
        tick = 125
    if case == "previous_generation":
        call(
            "POST", "start", {"claim_id": str(uuid4()), "previous_generation": lease["generation"]}
        )
    call("POST", "release", generation)
    call("POST", "release", generation)
    with client.app.state.session_factory() as db:
        rows = list(db.scalars(select(TimerLeaseObservation)))
        if case != "observed":
            assert not rows
            return
        assert len(rows) == 1
        obs = rows[0]
        assert (obs.session_id, obs.generation) == ("sample", lease["generation"])
        assert (obs.first_ms, obs.last_ms, obs.released_ms) == (
            first_ms,
            first_ms + 3000,
            first_ms + 4000,
        )
