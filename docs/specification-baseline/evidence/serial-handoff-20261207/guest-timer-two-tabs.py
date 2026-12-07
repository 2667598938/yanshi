import asyncio
import json

from playwright.async_api import async_playwright


async def main():
    origin = "http://127.0.0.1:27341"
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path="/usr/bin/chromium", args=["--no-sandbox"])
        context = await browser.new_context()
        await context.route(f"{origin}/local-verification", lambda route: route.fulfill(
            status=200, content_type="text/html",
            body="<main id='app'></main><script type='module' src='/src/main.js'></script>",
        ))
        tabs = [await context.new_page(), await context.new_page()]
        for page in tabs:
            await page.goto(f"{origin}/local-verification")
            await page.wait_for_function("Boolean(document.querySelector('#app').__vue_app__)")
            await page.evaluate("""async () => {
                const { useTimerStore } = await import('/src/stores/timer.js')
                const { db, activeAccountId, currentKey } = await import('/src/db/index.js')
                const pinia = document.querySelector('#app').__vue_app__.config.globalProperties.$pinia
                window.verification = { timer: useTimerStore(pinia), db, activeAccountId, currentKey }
                if (activeAccountId() !== null) throw Error('expected guest account')
            }""")
        starts = await asyncio.gather(*(page.evaluate("""async () => {
            const { timer } = window.verification
            const started = await timer.start({ subjectId: 'math', planMin: 25 })
            return { started, id: timer.current?.id, source: timer.current?.source }
        }""") for page in tabs))
        await asyncio.sleep(2)
        results = await asyncio.gather(*(page.evaluate("""async () => {
            const { timer } = window.verification
            if (!timer.current) return false
            return Boolean(await timer.finish(false))
        }""") for page in tabs))
        state = await tabs[0].evaluate("""async () => {
            const { db, currentKey } = window.verification
            return {
                sessions: (await db.sessions.toArray()).map(({ id, source, actualSec }) => ({ id, source, actualSec })),
                outbox: await db.outbox.count(),
                current: JSON.parse(localStorage.getItem(currentKey())),
            }
        }""")
        print(json.dumps({
            "browser": browser.version, "starts": starts, "finishes": results, "state": state,
        }, ensure_ascii=False))
        await browser.close()
        assert state["outbox"] == 0, "guest sessions must remain local"
        assert all(row["actualSec"] >= 2 for row in state["sessions"]), "timers must record actual overlapping time"
        assert sum(result["started"] for result in starts) == 1, "both guest tabs obtained local timer write access"
        assert len(state["sessions"]) == 1, "exactly one guest session should be saved"


asyncio.run(main())
