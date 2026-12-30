"""After building web/dist, run python -m scripts.check_paper_history from server/.

Uses the test fixture, temporary SQLite and headless Playwright. Set PAPER_CHROMIUM
to a local executable to override the Playwright browser.
"""

import io
import json
import os
import tempfile
import threading
from contextlib import contextmanager, redirect_stdout
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import uvicorn
from playwright.sync_api import expect, sync_playwright
from starlette.responses import FileResponse
from starlette.staticfiles import StaticFiles

from app.models import PaperScore, StarEvent, User
from app.tests import conftest
from app.tests.test_onboarding_register import _register

DIST = Path(__file__).resolve().parents[2] / "web/dist"
SCORES = "/api/v1/v3/paper-scores"


@contextmanager
def isolated_site():
    if os.environ.get("YANSHI_TEST_ROOM_SOCKET") is not None:
        raise RuntimeError("This check requires the temporary SQLite fixture")
    if not (DIST / "index.html").is_file():
        raise RuntimeError("Build web/dist first")
    with (
        tempfile.TemporaryDirectory() as folder,
        contextmanager(conftest.client.__wrapped__)(Path(folder)) as client,
    ):
        app = client.app
        with redirect_stdout(io.StringIO()):  # Keep fixture mail out of the test report.
            owner = _register(client, "papers@test.com")["user"]["id"]
        with app.state.session_factory.begin() as db:
            db.get(User, owner).onboarding_state = "done"
            db.add(StarEvent(user_id=owner, source="paper", ref="legacy", amount=5))
            # First and second attempts on separate pages, plus a different subject.
            db.add(PaperScore(user_id=owner, year=2024, subject="数学", score=120, attempt=1))
            db.add_all(
                PaperScore(user_id=owner, year=2023, subject="英语", score=70, attempt=n)
                for n in range(1, 400)
            )
            db.add(PaperScore(user_id=owner, year=2024, subject="数学", score=135, attempt=2))

        def frontend():
            return FileResponse(DIST / "index.html")

        for path in ("/papers", "/retest", "/login"):
            app.add_api_route(path, frontend, include_in_schema=False)
        app.mount("/", StaticFiles(directory=DIST, html=True))
        config = uvicorn.Config(app, host="127.0.0.1", port=0, lifespan="off", log_level="warning")
        with config.bind_socket() as listener:
            server = uvicorn.Server(config)
            worker = threading.Thread(
                target=server.run, kwargs={"sockets": [listener]}, daemon=True
            )
            worker.start()
            try:
                yield "http://127.0.0.1:" + str(listener.getsockname()[1])
            finally:
                server.should_exit = True
                worker.join(timeout=10)


def verify(page, origin):
    response = page.request.post(
        origin + "/api/v1/auth/login", data={"email": "papers@test.com", "password": "Friend2028"}
    )
    expect(response).to_be_ok()
    session = response.json()["data"]
    headers = {"Authorization": "Bearer " + session["access_token"]}
    page.add_init_script(
        "localStorage.setItem('yanshi:session', JSON.stringify("
        + json.dumps(session["user"])
        + "))"
    )
    cursors = []

    def interrupt_second_page(route):
        query = parse_qs(urlsplit(route.request.url).query)
        assert query["limit"] == ["200"]
        cursors.append(int(query["after_id"][0]))
        if len(cursors) == 2:
            route.abort()
        else:
            route.continue_()

    page.route("**" + SCORES + "?*", interrupt_second_page)
    for path in ("/retest", "/papers"):
        cursors.clear()
        page.goto(origin + path)
        expect(page.get_by_role("alert").filter(has_text="历史得分加载失败")).to_be_visible()
        expect(page.locator(".summary-row")).to_have_count(0)
        if path == "/papers":
            score = page.locator(".form-grid input").nth(2)
            score.fill("142")
            page.locator(".form-grid input").nth(1).fill("数学")
            save = page.get_by_role("button", name="保存得分")
            expect(save).to_be_disabled()
        page.get_by_role("button", name="重试加载").click()
        expect(page.locator(".summary-row")).to_be_visible()
        assert cursors == [0, 200, 0, 200, 400], cursors
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        if path == "/retest":
            expect(page.locator(".summary-row")).to_contain_text("数学 +15.0 分")
            expect(page.locator(".summary-row")).to_contain_text("英语 +0.0 分")
            expect(page.locator(".retest-item").filter(has_text="数学")).to_contain_text("+15.0 分")

    expect(page.locator(".record-list li")).to_have_count(401)
    expect(page.locator(".summary-row")).to_contain_text("按科目查看")
    expect(score).to_have_value("142")
    page.get_by_label("按科目筛选").select_option("数学")
    expect(page.locator(".summary-row")).to_contain_text("127.5 分")
    page.locator(".matrix td").filter(has_text="一刷 120").press("Enter")
    expect(page.get_by_label("刷次", exact=True)).to_have_value("3")
    with page.expect_response(
        lambda r: r.url.endswith(SCORES) and r.request.method == "POST"
    ) as saved:
        save.click()
    assert saved.value.ok and saved.value.json()["data"]["stars_awarded"] == 0
    expect(page.locator(".matrix")).to_contain_text("第 3 次 142")
    expect(page.locator(".trend polyline")).to_have_count(3)
    page.reload()
    expect(page.locator(".record-list li")).to_have_count(402)
    expect(page.locator(".matrix")).to_contain_text("第 3 次 142")
    stars = page.request.get(origin + "/api/v1/v3/stars", headers=headers).json()["data"]
    assert stars["balance"] == 5 and [event["ref"] for event in stars["events"]] == ["legacy"]


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("PAPER_CHROMIUM"))
        for width in (390, 1280):
            with isolated_site() as origin:
                page = browser.new_page(viewport={"width": width, "height": 844})
                page.set_default_timeout(10000)
                verify(page, origin)
                page.close()
                print(
                    f"{width}px: interrupted history, retry, third attempt, reload and legacy balance OK"
                )
        browser.close()
