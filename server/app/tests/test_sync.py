"""学习数据同步（v0.3-b）端到端测试。"""

import uuid

from app.tests.conftest import login, read_latest_code

ADMIN = {"email": "admin@test.com", "password": "Admin2028"}


def headers(client):
    return {"Authorization": "Bearer " + login(client, **ADMIN)["access_token"]}


def op_id():
    return uuid.uuid4().hex


def send(client, h, operation_id, changes):
    return client.post(
        "/api/v1/sync/commands",
        json={"operationId": operation_id, "changes": changes},
        headers=h,
    )


def subject(rid, name="数学"):
    return {
        "id": rid,
        "type": "subject",
        "name": name,
        "color": "#1a73e8",
        "icon": "math",
        "tags": [],
        "order": 0,
        "archived": 0,
        "builtin": 0,
        "createdAt": 1767225600000,
    }


def task(rid, title="做极限"):
    return {
        "id": rid,
        "type": "task",
        "title": title,
        "subjectId": "s1",
        "phase": "base",
        "acceptCriteria": "",
        "dueDate": "",
        "done": 0,
        "doneAt": 0,
        "createdAt": 1767225600000,
    }


def session(rid, started, ended, paused=0, status="done"):
    return {
        "id": rid,
        "type": "session",
        "subjectId": "s1",
        "mode": "stopwatch",
        "activityType": "",
        "plannedMin": 0,
        "actualSec": 0,
        "status": status,
        "startedAt": started,
        "endedAt": ended,
        "pauseAccum": paused,
        "date": "2026-10-25",
        "note": "",
        "createdAt": ended,
    }


def test_session_is_normalized_by_server(client):
    h = headers(client)
    base = 1767225600000

    # 挂起 5 小时：服务端按 180 分钟上限记为 quit(timeout)
    r = send(
        client,
        h,
        op_id(),
        [
            {
                "id": "x1",
                "expectedRevision": 0,
                "record": session("x1", base, base + 5 * 3600 * 1000),
            }
        ],
    )
    assert r.status_code == 200, r.text
    rec = r.json()["data"]["changed"][0]["record"]
    assert rec["status"] == "quit"
    assert rec["actualSec"] == 180 * 60
    assert rec["end_reason"] == "timeout"

    # 多次暂停累计 31 分钟不能推断单次超时，只扣除暂停时长
    r = send(
        client,
        h,
        op_id(),
        [
            {
                "id": "x2",
                "expectedRevision": 0,
                "record": session(
                    "x2",
                    base + 6 * 3600 * 1000,
                    base + 7 * 3600 * 1000,
                    paused=31 * 60 * 1000,
                ),
            }
        ],
    )
    rec = r.json()["data"]["changed"][0]["record"]
    assert rec["status"] == "done"
    assert rec["end_reason"] == "completed"
    assert rec["actualSec"] == 3600 - 31 * 60

    # 正常完成：状态 done，小于上限
    r = send(
        client,
        h,
        op_id(),
        [
            {
                "id": "x3",
                "expectedRevision": 0,
                "record": session(
                    "x3",
                    base + 8 * 3600 * 1000,
                    base + 8 * 3600 * 1000 + 25 * 60 * 1000,
                ),
            }
        ],
    )
    rec = r.json()["data"]["changed"][0]["record"]
    assert rec["status"] == "done"
    assert rec["actualSec"] == 25 * 60
    assert rec["end_reason"] == "completed"


def test_sync_requires_auth(client):
    assert client.get("/api/v1/sync/records").status_code == 401
    assert (
        client.post("/api/v1/sync/commands", json={"operationId": "x", "changes": []}).status_code
        == 401
    )


def test_invalid_mistake_images_identify_only_affected_records_and_roll_back(client):
    from app.tests.test_attachment import upload

    h = headers(client)
    valid = upload(client, "/api/v1/attachments/image", h, biz="mistake").json()["data"]["key"]
    wrong_kind = upload(client, "/api/v1/attachments/image", h, biz="school").json()["data"]["key"]
    missing = "mistake/1/missing.jpg"
    records = [
        task("task"),
        {"id": "ok", "type": "mistake", "images": [valid]},
        {"id": "photo", "type": "mistake", "images": [valid, missing]},
        {"id": "solution", "type": "mistake", "answerImages": [wrong_kind, missing]},
    ]
    changes = [{"id": r["id"], "expectedRevision": 0, "record": r} for r in records]
    operation = op_id()
    response = send(client, h, operation, changes)
    assert response.status_code == 400
    assert response.json()["code"] == 40001
    assert response.json()["data"] == {
        "operation_id": operation,
        "reason": "invalid_mistake_images",
        "record_ids": ["photo", "solution"],
    }
    assert all(key not in response.text for key in [valid, wrong_kind, missing])
    assert client.get("/api/v1/sync/records", headers=h).json()["data"]["records"] == []
    malformed = {"id": "bad", "type": "mistake", "answerImages": None}
    mixed = send(
        client, h, op_id(), [*changes, {"id": "bad", "expectedRevision": 0, "record": malformed}]
    )
    assert mixed.status_code == 400 and mixed.json()["code"] == 40004
    assert mixed.json()["data"]["record_ids"] == ["photo", "solution", "bad"]
    retry = send(client, h, op_id(), changes[:2])
    assert retry.status_code == 200
    assert {c["id"] for c in retry.json()["data"]["changed"]} == {"task", "ok"}


