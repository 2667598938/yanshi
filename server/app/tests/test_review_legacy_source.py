"""Evidence for the existing sync source used by the review migration preflight."""

import json

from sqlalchemy import select

from app.models import LearningChange, LearningOperation, LearningRecord, User
from app.tests.test_attachment import register_friend
from app.tests.test_sync import ADMIN, headers, op_id, send


def pull_records(client, auth_headers, since=None):
    response = client.get(
        "/api/v1/sync/records",
        headers=auth_headers,
        params={} if since is None else {"since": since},
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def write_record(client, auth_headers, operation_id, record_id, revision, body):
    response = send(
        client,
        auth_headers,
        operation_id,
        [{"id": record_id, "expectedRevision": revision, "record": body}],
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_mistake_source_scopes_history_and_delete_replay_by_account(client):
    owner = headers(client)
    friend_email = "legacy-review@test.com"
    friend = register_friend(client, owner, friend_email, "复习来源测试")
    record_id = "legacy-mistake-shared-id"
    owner_record = {
        "id": record_id,
        "type": "mistake",
        "content": "账号 A 的错题",
        "history": [{"date": "2025-01-01", "remembered": True}],
    }
    friend_record = {
        "id": record_id,
        "type": "mistake",
        "content": "账号 B 的错题",
        "history": [{"date": "2025-01-02", "remembered": False}],
    }

    create_operation = op_id()
    write_record(client, owner, create_operation, record_id, 0, owner_record)
    write_record(client, friend, create_operation, record_id, 0, friend_record)
    before_owner = pull_records(client, owner)
    before_friend = pull_records(client, friend)
    assert before_owner["records"] == [
        {"id": record_id, "revision": 1, "record": owner_record}
    ]
    assert before_friend["records"] == [
        {"id": record_id, "revision": 1, "record": friend_record}
    ]

    updated_owner = {**owner_record, "content": "账号 A 的订正"}
    write_record(client, owner, op_id(), record_id, 1, updated_owner)
    after_edit = pull_records(client, owner, before_owner["cursor"])
    assert after_edit["records"] == [
        {"id": record_id, "revision": 2, "record": updated_owner}
    ]
    assert pull_records(client, friend, before_friend["cursor"])["records"] == []

    delete_operation = op_id()
    deleted = write_record(client, owner, delete_operation, record_id, 2, None)
    tombstone = {"id": record_id, "revision": 3, "record": None}
    assert deleted == {"operationId": delete_operation, "changed": [tombstone]}
    after_delete = pull_records(client, owner, after_edit["cursor"])
    assert after_delete["records"] == [tombstone]

    assert write_record(client, owner, delete_operation, record_id, 2, None) == deleted
    after_replay = pull_records(client, owner, after_delete["cursor"])
    assert after_replay["records"] == []
    assert after_replay["cursor"] == after_delete["cursor"]
    assert pull_records(client, owner)["records"] == [tombstone]
    final_friend = pull_records(client, friend)
    assert final_friend["records"] == before_friend["records"]
    assert final_friend["cursor"] == before_friend["cursor"]

    with client.app.state.session_factory() as db:
        owner_id = db.scalar(select(User.id).where(User.email == ADMIN["email"]))
        friend_id = db.scalar(select(User.id).where(User.email == friend_email))
        owner_row = db.get(LearningRecord, (owner_id, record_id))
        friend_row = db.get(LearningRecord, (friend_id, record_id))
        assert (owner_row.revision, owner_row.deleted, owner_row.body) == (3, 1, "null")
        assert (friend_row.revision, friend_row.deleted) == (1, 0)
        assert json.loads(friend_row.body) == friend_record

        changes = db.execute(
            select(
                LearningChange.user_id,
                LearningChange.revision,
                LearningChange.record_type,
            )
            .where(LearningChange.record_id == record_id)
            .order_by(LearningChange.id)
        ).all()
        assert changes == [
            (owner_id, 1, "mistake"),
            (friend_id, 1, "mistake"),
            (owner_id, 2, "mistake"),
            (owner_id, 3, "mistake"),
        ]
        stored_delete = db.get(LearningOperation, (owner_id, delete_operation))
        assert json.loads(stored_delete.result) == deleted


def test_untyped_legacy_tombstone_stays_unclassified_on_full_and_incremental_pull(client):
    owner = headers(client)
    start = pull_records(client, owner)
    record_id = "legacy-tombstone-without-type"
    with client.app.state.session_factory() as db:
        owner_id = db.scalar(select(User.id).where(User.email == ADMIN["email"]))
        # A pre-type historical fixture has no body or typed change to infer from.
        db.add(
            LearningRecord(
                user_id=owner_id, id=record_id, body="null", revision=4, deleted=1
            )
        )
        db.add(
            LearningChange(
                user_id=owner_id, record_id=record_id, revision=4, record_type=None
            )
        )
        db.commit()

    tombstone = {"id": record_id, "revision": 4, "record": None}
    assert pull_records(client, owner)["records"] == [tombstone]
    assert pull_records(client, owner, start["cursor"])["records"] == [tombstone]

    with client.app.state.session_factory() as db:
        row = db.get(LearningRecord, (owner_id, record_id))
        assert (row.body, row.deleted, row.revision) == ("null", 1, 4)
        changes = db.execute(
            select(LearningChange.revision, LearningChange.record_type).where(
                LearningChange.user_id == owner_id, LearningChange.record_id == record_id
            )
        ).all()
        assert changes == [(4, None)]
