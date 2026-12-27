"""Exercise real navigation, local persistence and API writes with a disposable learner.

Build the web client first. See check_release_ui.py for the local dependencies.
Pass an optional destination directory to keep viewport screenshots.
"""

import os
import sys
import time
from pathlib import Path

from check_release_ui import LEARNER, server
from playwright.sync_api import expect, sync_playwright


def check_flow(browser, origin, destination):
    ctx = browser.new_context(
        base_url=origin,
        reduced_motion="reduce",
        service_workers="block",
        viewport={"width": 390, "height": 860},
    )
    ctx.route(
        "**/*",
        lambda route: (
            route.continue_()
            if route.request.url.startswith(origin + "/")
            else route.abort()
        ),
    )
    auth = ctx.request.post(
        "/api/v1/auth/login", data={"email": LEARNER[0], "password": LEARNER[1]}
    )
    assert auth.ok
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on(
        "response", lambda r: errors.append(str(r.status)) if r.status >= 500 else None
    )
    page.add_init_script("sessionStorage.setItem('yanshi:brand-opening:v2','seen')")
    page.set_default_timeout(20000)
    expect.set_options(timeout=15000)
    loc = page.locator

    def button(text):
        return page.get_by_role("button", name=text, exact=True)

    def capture(name, control=None):
        expect(loc(".toast-layer .toast")).to_have_count(0, timeout=7000)
        for width in (320, 390, 1366):
            page.set_viewport_size({"width": width, "height": 860})
            page.evaluate("document.fonts.ready")
            page.evaluate("window.scrollTo(0,0)")
            if name == "coverage":
                loc(".subject-coverage").first.evaluate("el => el.scrollIntoView({block: 'center'})")
            page.wait_for_timeout(150)
            dimensions = page.evaluate("""() => {
              const box = s => document.querySelector(s)?.getBoundingClientRect()
              return {top: box('.mobile-page-search')?.height || 0,
                bottom: box('.tabbar')?.top || innerHeight,
                overflow: document.documentElement.scrollWidth - innerWidth}
            }""")
            assert dimensions["overflow"] <= 1 and dimensions["top"] <= 54, (
                width,
                name,
                dimensions,
            )
            if control:
                box = loc(control).bounding_box()
                assert box and box["y"] + box["height"] <= dimensions["bottom"], (
                    name,
                    width,
                    box,
                )
            if destination:
                page.screenshot(path=destination / f"{width}-{name}.png")
        page.set_viewport_size({"width": 390, "height": 860})
        print("checked", name, flush=True)

    try:
        page.goto("/schools/manage")
        expect(loc(".school-picker")).to_be_enabled()
        loc(".school-picker").select_option(index=1)
        school_name = loc(".school-picker option:checked").inner_text()
        page.get_by_role("switch", name="设为目标院校").click()
        button("保存院校").click()
        expect(loc(".school-title")).to_contain_text("当前目标 · " + school_name)
        capture("school")
        page.goto("/papers")
        expect(loc(".empty-paper")).to_be_visible()
        fields = loc(".form-grid input")
        fields.nth(0).fill("2025")
        fields.nth(1).fill("数学")
        fields.nth(2).fill("108")
        page.get_by_label("满分", exact=True).fill("150")
        page.get_by_label("用时", exact=True).fill("163")
        loc(".extras summary").click()
        page.get_by_label("薄弱知识点").fill("定积分换元")
        page.get_by_label("主要错因").select_option("concept")
        button("保存得分").click()
        expect(loc(".record-list")).to_contain_text("72.0%")
        expect(page.get_by_label("刷次")).to_have_value("2")
        capture("papers", ".form-actions")
        button("记错题").click()
        expect(page.get_by_placeholder("如：极限与连续、进程调度")).to_have_value(
            "定积分换元"
        )
        loc("textarea.big-input").first.fill("换元后，积分上下限如何变化？")
        button("收录错题").click()
        expect(loc(".mk-card")).to_contain_text("定积分换元")
        capture("mistakes")
        loc(".mk-card").press("Enter")
        detail = page.get_by_role("dialog", name="错题详情")
        expect(detail).to_be_visible()
        expect(detail.locator(".stage-next")).to_contain_text("分钟后复习")
        page.keyboard.press("Escape")
        expect(detail).to_have_count(0)
        expect(loc(".mk-card")).to_be_focused()
        loc('.workspace-tab[href="/stats"]').click()
        expect(loc(".review-priorities")).to_contain_text("数学 · 定积分换元")
        capture("stats")
        loc('.workspace-tab[href="/tasks"]').click()
        expect(loc(".task-plan")).to_be_visible()
        capture("tasks-empty", ".task-plan")
        loc(".task-plan").click()
        page.get_by_label("报考专业或方向").fill("计算机科学与技术")
        page.get_by_label("每天可用时间（分钟）").fill("90")
        for subject, target, full in [("数学", "125", "150"), ("英语", "80", "100")]:
            page.get_by_role("checkbox", name=subject, exact=True).check()
            page.get_by_label(subject + "目标分").fill(target)
            page.get_by_label(subject + "满分").fill(full)
        button("保存目标").click()
        expect(loc(".feedback")).to_contain_text("目标已保存")
        page.reload()
        expect(loc(".goal-head")).to_contain_text(school_name)
        expect(loc(".assessment").first).to_contain_text("距目标 17 分")
        expect(loc(".assessment").first).to_contain_text("定积分换元")
        capture("plan")
        button("预览分科任务").click()
        expect(loc(".proposal").first).to_be_visible()
        expect(loc(".subject-coverage")).to_have_count(2)
        expect(loc(".plan-budget").first).to_contain_text("今日已投入 0 分钟")
        expect(loc(".subject-coverage").first).to_contain_text("数学 · 建议")
        loc(".subject-coverage summary").first.click()
        expect(loc(".subject-coverage").first.locator("p")).to_have_count(7)
        capture("coverage")
        items = loc(".proposal input")
        count = items.count()
        assert 12 <= count <= 14, count
        items.last.uncheck()
        page.get_by_role("button", name=f"添加选中 {count - 1} 项").click()
        expect(loc(".feedback")).to_contain_text(f"已添加 {count - 1} 项任务")
        loc(".calendar-link").click()
        expect(loc(".task-row").first).to_be_visible()
        page.reload()
        expect(loc(".task-row")).to_have_count(count - 1)
        capture("tasks", ".task-add")
        loc('.tabbar a[href="/"]').click()
        expect(loc(".start-focus")).to_be_visible()
        capture("home", ".start-focus")
        line = loc(".plan-line").filter(has_text="数学").first
        if line.count():
            title = line.locator(".task-row").inner_text().strip()
            line.locator(".plan-start").click()
        else:
            # 临近午夜，今日预算可能不足。仍从日历中打开已选中的数学任务。
            page.goto("/tasks")
            task = loc(".task-row").filter(has_text="数学").first
            title = task.locator(".task-title").inner_text().strip()
            task.get_by_role("button", name="为此任务专注").click()
        expect(loc("#learning-content")).to_have_value(title)
        expect(loc(".task-focus-result")).to_contain_text("定积分换元")
        capture("task-focus", ".start-btn")
        loc(".start-btn").click()
        end = loc(".active-controls .ctl-end")
        expect(end).to_be_visible()
        # 使用真实经过时间，确认保存、同步、完成任务是三个独立步骤。
        time.sleep(3)
        end.click()
        loc(".sheet button.btn-tomato").click()
        result = loc(".finished-task-result")
        expect(result).to_contain_text("定积分换元")
        expect(result.get_by_role("button")).to_be_enabled()
        expect(loc(".sheet")).to_contain_text("云端已确认", timeout=30000)
        result.get_by_role("button").click()
        expect(result).to_contain_text("此任务已完成")
        headers = {"Authorization": "Bearer " + auth.json()["data"]["access_token"]}
        for _ in range(30):
            response = ctx.request.get("/api/v1/sync/records", headers=headers)
            assert response.ok, response.status
            records = [row["record"] for row in response.json()["data"]["records"] if row["record"]]
            sessions = [item for item in records if item["type"] == "session"]
            assert len(sessions) == 1 and sessions[0]["actualSec"] > 0
            session = sessions[0]
            task = next(row for row in records if row["id"] == session["taskId"])
            assert task["subjectId"] == session["subjectId"] and task["title"] == title
            if task["done"]:
                break
            time.sleep(0.5)
        assert task["done"] and sum(bool(t.get("done")) for t in records if t["type"] == "task") == 1
        print("同科专注与原任务已从隔离服务端读回，秒数", session["actualSec"], flush=True)
        button("完成").last.click()
        page.get_by_role("button", name="跳过复盘").click()
        loc(".active-controls .ctl-end").click()
        page.goto("/plan")
        button("预览分科任务").click()
        expect(loc(".plan-budget").first).to_contain_text("今日已投入 1 分钟")
        capture("after-settlement")
        page.goto("/focus")
        expect(loc(".start-btn")).to_be_visible()
        capture("focus", ".start-btn")
        page.goto("/papers")
        expect(loc(".record-list")).to_contain_text("定积分换元")
        loc(".matrix tbody td").first.click()
        expect(fields.nth(2)).to_be_focused()
        button("去模考 · 180 分钟").click()
        expect(button("开始 3 小时全真模考")).to_be_enabled()
        expect(loc("#learning-content")).to_have_value("2025 年真题模考")
        capture("mock")
        assert not errors, errors
    except Exception:
        print(page.url, loc("#main-content").inner_text()[:750], errors, flush=True)
        raise
    finally:
        ctx.close()


def main():
    destination = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if destination:
        destination.mkdir(parents=True, exist_ok=True)
    with server() as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("AI_ADMIN_CHROMIUM")
        )
        try:
            check_flow(browser, origin, destination)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