def test_create_update_and_conflict(client):
    h = headers(client)
    # 初始为空
    assert client.get("/api/v1/sync/records", headers=h).json()["data"]["records"] == []

    # 创建 s1 -> revision 1
    r = send(
        client,
        h,
        op_id(),
        [{"id": "s1", "expectedRevision": 0, "record": subject("s1")}],
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["changed"][0]["revision"] == 1

    # 基于 revision 1 更新 -> revision 2
    r = send(
        client,
        h,
        op_id(),
        [{"id": "s1", "expectedRevision": 1, "record": subject("s1", "高数")}],
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["changed"][0]["revision"] == 2

    # 拉取
    records = client.get("/api/v1/sync/records", headers=h).json()["data"]["records"]
    assert len(records) == 1
    assert records[0]["revision"] == 2
    assert records[0]["record"]["name"] == "高数"

    # 过期版本提交 -> 冲突
    r = send(
        client,
        h,
        op_id(),
        [{"id": "s1", "expectedRevision": 1, "record": subject("s1", "冲突")}],
    )
    assert r.status_code == 409
    body = r.json()
    assert body["code"] == 40902
    assert body["data"]["conflicts"][0]["revision"] == 2
    assert body["data"]["conflicts"][0]["record"]["name"] == "高数"


def test_idempotent_replay_and_reused_id(client):
    h = headers(client)
    operation_id = op_id()
    payload = [{"id": "s1", "expectedRevision": 0, "record": subject("s1")}]

    first = send(client, h, operation_id, payload)
    assert first.status_code == 200
    rev = first.json()["data"]["changed"][0]["revision"]

    # 相同 operationId + 相同内容重放 -> 返回首次结果，不新增版本
    replay = send(client, h, operation_id, payload)
    assert replay.status_code == 200
    assert replay.json()["data"]["changed"][0]["revision"] == rev

    # 相同 operationId + 不同内容 -> 拒绝
    changed_payload = [{"id": "s1", "expectedRevision": 0, "record": subject("s1", "改名")}]
    r = send(client, h, operation_id, changed_payload)
    assert r.status_code == 409
    assert r.json()["code"] == 40903


def test_soft_delete(client):
    h = headers(client)
    send(client, h, op_id(), [{"id": "t1", "expectedRevision": 0, "record": task("t1")}])
    r = send(client, h, op_id(), [{"id": "t1", "expectedRevision": 1, "record": None}])
    assert r.status_code == 200, r.text
    assert r.json()["data"]["changed"][0]["revision"] == 2

    records = client.get("/api/v1/sync/records", headers=h).json()["data"]["records"]
    row = next(x for x in records if x["id"] == "t1")
    assert row["revision"] == 2
    assert row["record"] is None


def test_type_immutable(client):
    h = headers(client)
    send(
        client,
        h,
        op_id(),
        [{"id": "s1", "expectedRevision": 0, "record": subject("s1")}],
    )
    # 用同 id 改成 task -> 拒绝
    r = send(client, h, op_id(), [{"id": "s1", "expectedRevision": 1, "record": task("s1")}])
    assert r.status_code == 400
    assert r.json()["code"] == 40003


def test_invalid_records(client):
    h = headers(client)

    # id 与 record.id 不一致
    r = send(client, h, op_id(), [{"id": "a", "expectedRevision": 0, "record": subject("b")}])
    assert r.status_code == 400 and r.json()["code"] == 40004

    # 非法类型
    bad = {"id": "x1", "type": "nope"}
    r = send(client, h, op_id(), [{"id": "x1", "expectedRevision": 0, "record": bad}])
    assert r.status_code == 400

    # 含保护字段
    protected = subject("s9")
    protected["revision"] = 5
    r = send(client, h, op_id(), [{"id": "s9", "expectedRevision": 0, "record": protected}])
    assert r.status_code == 400

    # 一次命令内 ID 重复
    r = send(
        client,
        h,
        op_id(),
        [
            {"id": "s1", "expectedRevision": 0, "record": subject("s1")},
            {"id": "s1", "expectedRevision": 0, "record": subject("s1")},
        ],
    )
    assert r.status_code == 400


def test_user_isolation(client):
    # 管理员写入 s1
    ah = headers(client)
    send(
        client,
        ah,
        op_id(),
        [{"id": "s1", "expectedRevision": 0, "record": subject("s1")}],
    )

    # 注册一位研友
    admin = login(client, **ADMIN)
    invite = client.post(
        "/api/v1/admin/invites",
        json={"remark": "x"},
        headers={"Authorization": "Bearer " + admin["access_token"]},
    ).json()["data"]["code"]
    client.post("/api/v1/auth/email-code", json={"email": "f@test.com", "scene": "register"})
    code = read_latest_code(client.app.state.settings.mail_directory)
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "f@test.com",
            "code": code,
            "password": "Friend2028",
            "nickname": "研友",
            "invite_code": invite,
            "accepted_terms": True,
        },
    ).json()["data"]
    fh = {"Authorization": "Bearer " + reg["access_token"]}

    # 研友看不到管理员的记录
    assert client.get("/api/v1/sync/records", headers=fh).json()["data"]["records"] == []
    # 研友也能用同 id（不同用户空间互不影响）
    r = send(
        client,
        fh,
        op_id(),
        [{"id": "s1", "expectedRevision": 0, "record": subject("s1", "英语")}],
    )
    assert r.status_code == 200
    assert r.json()["data"]["changed"][0]["revision"] == 1


