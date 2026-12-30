"""Opt-in two-tab check against the built web client and local test server."""

import os
from pathlib import Path
from urllib.parse import urljoin

import pytest
from starlette.responses import FileResponse

from app.tests.postgres_room_browser_check import local_site
from app.tests.test_room_sharing import account, admin
from app.tests.test_sync import op_id, send, task


@pytest.fixture
def task_site(client):
    from playwright.sync_api import sync_playwright

    uid, me = account(client, admin(client), 1)
    assert client.put("/api/v1/users/me", headers=me, json={"onboarding_state": "done"}).is_success

    @client.app.get("/me/data")
    @client.app.get("/tasks")
    def tasks():
        return FileResponse(Path(__file__).resolve().parents[3] / "web/dist/index.html")

    with local_site(client.app) as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("MISTAKE_CHROMIUM"))
        try:
            ctx = browser.new_context(locale="zh-CN", service_workers="block")
            ctx.route(
                "**/*",
                lambda r: r.continue_() if r.request.url.startswith(origin + "/") else r.abort(),
            )
            assert ctx.request.post(
                origin + "/api/v1/auth/login",
                data={"email": "circle-1@test.com", "password": "Circle2026!"},
            ).ok

            def open_tasks(path="/tasks"):
                page = ctx.new_page()
                page.goto(origin + path, wait_until="domcontentloaded")
                return page

            yield uid, me, ctx, open_tasks
        finally:
            browser.close()


def test_resolving_elsewhere_allows_next_task_edit(client, task_site):
    from playwright.sync_api import expect

    _, me, ctx, open_tasks = task_site
    key = "task-shared-conflict"

    def update(revision, title):
        change = {"id": key, "expectedRevision": revision, "record": task(key, title)}
        assert send(client, me, op_id(), [change]).is_success

    update(0, "复习极限")
    first = open_tasks()
    checkbox = first.get_by_role("button", name="完成任务：复习极限", exact=True)
    expect(checkbox).to_be_visible(timeout=15000)
    ctx.set_offline(True)
    checkbox.click()
    expect(first.get_by_role("button", name="重开任务：复习极限")).to_be_visible()
    update(1, "复习函数极限")
    ctx.set_offline(False)
    expect(first.locator(".cf-card")).to_contain_text("复习函数极限", timeout=15000)
    second = open_tasks()
    expect(second.locator(".cf-card")).to_contain_text("复习函数极限", timeout=15000)
    second.locator(".cf-btn.cloud").click()
    expect(second.locator(".cf-card")).to_have_count(0)
    expect(second.get_by_role("button", name="完成任务：复习函数极限")).to_be_visible()
    second.close()

    # Only the original window can consume this new version.
    update(2, "复习函数极限并整理错题")
    first.bring_to_front()
    with first.expect_request("**/api/v1/sync/records*"):
        first.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(first.locator(".cf-card")).to_have_count(0, timeout=10000)
    expect(first.get_by_role("button", name="完成任务：复习函数极限并整理错题")).to_be_visible(
        timeout=10000
    )
    snapshot = client.get("/api/v1/sync/records", headers=me).json()["data"]
    saved = next(row for row in snapshot["records"] if row["id"] == key)
    assert saved["revision"] == 3 and saved["record"]["done"] == 0


