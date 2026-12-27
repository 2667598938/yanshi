"""隔离同账号双端，离线选择、恢复冲突并核对云端两个排期。"""

import os
import time

from check_release_ui import LEARNER, server
from playwright.sync_api import expect, sync_playwright


def prepare(browser, origin):
    ctx = browser.new_context(
        base_url=origin,
        reduced_motion="reduce",
        service_workers="block",
        viewport={"width": 390, "height": 850},
    )
    ctx.route(
        "**/*",
        lambda r: (
            r.continue_() if r.request.url.startswith(origin + "/") else r.abort()
        ),
    )
    auth = ctx.request.post(
        "/api/v1/auth/login", data={"email": LEARNER[0], "password": LEARNER[1]}
    )
    assert auth.ok
    p = ctx.new_page()
    p.add_init_script("sessionStorage.setItem('yanshi:brand-opening:v2','seen')")
    p.goto("/plan")
    p.get_by_label("报考专业或方向").fill("计算机科学与技术")
    p.get_by_label("每天可用时间（分钟）").fill("90")
    p.get_by_role("checkbox", name="数学", exact=True).check()
    p.get_by_label("数学目标分").fill("125")
    p.get_by_label("数学满分").fill("150")
    p.get_by_role("button", name="预览分科任务").click()
    items = p.locator(".proposal input")
    expect(items.first).to_be_visible()
    # 仅保留最后两个日期，临近午夜也不依赖今日剩余预算。
    assert items.count() >= 2
    for i in range(items.count() - 2):
        items.nth(i).uncheck()
    return p, {"Authorization": "Bearer " + auth.json()["data"]["access_token"]}


def main():
    expect.set_options(timeout=20000)
    with server() as origin, sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("AI_ADMIN_CHROMIUM")
        )
        first, headers = prepare(browser, origin)
        second, _ = prepare(browser, origin)

        def read_back(count):
            for _ in range(50):
                res = first.context.request.get("/api/v1/sync/records", headers=headers)
                assert res.ok
                tasks = {
                    row["id"]: row["record"]
                    for row in res.json()["data"]["records"]
                    if (row["record"] or {}).get("type") == "task"
                }
                if len(tasks) == count:
                    return tasks
                time.sleep(0.3)
            raise AssertionError(f"云端任务数为 {len(tasks)}，预期 {count}")

        second.context.set_offline(True)
        for p in (second, first):
            p.get_by_role("button", name="添加选中 2 项").click()
            expect(p.locator(".feedback")).to_contain_text("已添加 2 项任务")
        cloud = read_back(2)
        second.context.set_offline(False)
        second.reload()
        cards = second.locator(".cf-card").filter(has_text="已有同科排期")
        expect(cards).to_have_count(2)
        second.reload()
        expect(cards).to_have_count(2)
        cards.first.get_by_role("button", name="只留云端原任务").click()
        expect(cards).to_have_count(1)
        cards.first.get_by_role("button", name="另存独立任务").click()
        expect(cards).to_have_count(0)
        after = read_back(3)
        for key, value in cloud.items():
            assert after.pop(key) == value
        (copy,) = after.values()
        assert copy["weeklyPractice"] is False and copy["subjectId"] == "math"
        assert copy["scheduledDay"] in {v["scheduledDay"] for v in cloud.values()}
        browser.close()
        print(
            "双端同科两日，断网、重连、刷新、保留云端和另存独立任务后，原两项均未改写。"
        )


if __name__ == "__main__":
    main()
