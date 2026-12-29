"""Recovery of two isolated learners' pending tasks in a single browser."""

from urllib.parse import urljoin

from playwright.sync_api import expect

from app.tests.sync_conflict_browser_check import task_site
from app.tests.test_room_sharing import account, admin
from app.tests.test_sync import op_id, send, task


def _local_tasks(page, uid):
    return page.evaluate(
        """async name => {
          const db = await new Promise((resolve, reject) => {
            const req = indexedDB.open(name)
            req.onsuccess = () => resolve(req.result)
            req.onerror = () => reject(req.error)
          })
          try {
            const tx = db.transaction(['tasks', 'outbox'])
            const rows = await Promise.all(['tasks', 'outbox'].map(table =>
              new Promise((resolve, reject) => {
                const req = tx.objectStore(table).getAll()
                req.onsuccess = () => resolve(req.result)
                req.onerror = () => reject(req.error)
              })))
            return {
              tasks: rows[0].map(row => [row.id, row.done]),
              pending: rows[1].filter(row => row.type === 'task')
            }
          } finally { db.close() }
        }""",
        f"yanshi_db_u{uid}",
    )


def _remote_tasks(client, headers):
    result = client.get("/api/v1/sync/records", headers=headers)
    assert result.is_success
    return [
        (row["id"], row["revision"], row["record"]["done"])
        for row in result.json()["data"]["records"]
        if row["record"]["type"] == "task"
    ]


def _complete_offline(page, context, uid, item):
    title = item["title"]
    button = page.get_by_role("button", name="完成任务：" + title, exact=True)
    expect(button).to_be_visible(timeout=15000)
    context.set_offline(True)
    try:
        button.click()
        expect(page.get_by_role("button", name="重开任务：" + title, exact=True)).to_be_visible()
        saved = _local_tasks(page, uid)
        assert saved["tasks"] == [[item["id"], 1]]
        assert [c["recordId"] for c in saved["pending"]] == [item["id"]]
        assert saved["pending"][0]["record"]["done"] == 1
        return saved
    finally:
        page.close()
        context.set_offline(False)


def test_account_retry_preserves_both_queues(client, task_site):
    first, a, context, open_tasks = task_site
    second, b = account(client, admin(client), 2)
    assert client.put("/api/v1/users/me", headers=b, json={"onboarding_state": "done"}).is_success
    one, two = task("study-a", "整理笔记"), task("study-b", "复习函数")
    for headers, item in ((a, one), (b, two)):
        change = {"id": item["id"], "expectedRevision": 0, "record": item}
        assert send(client, headers, op_id(), [change]).is_success

    page = open_tasks()
    tasks_url = page.url

    def sign_in(n):
        assert context.request.post(
            urljoin(tasks_url, "/api/v1/auth/login"),
            data={"email": f"circle-{n}@test.com", "password": "Circle2026!"},
        ).ok

    pending_a = _complete_offline(page, context, first, one)
    sign_in(2)
    pending_b = _complete_offline(open_tasks(), context, second, two)
    assert _remote_tasks(client, a) == [(one["id"], 1, 0)]
    assert _remote_tasks(client, b) == [(two["id"], 1, 0)]

    # Return to A with B still cached. Interrupt the first cache write and
    # the next two local loads. The final retry must re-use the same pending edit.
    sign_in(1)
    page = context.new_page()
    page.add_init_script(
        """(() => {
          window.failures = []
          const save = Storage.prototype.setItem
          Storage.prototype.setItem = function (key, value) {
            if (!window.failures.length && key === 'yanshi:session') {
              window.failures.push('cache')
              throw new DOMException('temporary', 'QuotaExceededError')
            }
            return save.call(this, key, value)
          }
          const read = IDBObjectStore.prototype.getAll
          IDBObjectStore.prototype.getAll = function (...args) {
            const req = read.apply(this, args)
            if (window.failures.length < 3 && this.name === 'tasks' &&
                this.transaction.objectStoreNames.length === 1) {
              window.failures.push('read')
              this.transaction.abort()
            }
            return req
          }
        })()"""
    )
    requests = []
    commands = []

    def observe(request):
        if "/api/v1/sync/" in request.url:
            requests.append(request.method)
        if request.url.endswith("/api/v1/sync/commands"):
            changes = request.post_data_json["changes"]
            commands.extend(c["id"] for c in changes if c["record"]["type"] == "task")

    context.on("request", observe)
    page.goto(tasks_url, wait_until="domcontentloaded")
    retry = page.get_by_role("button", name="重新确认登录状态")
    for failures in (["cache"], ["cache", "read"], ["cache", "read", "read"]):
        expect(retry).to_be_enabled(timeout=15000)
        assert page.evaluate("window.failures") == failures
        expect(page.locator("#app")).not_to_contain_text(one["title"])
        expect(page.locator("#app")).not_to_contain_text(two["title"])
        assert _local_tasks(page, first) == pending_a
        assert _local_tasks(page, second) == pending_b
        assert not requests
        retry.click()

    expect(page.get_by_role("button", name="重开任务：" + one["title"])).to_be_visible(
        timeout=15000
    )
    assert commands == [one["id"]]
    assert _local_tasks(page, first) == {"tasks": [[one["id"], 1]], "pending": []}
    assert _local_tasks(page, second) == pending_b
    assert _remote_tasks(client, a) == [(one["id"], 2, 1)]
    assert _remote_tasks(client, b) == [(two["id"], 1, 0)]
    page.close()

    sign_in(2)
    last = open_tasks()
    expect(last.get_by_role("button", name="重开任务：" + two["title"])).to_be_visible(
        timeout=15000
    )
    assert commands == [one["id"], two["id"]]
    assert _local_tasks(last, second) == {"tasks": [[two["id"], 1]], "pending": []}
    assert _remote_tasks(client, b) == [(two["id"], 2, 1)]
    assert _remote_tasks(client, a) == [(one["id"], 2, 1)]