@pytest.mark.parametrize(
    ("table", "divergent"),
    [
        pytest.param("tasks", False, id="False"),
        pytest.param("tasks", True, id="True"),
        pytest.param("subjects", True, id="subject"),
        pytest.param("sessions", True, id="session"),
        pytest.param("mistakes", True, id="mistake"),
        pytest.param("mistakes", "images", id="mistake-images"),
        pytest.param("mistakes", "original", id="mistake-local-image"),
        pytest.param("timeNodes", True, id="timeNode"),
        pytest.param("kv", "preferences", id="preferences"),
        pytest.param("kv", "profile", id="profile"),
    ],
)
def test_reopen_legacy_duplicate_first_login(client, task_site, table, divergent):
    from playwright.sync_api import expect

    uid, me, ctx, open_tasks = task_site
    key = "old-start"
    photo = None
    previous_revision = 0
    if table == "kv":
        key = "profile" if divergent == "profile" else "learning-settings"
        if divergent == "profile":
            value = {"nickname": "离线旧名", "signature": "原有签名", "notify_enabled": False}
            alternate = {"nickname": "另一窗口", "signature": "", "notify_enabled": True}
            details = ("离线旧名", "另一窗口", "原有签名", "（空）", "已关闭")
        else:
            value = {
                "focusMin": 25,
                "shortBreakMin": 5,
                "longBreakMin": 15,
                "longBreakEvery": 4,
                "majorTrack": "stem",
                "planningBudgetMin": 120,
                "bulletEnabled": True,
                "bulletText": "按时复习",
            }
            alternate = {**value, "focusMin": 45, "bulletText": "", "bulletEnabled": False}
            details = ("专注 25 分钟", "专注 45 分钟", "按时复习", "（空）", "已关闭")
        original = {"id": key, "key": key, "type": divergent, "syncType": divergent, "value": value}
        other = {**original, "value": alternate}
    elif table == "subjects":
        original = {"id": key, "type": "subject", "name": "高数", "archived": 0}
        other = {**original, "archived": 1}
        details = ("高数 · 使用中", "高数 · 已归档")
    elif table == "sessions":
        start = 1767369480000  # 2026-01-02 23:58 in the study timezone
        original = {
            "id": key,
            "type": "session",
            "mode": "stopwatch",
            "plannedMin": 0,
            "startedAt": start,
            "endedAt": start + 630000,
            "pauseAccum": 30000,
            "maxPauseMs": 30000,
            "date": "2026-01-02",
            "status": "done",
            "end_reason": "completed",
            "actualSec": 600,
            "note": "计入十分钟",
        }
        other = {
            **original,
            "mode": "timer",
            "plannedMin": 25,
            "endedAt": start + 330000,
            "actualSec": 300,
            "status": "quit",
            "end_reason": "abandoned",
            "note": "提前五分钟结束",
        }
        details = (
            "正计时 · 10:00",
            "倒计时 · 05:00",
            "计入十分钟",
            "提前五分钟结束",
            "主动结束",
            "北京时间",
        )
    elif table == "mistakes":
        original = {"id": key, "type": "mistake", "content": "极限计算", "analysis": "先代入"}
        other = {**original, "content": "另一版极限计算", "analysis": "先做等价替换"}
        details = ("极限计算 · 待复习", "另一版极限计算 · 待复习", "先代入", "先做等价替换")
        if divergent == "images":
            from app.tests.test_attachment import upload

            question, answer = [
                upload(client, "/api/v1/attachments/image", me, biz="mistake").json()["data"]["key"]
                for _ in range(2)
            ]
            original.update(content="", images=[question])
            other.update(answerImages=[answer])
            details = ("图片错题", details[1], "题目图 1", "解析图 1")
        if divergent == "original":
            from base64 import b64encode

            from app.tests.test_attachment import jpeg_bytes

            photo = b64encode(jpeg_bytes().getvalue()).decode()
            original.update(content="", images=[])
            details = ("图片错题", details[1], "题目图 1 · 本机原图")
    elif table == "timeNodes":
        value = {
            "node_name": "初试",
            "target_date": "2028-02-29",
            "show_on_home": False,
            "custom_msg": "从容应考",
        }
        original = {"id": key, "type": "timeNode", "value": value}
        other = {**original, "value": {**value, "target_date": "2028-03-01"}}
        details = ("初试 · 2028-02-29", "初试 · 2028-03-01")
    else:
        original = task(key, "旧版首登任务")
        other = task(key, "另一窗口的早读任务") if divergent else original
        details = (original["title"], other["title"])
    command = {"id": key, "expectedRevision": 0, "record": original}
    old_id = op_id()
    later = task("next-task", "核对期间正常同步")
    # A mislabeled queue entry has no matching row in its declared table.
    # Its body alone would be accepted by the server as an ordinary task.
    mislabeled = None
    if table != "tasks":
        mislabeled = {
            "id": 104,
            "recordId": "wrong-label",
            "type": original["type"],
            "record": task("wrong-label", "待核对的另一份任务"),
            "opId": "",
            "expectedRevision": 0,
            "createdAt": 104,
        }
    rejected = send(client, me, old_id, [command, {**command, "record": other}])
    assert rejected.status_code == 400 and rejected.json()["code"] == 40004

    # Wait for a real initial account sync, not simply the existence of an IndexedDB name.
    seed = {"id": "seed", "expectedRevision": 0, "record": task("seed", "初始化检查")}
    assert send(client, me, op_id(), [seed]).is_success
    first = open_tasks()
    expect(first.get_by_role("button", name="完成任务：初始化检查")).to_be_visible(timeout=15000)
    with first.expect_request("**/api/v1/sync/records*"):
        first.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    ctx.set_offline(True)
    first.evaluate(
        """async ({name, table, record, other, later, operationId, mislabeled, photo}) => {
            const db = await new Promise((resolve, reject) => {
              const request = indexedDB.open(name)
              request.onsuccess = () => resolve(request.result)
              request.onerror = () => reject(request.error)
            })
            try {
              if (!db.objectStoreNames.contains('syncMeta')) throw new Error('missing schema: ' + db.name)
              const tx = db.transaction([...new Set(['outbox', 'tasks', 'syncMeta', table])], 'readwrite')
              await new Promise((resolve, reject) => {
                const timer = setTimeout(() => reject(new Error('fixture transaction timed out')), 10000)
                tx.oncomplete = () => { clearTimeout(timer); resolve() }
                tx.onabort = () => { clearTimeout(timer); reject(tx.error) }
                const {type, ...local} = record
                if (photo) {
                  const bytes = Uint8Array.from(atob(photo), c => c.charCodeAt(0))
                  local.images = [new Blob([bytes], {type:'image/jpeg'})]
                }
                if (table === 'kv') tx.objectStore(table).put(local)
                else tx.objectStore(table).add(local)
                const items = [101, 102].map(id => ({
                  id, recordId: local.id, type, record, opId: '', expectedRevision: 0, createdAt: id
                }))
                items[1].record = other
                if (later) {
                  const {type, ...newTask} = later
                  tx.objectStore('tasks').add(newTask)
                  items.push({
                    id: 103, recordId: later.id, type: later.type, record: later,
                    opId: '', expectedRevision: 0, createdAt: 103
                  })
                }
                if (mislabeled) tx.objectStore('outbox').add(mislabeled)
                for (const item of items) tx.objectStore('outbox').add(item)
                tx.objectStore('syncMeta').put({
                  key: 'pendingLearningCommand', value: {operationId, items}
                })
              })
            } finally {
              db.close()
            }
        }""",
        {
            "name": f"yanshi_db_u{uid}",
            "table": table,
            "record": original,
            "other": other,
            "later": later if divergent else None,
            "operationId": old_id,
            "mislabeled": mislabeled,
            "photo": photo,
        },
    )
    first.close()
    ctx.set_offline(False)
    posted = []
    uploads = []
    ctx.on("request", lambda r: uploads.append(r.url) if "/attachments/image" in r.url else None)
    ctx.on(
        "request",
        lambda r: (
            posted.append(r.post_data_json) if r.url.endswith("/api/v1/sync/commands") else None
        ),
    )
    with ctx.expect_event(
        "response", predicate=lambda r: r.url.endswith("/api/v1/sync/commands")
    ) as sent:
        reopened = open_tasks()
    assert sent.value.ok
    expected_task = original if table == "tasks" else later
    expect(
        reopened.get_by_role("button", name="完成任务：" + expected_task["title"])
    ).to_be_visible(timeout=15000)
    with reopened.expect_request("**/api/v1/sync/records*"):
        reopened.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    assert len(posted) == 1
    assert posted[0]["operationId"] != old_id
    if divergent:
        assert posted[0]["changes"] == [{"id": later["id"], "expectedRevision": 0, "record": later}]
        before = client.get("/api/v1/sync/records", headers=me).json()["data"]
        if divergent == "profile":
            # Completing onboarding creates an independent cloud revision.
            [cloud] = [r for r in before["records"] if r["id"] == key]
            previous_revision = cloud["revision"]
            assert previous_revision > 0
            assert cloud["record"]["value"]["nickname"] not in ("离线旧名", "另一窗口")
        else:
            assert not any(r["id"] == key for r in before["records"])
        assert any(r["id"] == later["id"] for r in before["records"])
        reopened.set_viewport_size({"width": 390, "height": 844})
        reopened.goto(urljoin(reopened.url, "/me/data"))
        review = reopened.get_by_role("region", name="本机版本核对")
        expect(review).to_be_visible(timeout=15000)
        if divergent == "images":
            # A missing picture in the unselected copy must block discarding it.
            pattern = "**/attachments/view?*"
            reopened.route(pattern, lambda route: route.fulfill(status=404))
            review.locator("summary").click()
            expect(review.get_by_text("图片无法读取").first).to_be_visible()
            expect(review.get_by_role("button", name="保留版本 2")).to_be_disabled()
            review.locator("summary").click()
            expect(review.locator("figure")).to_have_count(0)
            reopened.unroute(pattern)
        review.locator("summary").click()
        if divergent == "images":
            expect(review.locator("img")).to_have_count(2)
            expect(review.get_by_role("button", name="保留版本 2")).to_be_enabled()
        if photo:
            expect(review.locator("img")).to_have_count(1)
            expect(review.get_by_role("button", name="保留版本 1")).to_be_enabled()
        for text in details:
            expect(review).to_contain_text(text)
        assert reopened.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        review.get_by_role("button", name="保留版本 2").click()
        expect(reopened.get_by_role("dialog")).to_contain_text(details[1])
        if photo:
            expect(reopened.get_by_role("dialog")).to_contain_text("尚未上传的原图")
        reopened.get_by_test_id("confirm-cancel").click()
        expect(review).to_be_visible()
        assert not uploads
        review.get_by_role("button", name="保留版本 1" if photo else "保留版本 2").click()
        with reopened.expect_response("**/api/v1/sync/commands") as confirmed:
            reopened.get_by_test_id("confirm-ok").click()
        if divergent == "profile":
            assert confirmed.value.status == 409 and confirmed.value.json()["code"] == 40902
        else:
            assert confirmed.value.ok
        expect(review).to_have_count(0)
        assert len(posted) == 2
        assert posted[1]["operationId"] not in (old_id, posted[0]["operationId"])
        if photo:
            assert len(uploads) == 1
            [image] = posted[1]["changes"][0]["record"]["images"]
            assert image.startswith(f"mistake/{uid}/")
            other = {**original, "images": [image]}
        assert posted[1]["changes"] == [{**command, "record": other}]
        if divergent == "profile":
            conflict = reopened.locator(".cf-card")
            expect(conflict).to_contain_text("个人资料")
            expect(conflict).to_contain_text("另一窗口")
            expect(conflict).to_contain_text(cloud["record"]["value"]["nickname"])
            expect(conflict).to_contain_text("已关闭")
            expect(conflict).to_contain_text("已开启")
            unchanged = client.get("/api/v1/auth/me", headers=me).json()["data"]
            assert unchanged["nickname"] == cloud["record"]["value"]["nickname"]
            with reopened.expect_response("**/api/v1/sync/commands") as retried:
                conflict.locator(".cf-btn.local").click()
            assert retried.value.ok
            expect(conflict).to_have_count(0)
            assert len(posted) == 3
            assert posted[2]["changes"] == [
                {**command, "record": other, "expectedRevision": previous_revision}
            ]
    else:
        assert posted[0]["changes"] == [command]
    snapshot = client.get("/api/v1/sync/records", headers=me).json()["data"]
    rows = [r for r in snapshot["records"] if r["id"] == key]
    assert len(rows) == 1 and rows[0]["revision"] == previous_revision + 1
    expected = {**other, "conflict_flag": False} if table == "sessions" else other
    assert rows[0]["record"] == expected
    if divergent == "profile":
        profile = client.get("/api/v1/auth/me", headers=me).json()["data"]
        assert profile["nickname"] == "另一窗口" and profile["notify_enabled"]
    if mislabeled:
        assert not any(r["id"] == mislabeled["recordId"] for r in snapshot["records"])
        retained = reopened.evaluate(
            """({name, id}) => new Promise((resolve, reject) => {
                const request = indexedDB.open(name)
                request.onerror = () => reject(request.error)
                request.onsuccess = () => {
                    const db = request.result
                    const read = db.transaction('outbox').objectStore('outbox').get(id)
                    read.onsuccess = () => resolve(read.result)
                    read.onerror = () => reject(read.error)
                    db.close()
                }
            })""",
            {"name": f"yanshi_db_u{uid}", "id": mislabeled["id"]},
        )
        assert retained == mislabeled


