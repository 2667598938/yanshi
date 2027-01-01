"""Isolated #493 A/B test. Run as a module from server, once per fresh process.

Use the loopback fixture in docs/sfu-room-operation.md. Keep native log capture
on. Compare the stock wheel with an explicitly selected LIVEKIT_LIB_PATH in
the same environment. Never load an experimental library in the application.
"""

import asyncio
import hashlib
import json
import multiprocessing
import os
import platform
import subprocess
import sys
import time
from contextlib import AsyncExitStack
from importlib.metadata import distribution
from pathlib import Path

from scripts.check_sfu_loopback import (
    COUNT,
    URL,
    check_frames,
    check_workers,
    expected_frames,
    grants,
    receivers,
    routing_mode,
)


def snapshot(member, mode, notified, received):
    expected = expected_frames(member, mode)
    return {
        "received": len(received),
        "subscribed": len(notified),
        "missing": sorted(expected - received),
        "unexpected": sorted(received - expected),
        "not_subscribed": sorted(expected - notified),
        "first_frame_timeouts": sorted((expected & notified) - received),
        "unexpected_subscriptions": sorted(notified - expected),
    }


def check_result(member, mode, notified, received):
    check_frames(member, mode, received)
    if notified != expected_frames(member, mode):
        raise RuntimeError(f"member {member}: subscription notifications differ from expected")


async def publish(rtc, member, audio, video):
    silence = rtc.AudioFrame(bytes(1920), 48000, 1, 960)
    tick = 0
    while True:
        if tick % 8 == 0:
            pixels = bytes([(member - 1) * 8, tick % 255, 120, 255]) * (160 * 90)
            video.capture_frame(rtc.VideoFrame(160, 90, rtc.VideoBufferType.RGBA, pixels))
        await audio.capture_frame(silence)
        tick += 1
        await asyncio.sleep(0.02)


async def stop_tasks(tasks):
    for task in tasks:
        task.cancel()
    results = await asyncio.gather(*tasks, return_exceptions=True)
    for result in results:
        if isinstance(result, BaseException) and not isinstance(result, asyncio.CancelledError):
            raise result


async def measure(token, member, mode, barrier, report, save):
    from livekit import rtc

    tasks = []
    notified, received = set(), set()
    expected = expected_frames(member, mode)
    start = time.monotonic()

    def elapsed():
        return round((time.monotonic() - start) * 1000)

    async def first_frame(stream, key, timing):
        try:
            async for packet in stream:
                if packet.frame.data:
                    timing.setdefault("first_ms", elapsed())
                    received.add(key)
                    return
        finally:
            await stream.aclose()

    async with AsyncExitStack() as cleanup:
        room = rtc.Room()
        video = rtc.VideoSource(160, 90)
        cleanup.push_async_callback(video.aclose)
        audio = rtc.AudioSource(48000, 1)
        cleanup.push_async_callback(audio.aclose)
        cleanup.push_async_callback(room.disconnect)
        cleanup.push_async_callback(stop_tasks, tasks)
        tracks = report["tracks"] = {}

        @room.on("track_subscribed")
        def on_track(track, publication, participant):
            if track.kind == rtc.TrackKind.KIND_AUDIO:
                kind, stream = "audio", rtc.AudioStream(track)
            elif track.kind == rtc.TrackKind.KIND_VIDEO:
                kind, stream = "video", rtc.VideoStream(track)
            else:
                return
            key = (participant.identity, kind)
            timing = tracks.setdefault("/".join(key), {})
            timing.setdefault("notified_ms", elapsed())
            notified.add(key)
            tasks.append(asyncio.create_task(first_frame(stream, key, timing)))

        cleanup.callback(room.off, "track_subscribed", on_track)
        reconnects = report["reconnecting_ms"] = []
        room.on("reconnecting", lambda: reconnects.append(elapsed()))
        report["phase"] = "connect"
        await room.connect(
            URL, token, options=rtc.RoomOptions(auto_subscribe=False, single_peer_connection=False)
        )
        local = room.local_participant
        if local.identity != str(member):
            raise RuntimeError(f"wrong synthetic identity for {member}")
        await asyncio.to_thread(barrier.wait, 45)
        report["phase"] = "publish"
        await local.publish_track(
            rtc.LocalAudioTrack.create_audio_track("test", audio),
            rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE),
        )
        await local.publish_track(
            rtc.LocalVideoTrack.create_video_track("test", video),
            rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_CAMERA, simulcast=False),
        )
        report["published_ms"] = elapsed()
        tasks.append(asyncio.create_task(publish(rtc, member, audio, video)))

        report["phase"] = "roster"
        others = set(receivers(member, "all"))
        for _ in range(300):
            peers = room.remote_participants
            incomplete = {
                k: len(p.track_publications)
                for k, p in peers.items()
                if len(p.track_publications) != 2
            }
            if set(peers) == others and not incomplete:
                break
            await asyncio.sleep(0.1)
        else:
            report["roster"] = dict(
                missing=sorted(others - peers.keys()),
                extra=sorted(peers.keys() - others),
                incomplete=incomplete,
            )
            raise RuntimeError(f"member {member}: incomplete roster or publications")

        streams = [
            pub
            for sender in receivers(member, mode)
            for pub in peers[sender].track_publications.values()
        ]
        report["phase"] = "ready_barrier"
        await asyncio.to_thread(barrier.wait, 45)
        if mode == "all":
            await asyncio.sleep((member - 1) * 0.3)
        report["phase"] = "receive"
        report["requested_ms"] = elapsed()
        for pub in streams:
            pub.set_subscribed(True)
        for _ in range(120):
            if received == expected:
                break
            await asyncio.sleep(0.25)

        # Persist the frozen sets before any later barrier, cleanup or native abort.
        frames, subscriptions = received.copy(), notified.copy()
        report["cutoff_ms"] = elapsed()
        report["result"] = snapshot(member, mode, subscriptions, frames)
        report["phase"] = "snapshot_barrier"
        save()
        await asyncio.to_thread(barrier.wait, 60)
        report["phase"] = "unsubscribe"
        for pub in streams:
            pub.set_subscribed(False)
        for _ in range(100):
            if not any(pub.subscribed for pub in streams):
                break
            await asyncio.sleep(0.1)
        await asyncio.to_thread(barrier.wait, 30)
        report["late_frames"] = sorted(received - frames)
        report["phase"] = "assertions"
        check_result(member, mode, subscriptions, frames)
        report["phase"] = "cleanup"
    report["phase"] = "complete"


