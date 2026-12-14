"""Compare a pre-receipt web archive with a receipt-aware one on the same browser origin."""

import argparse
import asyncio
import json
import subprocess
import sys
from pathlib import Path

from playwright.async_api import async_playwright

from run import ORIGIN, tab


def bundle(web):
    return subprocess.check_output(["node", "replay-197/build.mjs"], cwd=web)


async def replay(context, first, target, abort, lose_flag):
    # A new page on the same origin retains IndexedDB and localStorage.
    # Give each page its own route to prevent reuse of an older bundle.
    states = []
    for index, code in enumerate((first, target, target)):
        async def serve(route):
            if route.request.url == ORIGIN + "/":
                await route.fulfill(content_type="text/html; charset=utf-8", body='<script src="/probe.js"></script>')
            elif route.request.url == ORIGIN + "/probe.js":
                await route.fulfill(content_type="text/javascript; charset=utf-8", body=code)
            else:
                await route.abort()

        await context.route("**/*", serve)
        page = await tab(context, boot=False)
        try:
            state = await page.evaluate("args => probe.migrate(...args)", [index == 0, abort and index == 0])
            if state["aborted"] != int(index == 0 and abort):
                raise RuntimeError("Unexpected fault injection count")
            state["receipt"] = await page.evaluate("probe.receipt()")
            states.append(state)
            if lose_flag and index == 0:
                await page.evaluate("localStorage.removeItem('yanshi:db_migrated_v1')")
                if await page.evaluate("localStorage.getItem('yanshi:db_migrated_v1')") is not None:
                    raise RuntimeError("Could not simulate a missing localStorage flag")
        finally:
            await page.close()
            await context.unroute("**/*", serve)
    return states


def compare(states, rows, flags, receipts):
    def valid(state):
        return (state["guest"] and state["outbox"] == 0 and state["sourceIntact"]
                and state["error"] is None and all(
                    row["id"] == "s900" and row["actualSec"] == 900 for row in state["rows"]
                ))

    result = {
        "counts": [len(state["rows"]) for state in states],
        "flags": [state["flag"] for state in states],
        "receipts": [state["receipt"] for state in states],
        "guest_source_rows_ok": all(map(valid, states)),
    }
    return result, result == dict(counts=rows, flags=flags, receipts=receipts, guest_source_rows_ok=True)


async def run(args):
    old, new = bundle(args.old), bundle(args.target)
    if old == new:
        raise ValueError("Expected distinct pre-receipt and receipt-aware bundles")
    one = ["s900"]
    marked = ["1"] * 3
    cases = [
        ("old-abort", old, True, False, [0, 0, 0], marked, [None] * 3),
        ("old-ok", old, False, False, [1, 1, 1], marked, [None] * 3),
        ("new-abort", new, True, False, [0, 1, 1], [None, "1", "1"], [None, one, one]),
        ("lost-flag", new, False, True, [1, 1, 1], marked, [one] * 3),
    ]
    failed = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=args.chromium)
        print("Chromium", browser.version)
        for name, first, abort, lose_flag, rows, flags, receipts in cases:
            context = await browser.new_context(service_workers="block")
            try:
                states = await replay(context, first, new, abort, lose_flag)
                result, matches = compare(states, rows, flags, receipts)
                print(json.dumps({"case": name, "matches": matches, **result}))
                if not matches:
                    failed.append(name)
            finally:
                await context.close()
        await browser.close()
    print("Snapshot differences:", ", ".join(failed) or "none")
    return 3 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old", type=Path, help="disposable web/ directory for stage 8")
    parser.add_argument("target", type=Path, help="disposable web/ directory for stage 9 or later")
    parser.add_argument("--chromium", help="optional local Chromium executable")
    sys.exit(asyncio.run(run(parser.parse_args())))
