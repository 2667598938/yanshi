"""Smoke-test the built Vue UI against a disposable local API with Playwright.

Run after npm run build, with server dependencies, pytest, playwright and Chromium.
An optional output directory stores a JSON summary and selected synthetic screenshots.
"""

import json
import os
import sys
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from playwright.sync_api import sync_playwright
from starlette.exceptions import HTTPException
from starlette.responses import FileResponse
from starlette.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))
from app.models import User  # noqa: E402
from app.tests import conftest  # noqa: E402

LEARNER = ("learner@example.invalid", "Fixture2028")
ADMIN = ("admin@test.com", "Admin2028")


class Site(StaticFiles):
    async def get_response(self, path, scope):
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404 or path.startswith(("assets/", "api/")):
                raise
            return FileResponse(ROOT / "web/dist/index.html")


_workspace = {}


def unlock(context, origin, response):
    token = response.json()["data"]["access_token"]
    for _ in range(2):
        result = context.request.post(
            origin + "/api/v1/owner/workspace-session",
            data=conftest.workspace_proof(_workspace[origin]),
            headers={"Authorization": "Bearer " + token},
        )
        if result.ok:
            return
    raise AssertionError(result.status)


@contextmanager
def server(prepare=None):
    with (
        tempfile.TemporaryDirectory() as folder,
        contextmanager(conftest.client.__wrapped__)(Path(folder)) as client,
    ):
        app = client.app
        admin = conftest.login(client, *ADMIN)
        auth = {"Authorization": "Bearer " + admin["access_token"]}
        fixture = client.post(
            "/api/v1/admin/members",
            headers=auth,
            json={"email": LEARNER[0], "password": LEARNER[1], "nickname": "林同学"},
        )
        assert fixture.status_code == 200, fixture.text
        with app.state.session_factory() as db:
            member = db.get(User, fixture.json()["data"]["id"])
            member.onboarding_state = "skipped"
            member.exam_date = None
            member.target_school = ""
            db.commit()
        if prepare is not None:
            prepare(client)
        app.mount("/", Site(directory=ROOT / "web/dist", html=True))
        cfg = uvicorn.Config(
            app, host="127.0.0.1", port=0, lifespan="off", log_level="error"
        )
        with cfg.bind_socket() as sock:
            service = uvicorn.Server(cfg)
            thread = threading.Thread(
                target=service.run, kwargs={"sockets": [sock]}, daemon=True
            )
            thread.start()
            try:
                origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
                _workspace[origin] = conftest.workspace_fixture(app.state.settings)
                yield origin
            finally:
                _workspace.pop(origin, None)
                service.should_exit = True
                thread.join(15)


def scan(browser, origin, role, widths, destination, results):
    ctx = browser.new_context(
        base_url=origin, reduced_motion="reduce", service_workers="block"
    )
    ctx.route(
        "**/*",
        lambda route: (
            route.continue_()
            if route.request.url.startswith(origin + "/")
            else route.abort()
        ),
    )
    errors = []
    page = ctx.new_page()
    page.set_default_timeout(20000)
    page.on("pageerror", lambda e: errors.append(str(e)[:180]))
    page.on(
        "response",
        lambda r: (
            errors.append(f"{r.status} {urlsplit(r.url).path}")
            if r.status >= 500
            else None
        ),
    )
    page.add_init_script("sessionStorage.setItem('yanshi:brand-opening:v2','seen')")
    if role != "guest":
        email, password = ADMIN if role == "admin" else LEARNER
        response = ctx.request.post(
            "/api/v1/auth/login", data={"email": email, "password": password}
        )
        assert response.ok, response.status
        if role == "admin":
            unlock(ctx, origin, response)
    entry = {"admin": "/admin", "guest": "/login", "learner": "/"}[role]
    page.goto(entry)
    if role == "admin":
        page.wait_for_selector(".workspace-session")
    page.wait_for_selector("#main-content > :first-child")
    page.evaluate(
        "window.uiRouter = document.querySelector('#app').__vue_app__.config.globalProperties.$router; true"
    )
    paths = page.evaluate(
        "uiRouter.getRoutes().filter(r => !r.redirect && !r.path.includes(':')).map(r => r.path)"
    )
    public = ["/login", "/guest/tasks", "/disclaimer"]
    paths = list(dict.fromkeys(paths))
    if role == "admin":
        routes = [p for p in paths if p.startswith("/admin")]
    elif role == "guest":
        routes = public
    else:
        routes = [p for p in paths if p not in public and not p.startswith("/admin")]
        routes += [
            "/me/" + c for c in ("learning", "content", "account", "group", "data")
        ]
    for width in widths:
        page.set_viewport_size({"width": width, "height": 860})
        for path in routes:
            page.evaluate(
                "async path=>{ await uiRouter.push(path); await document.fonts.ready }",
                path,
            )
            # These two legacy entry points resolve after the room / membership fetch.
            expected = {"/room": "/rooms", "/resources/edit": "/vip"}.get(path, path)
            if expected != path:
                page.wait_for_url(origin + expected, timeout=8000)
            page.wait_for_timeout(360)
            data = page.evaluate("""() => {
              const main = document.querySelector('#main-content')
              const all = [...document.querySelectorAll('button, a[href], [role=button]')]
                .filter(e => e.offsetWidth && e.offsetHeight && e.getClientRects().length && !e.closest('details:not([open]) > :not(summary)'))
              return { actual: location.pathname, title: document.title,
                overflow: Math.max(0,document.documentElement.scrollWidth-innerWidth),
                text: main?.innerText.trim().slice(0,65) || '',
                missing: all.filter(e => ![e.innerText,e.title,e.ariaLabel,e.getAttribute('aria-labelledby'),e.querySelector('img')?.alt].some(v=>v?.trim())).map(e=>e.className).slice(0,10),
                clipped: all.filter(e=>e.getBoundingClientRect().right>innerWidth+2 && !e.closest('nav')).map(e=>e.innerText.slice(0,14)).slice(0,8)}
            }""")
            data.update(
                path=path,
                expected=expected,
                role=role,
                width=width,
                errors=errors.copy(),
            )
            errors.clear()
            results.append(data)
            if destination:
                with (destination / "routes.jsonl").open("a", encoding="utf-8") as log:
                    print(json.dumps(data, ensure_ascii=False), file=log)
                if path in (
                    "/",
                    "/me",
                    "/tasks",
                    "/plan",
                    "/mistakes",
                    "/retest",
                    "/stats",
                    "/resources",
                    "/rooms",
                    "/papers",
                    "/ai",
                    "/login",
                    "/settings/time-nodes",
                    "/admin",
                    "/admin/manual-orders",
                    "/me/account",
                    "/help",
                    "/onboarding",
                    "/vip",
                    "/focus",
                    "/support",
                ):
                    name = path.strip("/").replace("/", "-") or "home"
                    page.screenshot(path=destination / f"{width}-{name}.png")
        print(role, width, len(routes), flush=True)
    ctx.close()


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if out:
        out.mkdir(parents=True, exist_ok=True)
        (out / "routes.jsonl").write_text("")
    results = []
    with server() as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("AI_ADMIN_CHROMIUM")
        )
        try:
            for role in ("guest", "learner", "admin"):
                scan(browser, origin, role, [320, 390, 1366], out, results)
        finally:
            browser.close()
    failed = [
        r
        for r in results
        if r["actual"] != r["expected"]
        or r["missing"]
        or r["clipped"]
        or not r["text"]
        or r["overflow"] > 1
        or r["errors"]
    ]
    for row in failed:
        print(row)
    print(len(results), "route and viewport combinations,", len(failed), "failures")
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
