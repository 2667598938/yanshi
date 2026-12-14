"""Run the built guest UI with isolated browser storage and simulated HTTP responses."""

import argparse
import asyncio
import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from playwright.async_api import async_playwright

ORIGIN = "http://127.0.0.1:19781"
TITLE = "本机任务197"
SOURCE = '[{"id":"s900","status":"done","subject":"math","actualSec":900,"date":"2026-12-12"}]'

# Only the initial page receives this script. Do not reseed on an upgrade.
SEED = """([raw, inject]) => {
  localStorage.setItem('yanshi:sessions', raw)
  window.aborts = 0
  if (!inject) return
  for (const op of ['add', 'put']) {
    const write = IDBObjectStore.prototype[op]
    IDBObjectStore.prototype[op] = function (...args) {
      const req = write.apply(this, args)
      if (this.name === 'sessions' && args[0]?.id === 's900' && window.aborts < inject) {
        this.transaction.abort()
        window.aborts++
      }
      return req
    }
  }
}"""

# Never create a database while inspecting startup. Retain only the test data.
READ = """async () => {
  const names = (await indexedDB.databases()).map(item => item.name)
  const result = {
    source: localStorage.getItem('yanshi:sessions'),
    flag: localStorage.getItem('yanshi:db_migrated_v1'),
    account: names.some(name => name.startsWith('yanshi_db_u')),
  }
  if (!names.includes('yanshi_db')) return result
  const read = request => new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
  const db = await read(indexedDB.open('yanshi_db'))
  try {
    const tx = db.transaction(['tasks','sessions','outbox','syncMeta'])
    const [tasks, sessions, outbox, receipt] = await Promise.all([
      read(tx.objectStore('tasks').getAll()), read(tx.objectStore('sessions').getAll()),
      read(tx.objectStore('outbox').count()), read(tx.objectStore('syncMeta').get('guest:legacy-sessions:v1'))
    ])
    return {...result, tasks: tasks.map(t => [t.id, t.title, t.source]),
      sessions: sessions.map(s => [s.id, s.actualSec]), outbox, receipt: receipt?.value?.ids ?? null}
  } finally {
    db.close()
  }
}"""


async def visit(context, dist, *, seed, abort=0, unavailable=False, layout=False):
    page = await context.new_page()
    page.set_default_timeout(8000)
    errors, refreshes = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))

    async def serve(route):
        url = urlsplit(route.request.url)
        path = unquote(url.path)
        if not route.request.url.startswith(ORIGIN + "/"):
            return await route.abort()
        if path == "/api/v1/auth/refresh" and route.request.method == "POST":
            status = 503 if unavailable and not refreshes else 401
            refreshes.append(status)
            return await route.fulfill(status=status, json={"code": status * 100, "message": "fixture"})
        if path in ("/api/v1/site/appearance", "/api/v1/config/public", "/api/v1/legal"):
            return await route.fulfill(json={"code": 0, "data": {}})
        if path.startswith("/api/"):
            errors.append(f"unexpected API: {path}")
            return await route.abort()
        asset = (dist / ("index.html" if route.request.is_navigation_request() else path.lstrip("/"))).resolve()
        if asset.is_relative_to(dist) and asset.is_file():
            return await route.fulfill(path=asset)
        return await route.abort()

    await page.route("**/*", serve)
    try:
        if seed:
            await page.add_init_script(f"({SEED})({json.dumps([SOURCE, abort])})")
        await page.goto(ORIGIN + ("/focus" if seed else "/guest/tasks"))
        blocked = None
        if unavailable:
            retry = page.get_by_role("button", name="重新确认登录状态")
            await retry.wait_for()
            blocked = await page.evaluate(READ)
            await retry.click()
        login_state = None
        if seed:
            link = page.get_by_role("link", name="体验本机任务")
            await link.wait_for()
            login = urlsplit(page.url)
            if login.path != "/login" or parse_qs(login.query).get("redirect") != ["/focus"]:
                raise RuntimeError(f"Unexpected focus redirect: {login.path}")
            login_state = await page.evaluate(READ)
            if await page.evaluate("window.aborts") != min(1, abort):
                raise RuntimeError("Unexpected abort count before entering guest tasks")
            await link.click()
        await page.get_by_text("游客任务", exact=True).wait_for()
        if urlsplit(page.url).path != "/guest/tasks":
            raise RuntimeError("Guest task route not reached")
        if seed:
            await page.get_by_role("button", name="新建任务").click()
            await page.locator(".task-editor-mask input[maxlength='200']").fill(TITLE)
            await page.get_by_role("button", name="保存", exact=True).click()
        await page.locator(".task-title").filter(has_text=TITLE).wait_for()
        if await page.locator('button[aria-label^="为此任务专注"], a[href="/focus"]').count():
            errors.append("unexpected guest focus control")
        state = await page.evaluate(READ)
        if refreshes != ([503, 401] if unavailable else [401]):
            errors.append(f"refresh sequence {refreshes}")
        if seed and await page.evaluate("window.aborts") != int(abort):
            errors.append("unexpected abort count")
        if errors:
            raise RuntimeError(str(errors))
        if layout:
            return await measure(page)
        return state, blocked, login_state
    except Exception:
        print("Check page:", urlsplit(page.url).path, refreshes, errors, file=sys.stderr)
        raise
    finally:
        await page.close()


