import time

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
    signal_connections = []

    def monitor_signal(ws):
        signal_connections.append((ws, ws.connect_to_server()))

    tokens = grants()
    try:
        for t in tokens[:2]:
            p = browser.new_page(viewport={"width": 390, "height": 800})
            if pages:
                p.route_web_socket("ws://127.0.0.1:17880/rtc*", monitor_signal)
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
        # Disconnect only the second page's local signaling socket, without
        # reloading the page, replacing the component, or obtaining a new grant.
        before = len(signal_connections)
        assert before
        page_side, server_side = signal_connections[-1]
        page_side.close(code=4001, reason="local reconnect check")
        server_side.close()
        deadline = time.monotonic() + 20
        while len(signal_connections) <= before and time.monotonic() < deadline:
            b.wait_for_timeout(100)
        assert len(signal_connections) > before
        b.wait_for_function(
            """document.querySelector('header span').textContent.includes('2 / 25') &&
            document.querySelectorAll('video').length === 2 &&
            document.querySelectorAll('audio').length === 1 &&
            document.querySelector('audio').volume === 0.4""",
            timeout=20000,
        )
        b.wait_for_function(
            """times => [...document.querySelectorAll('audio,video')].length === 3 &&
            [...document.querySelectorAll('audio,video')].every((el,i) => el.currentTime > times[i])""",
            arg=b.evaluate(
                "[...document.querySelectorAll('audio,video')].map(el => el.currentTime)"
            ),
            timeout=15000,
        )
        print("signaling reconnect, playback and volume OK", flush=True)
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
