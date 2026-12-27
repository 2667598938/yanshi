"""Retired global-group grants cannot be used to bypass room consent."""

from sqlalchemy import select

from app.models import RoomMember, StudyGroupMember
from app.tests.test_sync import headers


def test_old_global_group_routes_are_retired_without_membership_changes(client):
    h = headers(client)
    for method, path, body in [
        ("get", "/api/v1/group-admission/mine", None),
        ("post", "/api/v1/group-admission/invites", {}),
        ("post", "/api/v1/group-admission/applications", {"code": "LEGACY"}),
        ("post", "/api/v1/group-admission/applications/1/review", {"approve": True}),
        ("post", "/api/v1/admin/group-members/1", {}),
        ("delete", "/api/v1/admin/group-members/1", None),
    ]:
        r = getattr(client, method)(path, headers=h, **({"json": body} if body is not None else {}))
        assert r.status_code == 410, r.text
    with client.app.state.session_factory() as db:
        assert db.scalars(select(StudyGroupMember)).all() == []
        assert len(db.scalars(select(RoomMember)).all()) == 1


def test_retired_methods_keep_unique_openapi_ids_and_require_login(client):
    path = "/api/v1/group-admission/{legacy_path}"
    methods = client.app.openapi()["paths"][path]
    assert set(methods) == {"get", "post", "put", "patch", "delete"}
    assert len({op["operationId"] for op in methods.values()}) == 5
    auth = headers(client)
    for method in methods:
        url = "/api/v1/group-admission/mine"
        assert client.request(method, url).status_code == 401
        assert client.request(method, url, headers=auth).status_code == 410
