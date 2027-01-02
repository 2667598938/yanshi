"""Local-only Chromium checks for the guest store. No public timer route or backend."""

import os
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[3] / "web"
OLD_WEB = os.environ.get("GUEST_PREVIOUS_WEB")
ORIGIN = "http://127.0.0.1/guest-check"
# Compile the actual store and database from each checkout, with its own lockfile.
# Virtual entry points keep the test out of the application and leave dist untouched.
BUNDLE = r"""
import { build } from 'vite'
import { resolve } from 'node:path'
const entry = resolve('./guest-test.js')
const source = `
  import { createPinia } from 'pinia'
  import { useTimerStore } from './src/stores/timer.js'
  import * as api from './src/db/index.js'
  window.api = api
  window.timer = useTimerStore(createPinia())
`
const bundle = await build({
  configFile: false,
  define: { 'process.env.NODE_ENV': '"production"' },
  logLevel: 'error',
  plugins: [{
    name: 'guest-check',
    resolveId(id) { if (id === entry) return id },
    load(id) { if (id === entry) return source },
  }],
  build: { write: false, lib: { entry, formats: ['iife'], name: 'guestCheck' } }
})
const files = bundle.flatMap(item => item.output).filter(file => file.type === 'chunk')
if (files.length !== 1) throw new Error('expected one JS bundle')
process.stdout.write(files[0].code)
"""


def _build(web):
    return subprocess.run(
        ["node", "--input-type=module"],
        input=BUNDLE,
        cwd=web,
        capture_output=True,
        text=True,
        check=True,
        timeout=90,
    ).stdout


@pytest.fixture(scope="module")
def bundles():
    result = {"current": _build(WEB)}
    if OLD_WEB:
        result["previous"] = _build(Path(OLD_WEB).resolve())
    return result


@pytest.fixture(scope="module")
def chromium():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("ROOM_CHROMIUM"))
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def tab(chromium, bundles):
    context = chromium.new_context(service_workers="block")
    context.route("**/*", lambda route: route.abort())

    def open_tab(version="current"):
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route(
            ORIGIN,
            lambda route: route.fulfill(content_type="text/html; charset=utf-8", body="<main/>"),
        )
        page.route(
            ORIGIN + ".js",
            lambda route: route.fulfill(
                content_type="text/javascript; charset=utf-8", body=bundles[version]
            ),
        )
        page.goto(ORIGIN)
        page.add_script_tag(url=ORIGIN + ".js")
        assert not errors
        assert page.evaluate("api.activeAccountId() === null && !!navigator.locks")
        return page

    try:
        yield open_tab
    finally:
        context.close()


def _start(page):
    assert page.evaluate("timer.start({subjectId: 'math', mode: 'stopwatch'})")
    assert page.evaluate("timer.current.source") == "guest_local"
    return page.evaluate("timer.current.id")


@pytest.mark.parametrize("version", ["current", "previous"] if OLD_WEB else ["current"])
@pytest.mark.parametrize("action", ["pause", "resume", "saveCurrent", "finish"])
def test_older_tab_cannot_replace_the_next_round(tab, version, action):
    stale = tab(version)
    first = _start(stale)
    if action == "resume":
        stale.evaluate("timer.pause()")
    owner = tab()
    owner.evaluate("timer.resumeOnLoad()")
    assert owner.evaluate("timer.current.id") == first
    owner.evaluate("timer.finish(false, '', 'abandoned')")
    second = _start(owner)
    assert second != first
    # No current page remains to repair the mirror via a storage event.
    owner.close()
    stale.evaluate(
        "action => action === 'finish' ? timer.finish(false, '', 'abandoned') : timer[action]()",
        action,
    )
    if version == "previous" and action != "finish":
        assert stale.evaluate("JSON.parse(localStorage.getItem(api.currentKey())).id") == first
    stale.close()

    reopened = tab()
    reopened.evaluate("timer.resumeOnLoad()")
    assert reopened.evaluate("timer.current?.id") == second
    assert reopened.evaluate("JSON.parse(localStorage.getItem(api.currentKey())).id") == second
    assert reopened.evaluate("api.db.sessions.toCollection().primaryKeys()") == [first]
    assert reopened.evaluate("api.db.outbox.count()") == 0

    # Restoring a mirror is insufficient if the new tab cannot settle the round.
    reopened.evaluate("timer.finish(false, '', 'abandoned')")
    reopened.close()
    final = tab()
    final.evaluate("timer.resumeOnLoad()")
    assert final.evaluate("timer.current == null")
    assert sorted(final.evaluate("api.db.sessions.toCollection().primaryKeys()")) == sorted(
        [first, second]
    )
    assert final.evaluate(
        "api.db.sessions.toArray().then(rs => rs.every(r => r.source === 'guest_local'))"
    )
    assert final.evaluate("api.db.outbox.count()") == 0