def test_legacy_rest_day_does_not_block_profile_edits_or_command_replay(client):
    from app.models import User

    h = headers(client)
    me = "/api/v1/auth/me"
    user_id = client.get(me, headers=h).json()["data"]["id"]
    with client.app.state.session_factory() as db:
        db.get(User, user_id).daily_goal_min = 0
        db.commit()

    def profile(revision, goal, nickname="休息日测试"):
        return {
            "id": "profile",
            "expectedRevision": revision,
            "record": {
                "id": "profile",
                "key": "profile",
                "type": "profile",
                "value": {"daily_goal_min": goal, "nickname": nickname},
            },
        }

    operation = op_id()
    changes = [
        profile(0, 0),
        {"id": "next", "expectedRevision": 0, "record": task("next")},
    ]
    result = send(client, h, operation, changes)
    assert result.status_code == 200, result.text
    saved = result.json()["data"]
    assert [item["id"] for item in saved["changed"]] == ["profile", "next"]
    assert send(client, h, operation, changes).json()["data"] == saved
    current = client.get(me, headers=h).json()["data"]
    assert current["daily_goal_min"] == 0 and current["nickname"] == "休息日测试"
    revision = saved["changed"][0]["revision"]
    for invalid in (-1, False, 1441):
        assert send(client, h, op_id(), [profile(revision, invalid)]).status_code == 400
    assert send(client, h, op_id(), [profile(revision, 0, "短")]).status_code == 400
    updated = send(client, h, op_id(), [profile(revision, 120)])
    assert updated.status_code == 200
    latest = updated.json()["data"]["changed"][0]["revision"]
    assert send(client, h, op_id(), [profile(latest, 0)]).status_code == 400
    assert send(client, h, operation, changes).json()["data"] == saved
    assert client.get(me, headers=h).json()["data"]["daily_goal_min"] == 120


def test_profile_rejection_identifies_fields_without_echoing_values_or_extra_keys(client):
    h = headers(client)
    value = {
        "nickname": "短",
        "exam_date": "2026-02-30",
        "notify_enabled": "secret",
        "unexpected-key": "private",
        "privacy_mode": [],
    }
    record = {"id": "profile", "type": "profile", "key": "profile", "value": value}
    safe = {"id": "safe", "expectedRevision": 0, "record": task("safe")}
    changes = [safe, {"id": "profile", "expectedRevision": 0, "record": record}]
    result = send(client, h, op_id(), changes)
    assert result.status_code == 400
    assert result.json() == {
        "code": 40004,
        "message": "个人设置内容无效",
        "detail": "",
        "data": {
            "record_type": "profile",
            "record_id": "profile",
            "fields": ["nickname", "exam_date", "notify_enabled"],
        },
    }
    # The complete failed batch was rolled back. Retrying the other record is safe.
    assert send(client, h, op_id(), [safe]).status_code == 200
    record["value"] = {"nickname": "修复资料", "exam_date": "2028-02-29"}
    assert send(client, h, op_id(), changes[1:]).status_code == 200


def test_malformed_dates_only_identify_the_rejected_record_and_fields(client):
    h = headers(client)
    safe = {"id": "valid", "expectedRevision": 0, "record": task("valid")}
    invalid = [
        (
            {**task("late"), "dueDate": "2026-02-30", "scheduledDay": "bad"},
            ["dueDate", "scheduledDay"],
        ),
        (
            {
                "id": "node",
                "type": "timeNode",
                "value": {"node_name": "模拟考", "target_date": "2027-02-29"},
            },
            ["target_date"],
        ),
        ({**task("mix"), "title": "", "dueDate": "bad"}, None),
    ]
    for record, fields in invalid:
        change = {"id": record["id"], "expectedRevision": 0, "record": record}
        response = send(client, h, op_id(), [safe, change])
        assert response.status_code == 400
        assert response.json()["code"] == 40004
        expected = (
            {"record_id": record["id"], "record_type": record["type"], "fields": fields}
            if fields
            else None
        )
        assert response.json()["data"] == expected
    assert send(client, h, op_id(), [safe]).status_code == 200