@pytest.mark.parametrize("update", [None, task("same-id", "云端新版")], ids=["delete", "update"])
def test_cross_type_pull_preserves_local_versions(client, task_site, update):
    """Neither a deletion nor a typed update may replace ambiguous local copies."""
    from playwright.sync_api import expect

    uid, me, _, open_tasks = task_site
    key = "same-id"
    assert send(
        client, me, op_id(), [{"id": key, "expectedRevision": 0, "record": task(key, "原任务")}]
    ).is_success
    first = open_tasks()
    expect(first.get_by_role("button", name="完成任务：原任务")).to_be_visible(timeout=15000)
    # Simulate an older backup with a subject sharing the task's ID.
    check = """async ({name, id, seed}) => {
        const result = req => new Promise((resolve, reject) => {
            req.onsuccess = () => resolve(req.result)
            req.onerror = () => reject(req.error)
        })
        const db = await result(indexedDB.open(name))
        try {
            const tx = db.transaction(['subjects','tasks'], seed ? 'readwrite' : 'readonly')
            const subjects = tx.objectStore('subjects')
            if (seed) {
                subjects.add({id, name:'原科目', _rev:1, tags:[]})
                return await new Promise((resolve,reject) => {
                    tx.oncomplete = () => resolve(true)
                    tx.onabort = () => reject(tx.error)
                })
            }
            const [a,b] = await Promise.all([
                result(subjects.get(id)), result(tx.objectStore('tasks').get(id))
            ])
            return [a?.name,b?.title]
        } finally {
            db.close()
        }
    }"""
    params = {"name": f"yanshi_db_u{uid}", "id": key}
    assert first.evaluate(check, {**params, "seed": True})
    first.close()
    assert send(
        client,
        me,
        op_id(),
        [
            {"id": key, "expectedRevision": 1, "record": update},
            {"id": "another", "expectedRevision": 0, "record": task("another", "新任务")},
        ],
    ).is_success
    for _ in range(2):
        page = open_tasks()
        card = page.locator(".cf-card")
        expect(card).to_contain_text("不同类型", timeout=15000)
        expect(card).to_contain_text(key)
        expect(card.get_by_role("button")).to_have_count(1)
        card.get_by_role("button", name="稍后处理").click()
        expect(page.get_by_role("button", name="完成任务：新任务")).to_be_visible()
        assert page.evaluate(check, params) == ["原科目", "原任务"]
        page.close()