def _snapshot(page):
    return page.evaluate(
        """async () => ({
          rows: (await api.db.sessions.toArray()).map(r => [r.id, r.actualSec]),
          receipt: (await api.db.syncMeta.get('guest:legacy-sessions:v1'))?.value.ids ?? [],
          flag: localStorage.getItem(api.MIGRATE_FLAG),
          outbox: await api.db.outbox.count()
        })"""
    )


@pytest.mark.parametrize("version", ["current", "previous"] if OLD_WEB else ["current"])
@pytest.mark.parametrize("case", ["interrupted", "deleted", "success"])
def test_legacy_migration_across_restarts(tab, version, case):
    original = tab(version)
    source = original.evaluate(
        """() => {
          const raw = JSON.stringify([{id:'old-900', status:'done', actualSec:900, subject:'math'}])
          localStorage.setItem(api.LEGACY_SESS_KEY, raw)
          return raw
        }"""
    )
    if case == "interrupted":
        # Abort the native IndexedDB transaction, whether this build uses put or add.
        original.evaluate(
            """() => {
              window.aborts = 0
              for (const method of ['add', 'put']) {
                const write = IDBObjectStore.prototype[method]
                IDBObjectStore.prototype[method] = function (...args) {
                  const request = write.apply(this, args)
                  if (this.name === 'sessions') {
                    window.aborts++
                    this.transaction.abort()
                  }
                  return request
                }
              }
            }"""
        )
    original.evaluate("api.initDb()")
    row = [["old-900", 900]]
    if case == "interrupted":
        assert original.evaluate("window.aborts") == 1
    else:
        assert _snapshot(original)["rows"] == row
    if case == "deleted":
        original.evaluate("api.db.sessions.delete('old-900')")
    retry = case == "interrupted" and version == "current"
    receipt = ["old-900"] if version == "current" else []
    expected = {
        "rows": row if case == "success" else [],
        "receipt": [] if retry else receipt,
        "flag": None if retry else "1",
        "outbox": 0,
    }
    assert _snapshot(original) == expected
    original.close()

    # An old completion flag without a receipt cannot distinguish an interrupted
    # import from an intentional deletion. Never reassign it to a signed-in user.
    if retry:
        expected.update(rows=row, receipt=receipt, flag="1")
    for _ in range(2):
        page = tab()
        page.evaluate("api.initDb()")
        assert _snapshot(page) == expected
        assert page.evaluate("localStorage.getItem(api.LEGACY_SESS_KEY)") == source
        page.close()

    page = tab()
    for account in (821, 822, None):
        page.evaluate("async id => { await api.activateAccount(id); await api.initDb() }", account)
        if account:
            assert _snapshot(page) == {"rows": [], "receipt": [], "flag": "1", "outbox": 0}
        else:
            assert _snapshot(page) == expected


def test_guest_timer_survives_interrupted_mirror(tab):
    page = tab()
    first = _start(page)
    # Leave space for the authoritative data but less than two snapshots.
    # Measure the current schema rather than assuming a fixed browser quota.
    reserve = page.evaluate(
        """() => localStorage.getItem(api.currentKey() + ':guest-v2').length +
                   Math.floor(api.readCurrentRaw().length / 2)"""
    )
    page.evaluate("timer.finish(false, '', 'abandoned')")
    filled = page.evaluate(
        """reserve => {
          const store = localStorage
          store.setItem('reserve', 'x'.repeat(reserve))
          let count = 0
          for (let n = 1024 * 1024; n >= 1; n = Math.floor(n / 2)) {
            while (count < 60) {
              try {
                store.setItem('fill-' + count, 'x'.repeat(n))
                count++
              } catch (error) {
                if (error.name !== 'QuotaExceededError') throw error
                break
              }
            }
          }
          store.removeItem('reserve')
          return count
        }""",
        reserve,
    )
    assert 0 < filled < 60
    second = _start(page)
    assert second != first
    page.evaluate("timer.pause()")
    assert page.evaluate("localStorage.getItem(api.currentKey())") is None
    assert (
        page.evaluate(
            """() => {
          try { localStorage.setItem(api.currentKey(), api.readCurrentRaw()) }
          catch (error) { return error.name }
        }"""
        )
        == "QuotaExceededError"
    )
    page.evaluate("n => { while (n) localStorage.removeItem('fill-' + --n) }", filled)
    page.close()

    reopened = tab()
    reopened.evaluate("timer.resumeOnLoad()")
    assert reopened.evaluate("timer.current.id") == second
    assert reopened.evaluate("timer.current.paused")
    assert reopened.evaluate("JSON.parse(localStorage.getItem(api.currentKey())).id") == second
    reopened.evaluate("timer.finish(false, '', 'abandoned')")
    assert set(reopened.evaluate("api.db.sessions.toCollection().primaryKeys()")) == {first, second}
    assert reopened.evaluate("api.db.outbox.count()") == 0