def worker(token, member, mode, barrier, directory):
    report = {"member": member, "mode": mode, "phase": "start", "result": None}
    path = directory / f"member-{member}.json"

    def save():
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(report))
        tmp.replace(path)

    try:
        asyncio.run(asyncio.wait_for(measure(token, member, mode, barrier, report, save), 160))
    except BaseException as exc:
        report["error"] = type(exc).__name__
        barrier.abort()
        raise
    finally:
        save()


def run_clients(directory):
    if URL != "ws://127.0.0.1:17880" or os.environ.get("ROOM_SFU_ENABLED") != "false":
        raise RuntimeError("requires isolated loopback and ROOM_SFU_ENABLED=false")
    mode = routing_mode(os.getenv("LOCAL_SFU_FANOUT"))
    tokens = grants()
    ctx = multiprocessing.get_context("spawn")
    barrier = ctx.Barrier(COUNT)
    workers = [
        ctx.Process(target=worker, args=(token, member, mode, barrier, directory))
        for member, token in enumerate(tokens, 1)
    ]
    for process in workers:
        process.start()
    deadline = time.monotonic() + 180
    for process in workers:
        process.join(max(0, deadline - time.monotonic()))
    # Never terminate a late process or turn a missed deadline into a pass.
    overdue = [i for i, p in enumerate(workers, 1) if p.exitcode is None]
    if overdue:
        (directory / "overdue.json").write_text(json.dumps(overdue))
        for process in workers:
            process.join()
    exits = [p.exitcode for p in workers]
    (directory / "workers.json").write_text(json.dumps(exits))
    check_workers(exits)
    if overdue:
        raise TimeoutError(f"workers over deadline: {overdue}")
    for member in range(1, COUNT + 1):
        report = json.loads((directory / f"member-{member}.json").read_text())
        if report["phase"] != "complete" or report["result"] is None or "error" in report:
            raise RuntimeError(f"member {member}: incomplete evidence")


def observe(directory):
    # Observe the actual main process from outside CPython, after atexit.
    directory.mkdir(mode=0o700, exist_ok=False)
    sdk = distribution("livekit")
    library = Path(
        os.environ.get("LIVEKIT_LIB_PATH", "").strip()
        or sdk.locate_file("livekit/rtc/resources/liblivekit_ffi.so")
    )
    info = {
        "python": platform.python_version(),
        "sdk": sdk.version,
        "ffi_sha256": hashlib.sha256(library.read_bytes()).hexdigest(),
        "mode": routing_mode(os.getenv("LOCAL_SFU_FANOUT")),
    }
    process = subprocess.run(
        [sys.executable, "-m", "scripts.sfu_callback_check", "--clients"],
        stderr=subprocess.PIPE,
        check=False,
    )
    sys.stderr.buffer.write(process.stderr)
    info["main_exit"] = process.returncode
    info["panic"] = any(
        marker in process.stderr.lower()
        for marker in (b"panicked at", b"panic in a function", b"ffi panic:", b"fatal python error")
    )
    (directory / "process.json").write_text(json.dumps(info))
    process.check_returncode()
    if info["panic"]:
        raise RuntimeError("native panic in client logs")


if __name__ == "__main__":
    output = Path(os.environ["LOCAL_SFU_EVIDENCE"])
    if sys.argv[1:] == ["--clients"]:
        run_clients(output)
    elif not sys.argv[1:]:
        observe(output)
    else:
        raise ValueError("run without arguments")