def _store_pending_tasks(page, uid, operation, sent, current):
    """Install a saved offline command and the local rows present at shutdown."""
    page.evaluate(
        """async ({name, operationId, sent, current}) => {
            const db = await new Promise((resolve, reject) => {
                const req = indexedDB.open(name)
                req.onsuccess = () => resolve(req.result)
                req.onerror = () => reject(req.error)
            })
            try {
                const tx = db.transaction(['tasks', 'outbox', 'syncMeta'], 'readwrite')
                const items = sent.map((record, index) => {
                    const { type, ...local } = current[index]
                    const item = {id: 101 + index, recordId: local.id, type, expectedRevision: 0,
                                  version: 'same', createdAt: 101 + index, opId: '', record}
                    tx.objectStore('tasks').add(local)
                    tx.objectStore('outbox').add({...item, record: current[index]})
                    return item
                })
                tx.objectStore('syncMeta').put({
                    key: 'pendingLearningCommand', value: {operationId, items}
                })
                await new Promise((resolve, reject) => {
                    tx.oncomplete = resolve
                    tx.onabort = () => reject(tx.error)
                })
            } finally {
                db.close()
            }
        }""",
        {"name": f"yanshi_db_u{uid}", "operationId": operation, "sent": sent, "current": current},
    )


def test_replayed_receipt_keeps_replaced_offline_copy(client, task_site):
    """A saved command succeeded before shutdown. Its token survived a local replacement."""
    from playwright.sync_api import expect

    uid, me, ctx, open_tasks = task_site
    seed = {"id": "seed", "expectedRevision": 0, "record": task("seed", "同步准备")}
    assert send(client, me, op_id(), [seed]).is_success
    first = open_tasks()
    expect(first.get_by_role("button", name="完成任务：同步准备")).to_be_visible(timeout=15000)
    ctx.set_offline(True)
    key = "replayed-task"
    original, edited = task(key, "原版周计划"), task(key, "离线修订的周计划")
    operation = op_id()
    command = {"id": key, "expectedRevision": 0, "record": original}
    assert send(client, me, operation, [command]).is_success
    _store_pending_tasks(first, uid, operation, [original], [edited])
    first.close()
    ctx.set_offline(False)
    with ctx.expect_event(
        "response", predicate=lambda r: r.url.endswith("/api/v1/sync/commands")
    ) as replay:
        reopened = open_tasks()
    assert replay.value.ok
    assert replay.value.request.post_data_json == {"operationId": operation, "changes": [command]}
    # The visibility listener is registered only after the initial replay finishes.
    expect(reopened.get_by_role("button", name="完成任务：" + edited["title"])).to_be_visible(
        timeout=15000
    )
    # The next sync must present both versions before writing the user's choice.
    reopened.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    dialog = reopened.locator(".cf-card")
    expect(dialog).to_contain_text(edited["title"], timeout=15000)
    expect(dialog).to_contain_text(original["title"])
    with reopened.expect_response("**/api/v1/sync/commands") as saved:
        dialog.locator(".cf-btn.local").click()
    assert saved.value.ok
    snapshot = client.get("/api/v1/sync/records", headers=me).json()["data"]
    row = next(item for item in snapshot["records"] if item["id"] == key)
    assert row["revision"] == 2 and row["record"] == edited


