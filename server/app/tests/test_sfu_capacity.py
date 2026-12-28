from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from sqlalchemy import select

from app.models import User
from app.tests.conftest import login
from app.tests.test_room_type_update import setup_room
from app.tests.test_rooms import h, make_member
from app.time import utcnow


def test_sfu_last_seat_grants_only_admitted_member(client):
    room, admin = setup_room(client, members=24)
    cfg = client.app.state.settings
    cfg.room_sfu_enabled = True
    cfg.room_sfu_url = "wss://sfu.example.invalid"
    cfg.room_sfu_api_key = "local-app"
    cfg.room_sfu_api_secret = "synthetic-test-only" * 3
    url = f"/api/v1/rooms/{room['id']}"
    patch = client.patch(
        url, headers=admin, json={"room_type": "av_room", "media_mode": "sfu", "capacity": 25}
    )
    assert patch.status_code == 200, patch.text
    users = []
    for n in range(2):
        email = f"seeker{n}@test.com"
        make_member(client, admin, email, f"候选成员{n}")
        with client.app.state.session_factory() as db:
            db.scalar(select(User).where(User.email == email)).vip_until = utcnow() + timedelta(
                hours=1
            )
            db.commit()
        users.append(h(login(client, email, "Friend2028")["access_token"]))

    def join(auth):
        return (
            client.post(
                url + "/join", headers=auth, json={"accept_sharing": True, "code": room["code"]}
            ).status_code,
            client.get(url + "/sfu-token", headers=auth).status_code,
        )

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(join, users)) == [(200, 200), (403, 403)]
    assert len(client.get(url, headers=admin).json()["data"]["members"]) == 25
