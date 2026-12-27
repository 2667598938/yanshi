"""EXM-D02。四次启动同一临时 Chromium 目录。仅连接本机合成服务。"""

import os
import secrets
import tempfile
from contextlib import contextmanager

from check_release_ui import ADMIN, LEARNER, server
from playwright.sync_api import expect, sync_playwright

LATEST = "/api/v1/v3/strict-exams/latest"


def main():
    from app.models import User
    from app.tests.conftest import login

    other = ("relaunch@test.invalid", secrets.token_hex(16) + "Az2")

    def prepare(client):
        admin = login(client, *ADMIN)
        reply = client.post(
            "/api/v1/admin/members",
            headers={"Authorization": "Bearer " + admin["access_token"]},
            json={"email": other[0], "password": other[1], "nickname": "隔离学员"},
        )
        assert reply.is_success
        with client.app.state.session_factory.begin() as db:
            db.get(User, reply.json()["data"]["id"]).onboarding_state = "skipped"

    saved = "1. A"
    draft = "1. " + "离线候选稿" * 1922 + "结束"
    assert len(draft) == 9615
    expect.set_options(timeout=15000)
    with (
        server(prepare) as origin,
        tempfile.TemporaryDirectory() as profile,
        sync_playwright() as pw,
    ):

        @contextmanager
        def device(account):
            ctx = pw.chromium.launch_persistent_context(
                profile,
                executable_path=os.environ.get("AI_ADMIN_CHROMIUM"),
                base_url=origin,
                viewport={"width": 390, "height": 844},
                service_workers="block",
                reduced_motion="reduce",
            )
            try:
                ctx.route(
                    "**/*",
                    lambda r: (
                        r.continue_()
                        if r.request.url.startswith(origin + "/")
                        else r.abort()
                    ),
                )
                ctx.clear_cookies()
                auth = ctx.request.post(
                    "/api/v1/auth/login",
                    data={"email": account[0], "password": account[1]},
                )
                assert auth.ok
                headers = {
                    "Authorization": "Bearer " + auth.json()["data"]["access_token"]
                }

                def latest():
                    reply = ctx.request.get(LATEST, headers=headers)
                    assert reply.ok
                    return reply.json()["data"]

                page = ctx.new_page()
                page.set_default_timeout(15000)
                page.add_init_script(
                    "sessionStorage.setItem('yanshi:brand-opening:v2','seen')"
                )
                page.goto("/papers")
                with page.expect_response("**" + LATEST) as load:
                    page.get_by_role("button", name="开始或回查").click()
                assert load.value.ok
                yield ctx, page.locator(".strict-exam"), latest
            finally:
                ctx.close()

        with device(LEARNER) as (ctx, form, latest):
            form.page.get_by_placeholder("例如：数学").fill("数学")
            form.get_by_role("button", name="确认开始严格模考").click()
            answer = form.get_by_label("答题稿", exact=True)
            answer.fill(saved)
            form.get_by_role("button", name="保存答题稿").click()
            expect(form).to_contain_text("第 2 版")
            initial = latest()
            assert initial["revision"] == 2 and initial["answer"] == saved
            ctx.set_offline(True)
            answer.fill(draft)
            expect(form.get_by_role("alert")).to_contain_text("回查")

        with device(other) as (_, form, latest):
            expect(form.get_by_role("button", name="确认开始严格模考")).to_be_visible()
            expect(form.locator("pre")).to_have_count(0)
            assert "离线候选稿" not in form.inner_text() and latest() is None

        with device(LEARNER) as (_, form, latest):
            answer = form.get_by_label("答题稿", exact=True)
            expect(answer).to_have_value(saved)
            expect(answer).not_to_be_editable()
            expect(form.locator("pre")).to_have_text(draft)
            assert latest()["revision"] == 2
            form.get_by_role("button", name="接管答题").click()
            form.page.get_by_role("button", name="确认接管").click()
            expect(answer).to_be_editable()
            expect(answer).to_have_value(saved)
            form.get_by_role("button", name="采用本地稿").click()
            expect(answer).to_have_value(draft)
            form.get_by_role("button", name="保存答题稿").click()
            expect(form).to_contain_text("第 4 版")
            expect(form.locator("pre")).to_have_count(0)

        with device(LEARNER) as (_, form, latest):
            expect(form.get_by_label("答题稿", exact=True)).to_have_value(draft)
            expect(form.locator("pre")).to_have_count(0)
            final = latest()
            assert final["revision"] == 4 and final["answer"] == draft
            for field in ("deadline", "started_at", "attempt_id"):
                assert initial[field] == final[field]
    print(
        "四次重启，9615 字候选稿隔离。本人接管并明确采用后，第 4 版全文、场次及截止时间一致。"
    )


if __name__ == "__main__":
    main()