def test_rejected_legacy_command_keeps_original_and_syncs_other_task(client, task_site):
    from playwright.sync_api import expect

    uid, me, ctx, open_tasks = task_site
    seed = {"id": "seed", "expectedRevision": 0, "record": task("seed", "同步准备")}
    assert send(client, me, op_id(), [seed]).is_success
    first = open_tasks()
    expect(first.get_by_role("button", name="完成任务：同步准备")).to_be_visible(timeout=15000)
    ctx.set_offline(True)
    old = {**task("old-task", "本机原始计划"), "revision": 4}
    good = task("good-task", "正常学习任务")
    operation = op_id()
    _store_pending_tasks(first, uid, operation, [old, good], [old, good])
    first.close()
    ctx.set_offline(False)

    def command(response):
        return response.url.endswith("/api/v1/sync/commands")

    with (
        ctx.expect_event(
            "response", predicate=lambda r: command(r) and r.status == 400
        ) as rejected,
        ctx.expect_event("response", predicate=lambda r: command(r) and r.ok) as saved,
    ):
        reopened = open_tasks()
    assert rejected.value.request.post_data_json["operationId"] == operation
    assert rejected.value.json()["code"] == 40004
    posted = saved.value.request.post_data_json
    assert posted["operationId"] != operation
    assert posted["changes"] == [{"id": good["id"], "expectedRevision": 0, "record": good}]
    expect(reopened.get_by_role("button", name="完成任务：" + old["title"])).to_be_visible(
        timeout=15000
    )
    snapshot = client.get("/api/v1/sync/records", headers=me).json()["data"]
    records = {row["id"]: row for row in snapshot["records"]}
    assert old["id"] not in records
    assert records[good["id"]]["record"] == good
    assert records[good["id"]]["revision"] == 1
    # A response event precedes the IndexedDB transaction that applies its receipt.
    pending = reopened.wait_for_function(
        """({name, id}) => new Promise((resolve, reject) => {
            const req = indexedDB.open(name)
            req.onerror = () => reject(req.error)
            req.onsuccess = () => {
                const db = req.result
                const tx = db.transaction(['tasks', 'outbox', 'syncMeta'])
                const saved = tx.objectStore('tasks').get(id)
                const command = tx.objectStore('syncMeta').get('pendingLearningCommand')
                const rows = tx.objectStore('outbox').getAll()
                tx.oncomplete = () => {
                    db.close()
                    resolve(saved.result?._rev === 1 && !command.result &&
                            rows.result.map(r => r.record))
                }
                tx.onabort = () => { db.close(); reject(tx.error) }
            }
        })""",
        arg={"name": f"yanshi_db_u{uid}", "id": good["id"]},
        timeout=15000,
    )
    assert pending.json_value() == [old]