async def measure(page):
    samples = []
    for width in (375, 520, 768, 959, 960, 1024, 1280, 1440, 375):
        await page.set_viewport_size({"width": width, "height": 812})
        data = await page.evaluate("""async () => {
          await document.fonts.ready
          await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))
          const width = selector => document.querySelector(selector).getBoundingClientRect().width
          return {
            viewport: innerWidth, shell: width('.app-shell'), list: width('.task-workspace > :is(.page,.page-main)'),
            body: width('.task-body'), title: width('.task-title'),
          }
        }""")
        if data["viewport"] != width:
            raise RuntimeError("Viewport did not reach the requested width")
        data["visible"] = await page.locator(".task-title").filter(has_text=TITLE).is_visible()
        samples.append(data)
    return samples


async def guest_context(browser):
    return await browser.new_context(service_workers="block", reduced_motion="reduce",
                                     viewport={"width": 375, "height": 812})


async def replay(browser, first, target, abort, expected):
    context = await guest_context(browser)
    try:
        initial, _, login = await visit(context, first, seed=True, abort=abort)
        second, blocked, _ = await visit(context, target, seed=False, unavailable=True)
        third, _, _ = await visit(context, target, seed=False)
    finally:
        await context.close()
    states = [login, initial, second, third]
    tasks = initial["tasks"]
    observed = [(row["sessions"], row["flag"], row["receipt"]) for row in states]
    intact = (
        not login["tasks"] and len(tasks) == 1 and tasks[0][0] and tasks[0][1:] == [TITLE, "guest_local"]
        and blocked == initial and all(row["tasks"] == tasks for row in states[1:])
        and all(row["source"] == SOURCE and not row["account"] and row["outbox"] == 0 for row in states)
    )
    return {"storage_ok": bool(intact), "states": observed, "matches": bool(intact and observed == expected)}


async def compare(browser, old, new):
    if (old / "index.html").read_bytes() == (new / "index.html").read_bytes():
        raise ValueError("Expected two distinct dist builds")
    row = [["s900", 900]]
    success = (row, "1", ["s900"])
    empty = ([], None, None)
    cases = [
        ("old-abort", old, 1, [([], "1", None)] * 4),
        ("old-ok", old, 0, [(row, "1", None)] * 4),
        ("new-abort", new, 1, [empty, success, success, success]),
        ("new-abort-twice", new, 2, [empty, empty, success, success]),
        ("new-ok", new, 0, [success] * 4),
    ]
    failed = []
    for name, first, abort, expected in cases:
        result = await replay(browser, first, new, abort, expected)
        print(json.dumps({"case": name, **result}), flush=True)
        if not result["matches"]:
            failed.append(name)
    print("Snapshot differences:", ", ".join(failed) or "none")
    return 3 if failed else 0


async def main(args):
    target = args.target.resolve()
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=args.chromium)
        print("Chromium", browser.version)
        try:
            if args.old:
                return await compare(browser, args.old.resolve(), target)
            context = await guest_context(browser)
            samples = await visit(context, target, seed=True, layout=True)
            for data in samples:
                print(json.dumps(data))
            return 0 if all(d["visible"] and min(d["title"], d["body"]) > 0 for d in samples) else 3
        finally:
            await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path, help="candidate web/dist")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--old", type=Path, help="stage 8 web/dist for upgrade comparison")
    mode.add_argument("--layout", action="store_true", help="measure guest task title across widths")
    parser.add_argument("--chromium", help="optional local Chromium executable")
    sys.exit(asyncio.run(main(parser.parse_args())))
