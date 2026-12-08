"""自习室席位按成员加入顺序（product-v1 第二批第 4 项）。

- room_state 给每位成员发 1 起的 seat 席号与 joined_at，顺序即
  RoomMember.id（加入顺序）；房主建房时入席，天然是 1 号席。
- 退出删行、踢出删行：重进取新号、排到末席，不留空号。
- 不改容量：文字房 20/50/100、音视频房 6/25；四席是否成为硬限制
  待产品拍板，见 docs/room-seats-rules.md。
"""

from app.tests.conftest import login
from app.tests.test_admin import ADMIN, h, make_member


def _headers(client, email):
    return h(login(client, email, "Friend2028")["access_token"])


def _room(client, owner_headers):
    r = client.post(
        "/api/v1/rooms",
        headers=owner_headers,
        json={"name": "席位房", "accept_sharing": True, "visibility": "private"},
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _join(client, headers, room_id, code):
    r = client.post(
        f"/api/v1/rooms/{room_id}/join",
        headers=headers,
        json={"code": code, "accept_sharing": True},
    )
    assert r.status_code == 200, r.text


def _members(client, headers, room_id):
    r = client.get(f"/api/v1/rooms/{room_id}", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["data"]["members"]


def _seats(members):
    return [(m["nickname"], m["seat"]) for m in members]


def test_seats_follow_join_order_and_rejoin_goes_last(client):
    ah = h(login(client, **ADMIN)["access_token"])
    owner = make_member(client, ah, "seat-owner@test.com", "房主")
    member_b = make_member(client, ah, "seat-b@test.com", "乙同学")
    member_c = make_member(client, ah, "seat-c@test.com", "丙同学")
    oh, bh, ch = (
        _headers(client, e) for e in ("seat-owner@test.com", "seat-b@test.com", "seat-c@test.com")
    )
    room = _room(client, oh)
    _join(client, bh, room["id"], room["code"])
    _join(client, ch, room["id"], room["code"])
    members = _members(client, oh, room["id"])
    assert _seats(members) == [("房主", 1), ("乙同学", 2), ("丙同学", 3)]
    assert all(m["joined_at"] for m in members)
    assert [m["joined_at"] for m in members] == sorted(m["joined_at"] for m in members)

    # 乙退出后席位顺延，不留空号；重进排到末席。
    assert client.post(f"/api/v1/rooms/{room['id']}/leave", headers=bh).status_code == 200
    assert _seats(_members(client, oh, room["id"])) == [("房主", 1), ("丙同学", 2)]
    _join(client, bh, room["id"], room["code"])
    assert _seats(_members(client, oh, room["id"])) == [("房主", 1), ("丙同学", 2), ("乙同学", 3)]


def test_kicked_member_rejoins_at_last_seat_with_new_code(client):
    ah = h(login(client, **ADMIN)["access_token"])
    owner = make_member(client, ah, "seat-owner2@test.com", "房主")
    member_b = make_member(client, ah, "seat-b2@test.com", "乙同学")
    member_c = make_member(client, ah, "seat-c2@test.com", "丙同学")
    oh, bh, ch = (
        _headers(client, e)
        for e in ("seat-owner2@test.com", "seat-b2@test.com", "seat-c2@test.com")
    )
    room = _room(client, oh)
    _join(client, bh, room["id"], room["code"])
    _join(client, ch, room["id"], room["code"])
    # 房主踢出丙：踢出轮换房间码，旧码失效。
    r = client.delete(f"/api/v1/rooms/{room['id']}/members/{member_c['id']}", headers=oh)
    assert r.status_code == 200, r.text
    assert _seats(_members(client, oh, room["id"])) == [("房主", 1), ("乙同学", 2)]
    r = client.post(
        f"/api/v1/rooms/{room['id']}/join",
        headers=ch,
        json={"code": room["code"], "accept_sharing": True},
    )
    assert r.status_code == 403  # 旧码已轮换
    new_code = client.get(f"/api/v1/rooms/{room['id']}", headers=oh).json()["data"]["room"]["code"]
    _join(client, ch, room["id"], new_code)
    assert _seats(_members(client, oh, room["id"])) == [("房主", 1), ("乙同学", 2), ("丙同学", 3)]