def test_reclaim_rechecks_offline_draft_after_confirmation(client, task_site):
    from playwright.sync_api import expect

    from app.tests.test_attachment import upload
    from app.tests.test_attachment_retention import ROOT, age, view

    uid, me, _, open_tasks = task_site
    first, second = [
        upload(client, ROOT + "/image", me, biz="mistake").json()["data"]["key"] for _ in range(2)
    ]
    age(client, first, second)
    page = open_tasks("/me/data")
    page.get_by_role("button", name="图片空间与回收").click()
    page.get_by_role("button", name="回收 2 张未引用图片").click()
    expect(page.get_by_role("dialog")).to_contain_text("复查后仍未引用")
    # Commit the same IndexedDB draft write while the dialog is showing.
    page.evaluate(
        """({name, key}) => new Promise((resolve, reject) => {
            const request = indexedDB.open(name)
            request.onerror = () => reject(request.error)
            request.onsuccess = () => {
                const db = request.result
                const tx = db.transaction("kv", "readwrite")
                tx.oncomplete = () => resolve(true)
                tx.onabort = () => reject(tx.error)
                tx.objectStore("kv").put({key:"ai:draft:1",value:{images:[{key}]}})
                db.close()
            }
        })""",
        {"name": f"yanshi_db_u{uid}", "key": first},
    )
    with page.expect_response("**/attachments/reclaim-selected") as result:
        page.get_by_test_id("confirm-ok").click()
    assert result.value.ok and result.value.request.post_data_json == [second]
    assert result.value.json()["data"]["deleted"] == 1
    expect(page.get_by_role("button", name="回收 0 张未引用图片")).to_be_disabled()
    assert view(client, me, first).is_success
    assert view(client, me, second).status_code == 404


