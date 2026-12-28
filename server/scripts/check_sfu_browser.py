from playwright.sync_api import sync_playwright

from scripts.check_sfu_loopback import URL, grants

with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path="/usr/bin/chromium",
        headless=True,
        args=[
            "--use-fake-device-for-media-stream",
            "--use-fake-ui-for-media-stream",
            "--autoplay-policy=no-user-gesture-required",
            "--allow-loopback-in-peer-connection",
            "--disable-background-timer-throttling",
            "--disable-backgrounding-occluded-windows",
        ],
    )
    pages = []
    errors = []
    tokens = grants()
    try:
        for t in tokens[:2]:
            p = browser.new_page(viewport={"width": 390, "height": 800})
            pages.append(p)
            p.on("pageerror", lambda e: errors.append(str(e)[:100]))
            p.goto("http://127.0.0.1:17885/localcheck")
            p.wait_for_function("!!window.mountLocal", timeout=18000)
            p.evaluate(
                "grant=>{window.mountLocal(grant)}", dict(url=URL, token=t, max_participants=25)
            )
            p.get_by_text("开启摄像头共学").click()
            p.get_by_text("关闭音视频").wait_for(timeout=20000)
        for p in pages:
            p.wait_for_function(
                "document.querySelector('header span').textContent.includes('2 / 25') && document.querySelectorAll('video').length===2 && [...document.querySelectorAll('video')].every(v=>v.videoWidth>0) && document.querySelector('audio')?.currentTime>0",
                timeout=20000,
            )
            assert p.evaluate("document.documentElement.scrollWidth<=390")
        print("2 peers bidirectional video and audio OK", flush=True)
        a, b = pages
        a.get_by_text("静音", exact=True).click()
        a.get_by_text("取消静音", exact=True).click()
        a.get_by_text("关闭画面").click()
        b.wait_for_function("document.querySelectorAll('video').length===1")
        a.get_by_text("打开画面").click()
        b.wait_for_function("document.querySelectorAll('video').length===2")
        b.get_by_text("设备与研友音量").click()
        b.locator("input[type=range]").fill("40")
        b.wait_for_function("document.querySelector('audio').volume===0.4")
        print("mute, camera, volume OK", flush=True)
        a.get_by_text("共享屏幕").click()
        b.wait_for_function(
            "document.querySelectorAll('video').length===3 && document.querySelector('.screen video')?.videoWidth>0",
            timeout=15000,
        )
        a.get_by_text("停止共享").click()
        b.wait_for_function("document.querySelectorAll('video').length===2")
        print("screen share OK", flush=True)
        a.get_by_text("关闭音视频").click()
        b.wait_for_function(
            "document.querySelectorAll('video').length===1 && !document.querySelector('audio')"
        )
        a.get_by_text("仅开麦", exact=True).click()
        b.wait_for_function(
            "document.querySelectorAll('video').length===1 && document.querySelector('audio')?.currentTime>0"
        )
        assert not errors
        print("leave, rejoin audio-only OK")
    finally:
        for page in pages:
            print(
                "state",
                page.locator("header span, [role=alert]").all_text_contents(),
                page.locator("video").count(),
            )
        print("errors", errors)
        browser.close()
