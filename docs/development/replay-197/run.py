"""Replay guest timer and import scenarios in a disposable web/ checkout."""

import argparse
import asyncio
import json
import subprocess
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
ORIGIN = "http://127.0.0.1:19780"


async def tab(context, boot=True):
    page = await context.new_page()
    await page.goto(ORIGIN + "/")
    if not await page.evaluate("Boolean(window.probe && navigator.locks?.request)"):
        raise RuntimeError("Guest bundle or Web Locks unavailable")
    if boot:
        await page.evaluate("probe.boot()")
    return page


def one_guest(state, first):
    return (
        state["guest"] and state["outbox"] == 0 and len(state["rows"]) == 1
        and state["rows"][0]["id"] == first and state["rows"][0]["source"] == "guest_local"
    )


async def timers(context, action):
    a = await tab(context)
    if action == "concurrent":
        b = await tab(context)
        started = await asyncio.gather(*(p.evaluate("probe.start()") for p in (a, b)))
        if started.count(True) != 1:
            return False, {"started": started}
        owner = (a, b)[started.index(True)]
        first = await owner.evaluate("probe.timer.current.id")
        await owner.evaluate("probe.finish()")
        state = await a.evaluate("probe.state()")
        return one_guest(state, first) and state["stored"] is None, {"started": started}

    if not await a.evaluate("probe.start()"):
        raise RuntimeError("Could not start first timer")
    first = await a.evaluate("probe.timer.current.id")
    if action == "owner":
        await a.evaluate("probe.timer.pause()")
        paused = await a.evaluate("probe.snapshot()")
        await a.evaluate("probe.timer.resume()")
        resumed = await a.evaluate("probe.snapshot()")
        await a.evaluate("probe.finish()")
        state = await a.evaluate("probe.state()")
        toggled = (
            paused["id"] == resumed["id"] == first and paused["paused"] and not resumed["paused"]
        )
        return toggled and one_guest(state, first) and state["stored"] is None, {"toggled": toggled}
    if action == "takeover":
        await a.close()
        b = await tab(context)
        recovered = await b.evaluate("probe.timer.current?.id") == first
        await b.evaluate("probe.finish()")
        state = await b.evaluate("probe.state()")
        return recovered and one_guest(state, first) and state["stored"] is None, {"same": recovered}

    if action == "resume":
        await a.evaluate("probe.timer.pause()")
    b = await tab(context)
    if await b.evaluate("probe.timer.current?.id") != first:
        return False, {"first_restored": False}
    if action == "resume":
        await a.evaluate("probe.timer.resume()")
    await a.evaluate("probe.finish()")
    if not await a.evaluate("probe.start()"):
        return False, {"second_started": False}
    second = await a.evaluate("probe.timer.current.id")
    before = await b.evaluate("probe.snapshot()")
    if first == second or before["id"] != second:
        return False, {"second_persisted": False}
    # Never pause a newly adopted second timer if a later implementation already
    # synchronized the old tab. Record that path separately.
    held = await b.evaluate("probe.timer.current?.id")
    operation = {
        "pause": "probe.timer.pause()",
        "resume": "probe.timer.resume()",
        "save": "probe.timer.saveCurrent()",
        "finish": "probe.finish()",
    }[action]
    if held == first:
        await b.evaluate(operation)
    after = await b.evaluate("probe.snapshot()")
    await a.close()
    await b.close()
    reopened = await tab(context)
    state = await reopened.evaluate("probe.state()")
    labels = {first: "first", second: "second", None: "none"}
    details = {
        "held": labels.get(held, "other"),
        "snapshot": labels.get(after and after["id"], "other"),
        "recovered": labels.get(state["current"], "other"),
        "first_saved_once": one_guest(state, first),
        "outbox": state["outbox"],
    }
    return (
        after == before and state["current"] == state["stored"] == second
        and details["first_saved_once"]
    ), details


async def legacy(context, fault):
    attempts = []
    for index in range(3):
        page = await tab(context, boot=False)
        state = await page.evaluate(
            "args => probe.migrate(...args)", [index == 0, fault and index == 0]
        )
        await page.close()
        attempts.append(state)
    first = attempts[0]
    if sum(s["aborted"] for s in attempts) != int(fault):
        raise RuntimeError("Fault injection count mismatch")
    valid = all(s["guest"] and s["outbox"] == 0 for s in attempts)
    if fault:
        valid = valid and first["sourceIntact"] and not first["flag"] and not first["rows"]
    for state in attempts[int(fault):]:
        rows = state["rows"]
        valid = valid and len(rows) == 1 and rows[0]["id"] == "s900" and rows[0]["actualSec"] == 900
    return valid, {
        "aborts": first["aborted"],
        "first_flag": first["flag"],
        "source_intact": first["sourceIntact"],
        "init_error": first["error"],
        "rows": [len(s["rows"]) for s in attempts],
        "outbox": [s["outbox"] for s in attempts],
    }


async def run(executable):
    code = subprocess.check_output(["node", "replay-197/build.mjs"], cwd=ROOT)

    async def serve(route):
        if route.request.url == ORIGIN + "/":
            await route.fulfill(content_type="text/html; charset=utf-8", body='<script src="/probe.js"></script>')
        elif route.request.url == ORIGIN + "/probe.js":
            await route.fulfill(content_type="text/javascript; charset=utf-8", body=code)
        else:
            await route.abort()

    failed = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=executable)
        print("Chromium", browser.version)
        cases = ("concurrent", "owner", "takeover", "pause", "resume", "save", "finish", "import", "retry")
        for name in cases:
            context = await browser.new_context(service_workers="block")
            try:
                await context.route("**/*", serve)
                if name in ("import", "retry"):
                    passed, detail = await legacy(context, name == "retry")
                else:
                    passed, detail = await timers(context, name)
                if not passed:
                    failed.append(name)
                print(json.dumps({"case": name, "pass": passed, **detail}), flush=True)
            finally:
                await context.close()
        await browser.close()
    print("Failed:", ", ".join(failed) or "none")
    return 3 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium", help="Optional local Chromium executable")
    sys.exit(asyncio.run(run(parser.parse_args().chromium)))
