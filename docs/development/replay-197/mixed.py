"""Keep the first guest tab alive while another build takes over its timer."""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from playwright.async_api import async_playwright

from run import ORIGIN, one_guest
from upgrade import bundle


async def open_tab(context, code):
    async def serve(route):
        if route.request.url == ORIGIN + "/":
            await route.fulfill(content_type="text/html", body='<script src="/probe.js"></script>')
        elif route.request.url == ORIGIN + "/probe.js":
            await route.fulfill(content_type="text/javascript; charset=utf-8", body=code)
        else:
            await route.abort()

    page = await context.new_page()
    await page.route("**/*", serve)
    await page.goto(ORIGIN + "/")
    if not await page.evaluate("Boolean(window.probe && navigator.locks?.request)"):
        raise RuntimeError("Guest bundle or Web Locks unavailable")
    await page.evaluate("probe.boot()")
    return page


async def start(page):
    if not await page.evaluate("probe.start()"):
        raise RuntimeError("Timer did not start")
    return await page.evaluate("probe.timer.current.id")


async def replay(context, old, target, action):
    a = await open_tab(context, old)
    first = await start(a)
    if action == "resume":
        await a.evaluate("probe.timer.pause()")
    b = await open_tab(context, target)
    if await b.evaluate("probe.timer.current?.id") != first:
        raise RuntimeError("Target did not recover first timer")
    if action == "resume":
        await b.evaluate("probe.timer.resume()")
    await b.evaluate("probe.finish()")
    second = await start(b)
    before = await a.evaluate("probe.snapshot()")
    if not before or before["id"] != second or first == second:
        raise RuntimeError("Second timer not visible across tabs")
    # Do not operate on a newly adopted timer or report an unexecuted action as passing.
    if not await a.evaluate(
        "([id, paused]) => probe.timer.current?.id === id && !!probe.timer.current.paused === paused",
        [first, action == "resume"],
    ):
        raise RuntimeError("Old tab no longer holds the expected stale state")
    await a.evaluate({
        "pause": "probe.timer.pause()",
        "resume": "probe.timer.resume()",
        "save": "probe.timer.saveCurrent()",
        "finish": "probe.finish()",
    }[action])
    after = await a.evaluate("probe.snapshot()")
    await a.close()
    await b.close()
    reopened = await open_tab(context, target)
    state = await reopened.evaluate("probe.state()")
    labels = {first: "first", second: "second", None: "none"}
    passed = (after == before and state["current"] == state["stored"] == second
              and one_guest(state, first))
    return {
        "action": action, "pass": passed, "unchanged": after == before,
        "snapshot": labels.get(after and after["id"], "other"),
        "recovered": labels.get(state["current"], "other"),
        "stored": labels.get(state["stored"], "other"),
        "first_saved_once": one_guest(state, first), "outbox": state["outbox"],
    }


async def run(args):
    old, target = bundle(args.old), bundle(args.target)
    print("Identical bundles:", old == target)
    failed = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=args.chromium)
        print("Chromium", browser.version)
        for action in ("pause", "resume", "save", "finish"):
            context = await browser.new_context(service_workers="block")
            try:
                result = await replay(context, old, target, action)
                print(json.dumps(result), flush=True)
                if not result["pass"]:
                    failed.append(action)
            finally:
                await context.close()
        await browser.close()
    print("Failed:", ", ".join(failed) or "none")
    return 3 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old", type=Path, help="web/ directory for the tab left open")
    parser.add_argument("target", type=Path, help="web/ directory for takeover and recovery")
    parser.add_argument("--chromium", help="optional local Chromium executable")
    sys.exit(asyncio.run(run(parser.parse_args())))