@pytest.mark.parametrize("table", ["tasks", "mistakes"])
def test_shared_revision_local_choice_rechecks_cloud(client, task_site, table):
    """Both offline copies started at revision 1; another device commits revision 2."""
    from playwright.sync_api import expect

    uid, me, ctx, open_tasks = task_site
    key = "shared-record"
    seed = task("seed-task", "原始学习任务")
    if table == "tasks":
        heading = "title"
        first = task(key, "初始版本")
        local = task(key, "本机调整时间")
        second = task(key, "另一窗口调整科目")
        remote = task(key, "另一设备的新任务")
    else:
        from app.tests.test_attachment import upload

        heading = "content"
        question, answer = [
            upload(client, "/api/v1/attachments/image", me, biz="mistake").json()["data"]["key"]
            for _ in range(2)
        ]
        first = {"type": "mistake", "id": key, "content": "初始题干"}
        local = {**first, "content": "本机订正"}
        second = {**first, "content": "含题图的订正", "images": [question]}
        remote = {**first, "content": "另一设备的解析", "answerImages": [answer]}

    def change(version, record):
        return {"id": key, "expectedRevision": version, "record": record}

    assert send(
        client,
        me,
        op_id(),
        [change(0, first), {"id": seed["id"], "expectedRevision": 0, "record": seed}],
    ).is_success
    page = open_tasks()
    expect(page.get_by_role("button", name="完成任务：原始学习任务")).to_be_visible(timeout=15000)
    ctx.set_offline(True)
    page.evaluate(
        """async ({name, table, local, second}) => {
          const db = await new Promise((resolve, reject) => {
            const req = indexedDB.open(name)
            req.onsuccess = () => resolve(req.result)
            req.onerror = () => reject(req.error)
          })
          try {
            const tx = db.transaction([table,'outbox'], 'readwrite')
            const {type, ...row} = local
            tx.objectStore(table).put({...row, _rev:1})
            for (const [i, record] of [local,second].entries()) {
              tx.objectStore('outbox').add({
                recordId:row.id, type, record, expectedRevision:1, version:'edit-'+i, opId:'', createdAt:i
              })
            }
            await new Promise((resolve, reject) => {
              tx.oncomplete = resolve
              tx.onabort = () => reject(tx.error)
            })
          } finally { db.close() }
        }""",
        {"name": f"yanshi_db_u{uid}", "table": table, "local": local, "second": second},
    )
    page.close()
    ctx.set_offline(False)
    page = open_tasks("/me/data")
    review = page.get_by_role("region", name="本机版本核对")
    review.locator("summary").click()
    expect(review).to_contain_text("云端第 1 版")
    expect(review).to_contain_text(local[heading])
    expect(review).to_contain_text(second[heading])
    review.get_by_role("button", name="保留版本 2").click()
    assert send(client, me, op_id(), [change(1, remote)]).is_success
    pattern = "**/attachments/view?*"
    if table == "mistakes":
        page.route(pattern, lambda route: route.fulfill(status=404))
    with page.expect_response("**/api/v1/sync/commands") as conflict:
        page.get_by_test_id("confirm-ok").click()
    assert conflict.value.status == 409
    assert conflict.value.request.post_data_json["changes"] == [change(1, second)]
    dialog = page.locator(".cf-card")
    expect(dialog).to_contain_text(second[heading])
    expect(dialog).to_contain_text(remote[heading])
    if table == "mistakes":
        expect(dialog.get_by_text("图片无法读取").first).to_be_visible()
        expect(dialog.locator(".cf-btn.local")).to_be_disabled()
        expect(dialog.locator(".cf-btn.cloud")).to_be_disabled()
        dialog.get_by_role("button", name="稍后处理").click()
        expect(dialog).to_have_count(0)
        reopen = page.get_by_role("button", name="重新核对同步冲突")
        expect(reopen).to_contain_text("1 项")
        reopen.click()
        expect(dialog).to_contain_text(second[heading])
        expect(dialog).to_contain_text(remote[heading])
        expect(dialog.get_by_text("图片无法读取").first).to_be_visible()
        expect(dialog.locator(".cf-btn.cloud")).to_be_disabled()
        page.unroute(pattern)
        dialog.get_by_role("button", name="重新加载图片").click()
        expect(dialog.locator("img")).to_have_count(2)
        expect(dialog.locator(".cf-btn.local")).to_be_enabled()
        expect(dialog.locator(".cf-btn.cloud")).to_be_enabled()
    with page.expect_response("**/api/v1/sync/commands") as retry:
        dialog.locator(".cf-btn.local").click()
    assert retry.value.ok
    assert retry.value.request.post_data_json["changes"] == [change(2, second)]
    expect(dialog).to_have_count(0)
    expect(page.get_by_role("button", name="重新核对同步冲突")).to_have_count(0)
    data = client.get("/api/v1/sync/records", headers=me).json()["data"]
    [saved] = [r for r in data["records"] if r["id"] == key]
    assert saved["revision"] == 3 and saved["record"] == second
