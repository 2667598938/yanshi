"""Local only. Requires native stderr logging (livekit/python-sdks#1015).

The released 1.4.0 wheel ignores LIVEKIT_RTC_CAPTURE_LOGS. Run the probe before
creating any grants. Keep stderr private, as native debug logs can contain
connection details. The isolated Linux setup in issue #493 uses Python SDK
eea5437dd61e4ea604990ae67e9cb9da4a2d702c with native FFI 0.20.0.
"""

import asyncio
import json
import multiprocessing
import os
import secrets
import subprocess
import sys
import time
from contextlib import AsyncExitStack
from datetime import timedelta
from pathlib import Path

COUNT = 25
URL = "ws://127.0.0.1:17880"


def configure_native_logging():
    # Both SDK builds report 1.4.0. Check the actual native log path in a
    # disposable process, without initializing a native runtime in the parent.
    os.environ["LIVEKIT_RTC_CAPTURE_LOGS"] = "0"
    os.environ["RUST_LOG"] = "debug"
    try:
        probe = subprocess.run(
            [
                sys.executable,
                "-c",
                "import asyncio; from livekit import rtc; "
                "asyncio.run(rtc.AudioSource(48000, 1).aclose())",
            ],
            stderr=subprocess.PIPE,
            check=False,
            timeout=30,
        )
    except subprocess.TimeoutExpired as exc:
        sys.stderr.buffer.write(exc.stderr or b"")
        sys.stderr.buffer.flush()
        raise
    sys.stderr.buffer.write(probe.stderr)
    sys.stderr.buffer.flush()
    probe.check_returncode()
    if not any(
        b" DEBUG livekit_ffi::room_apis::server] disposing ffi server" in line
        for line in probe.stderr.splitlines()
    ):
        raise RuntimeError(
            "Native stderr logging not verified. Use the SDK with livekit/python-sdks#1015 "
            "as described in issue #493. The published livekit 1.4.0 wheel is insufficient."
        )


def grants():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.config import Settings
    from app.database import Base
    from app.models import Room, RoomMember, User
    from app.services.room_sfu import issue_token
    from app.time import utcnow

    # Deliberately never read application environment or a production database.
    secret = Path(os.environ["LOCAL_SFU_CONFIG"]).read_text().split("localtest: ", 1)[1].strip()
    settings = Settings.model_construct(
        room_sfu_api_key="localtest",
        room_sfu_api_secret=secret,
        room_sfu_enabled=True,
        room_sfu_url=URL,
        features="av_room",
    )
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.info["settings"] = settings
        users = [
            User(
                email=f"local{i}@example.invalid",
                nickname=f"fixture{i}",
                password_hash="unused",
                vip_until=utcnow() + timedelta(hours=1),
            )
            for i in range(COUNT)
        ]
        db.add_all(users)
        db.flush()
        room = Room(
            id=secrets.randbelow(1000000000) + 1,
            name="Loopback",
            owner_id=users[0].id,
            code="SYNTH",
            capacity=COUNT,
            room_type="av_room",
            media_mode="sfu",
        )
        db.add(room)
        db.flush()
        db.add_all(
            [RoomMember(room_id=room.id, user_id=user.id, sharing_confirmed=True) for user in users]
        )
        db.flush()
        return [issue_token(db, user, room.id)["token"] for user in users]


def routing_mode(value):
    if value is None:
        return "ring"
    if value not in ("ring", "all"):
        raise ValueError("LOCAL_SFU_FANOUT must be ring or all")
    return value


def receivers(member, routing):
    if routing == "ring":
        return [str(member % COUNT + 1)]
    return [str(sender) for sender in range(1, COUNT + 1) if sender != member]


def expected_frames(member, routing):
    return {(sender, kind) for sender in receivers(member, routing) for kind in ("audio", "video")}


def check_frames(member, routing, received):
    expected = expected_frames(member, routing)
    if received != expected:
        raise RuntimeError(
            f"member {member}: missing={sorted(expected - received)}, "
            f"unexpected={sorted(received - expected)}"
        )


def check_workers(exitcodes):
    if len(exitcodes) != COUNT or any(code != 0 for code in exitcodes):
        raise RuntimeError(f"media check failed: {exitcodes}")


def frame_report(member, routing, subscribed, snapshot):
    expected = expected_frames(member, routing)
    return dict(
        first_member=member,
        members=1,
        subscriptions=len(expected),
        subscribed=len(subscribed),
        received_streams=len(snapshot),
        missing=sorted(expected - snapshot),
        unexpected=sorted(snapshot - expected),
        first_frame_timeouts=sorted((expected & subscribed) - snapshot),
        not_subscribed=sorted(expected - subscribed),
        unexpected_subscriptions=sorted(subscribed - expected),
        routing=routing,
    )


async def close_media(room, on_track, tasks, audio, video):
    # Drain Python tasks before disconnecting and always close both sources.
    # Disconnect does not drain native log callbacks. They must stay native.
    async with AsyncExitStack() as cleanup:
        cleanup.push_async_callback(video.aclose)
        cleanup.push_async_callback(audio.aclose)
        cleanup.push_async_callback(room.disconnect)
        room.off("track_subscribed", on_track)
        for task in tasks:
            task.cancel()
        for result in await asyncio.gather(*tasks, return_exceptions=True):
            if isinstance(result, BaseException) and not isinstance(result, asyncio.CancelledError):
                raise result


async def run(token, member, routing, barrier):
    from livekit import rtc

    room = rtc.Room()
    audio = rtc.AudioSource(48000, 1)
    video = rtc.VideoSource(160, 90)
    tasks = []
    received = set()
    subscribed = set()
    expected = expected_frames(member, routing)

    async def consume(stream, key):
        try:
            async for item in stream:
                if item.frame.data:
                    received.add(key)
                    break
        finally:
            await stream.aclose()

    @room.on("track_subscribed")
    def on_track(track, publication, participant):
        if track.kind == rtc.TrackKind.KIND_AUDIO:
            stream, kind = rtc.AudioStream(track), "audio"
        elif track.kind == rtc.TrackKind.KIND_VIDEO:
            stream, kind = rtc.VideoStream(track), "video"
        else:
            return
        key = (participant.identity, kind)
        subscribed.add(key)
        tasks.append(asyncio.create_task(consume(stream, key)))

    async def publish_frames():
        silence = rtc.AudioFrame(bytes(1920), 48000, 1, 960)
        frame = 0
        while True:
            if frame % 8 == 0:
                data = bytes([(member - 1) * 8, frame % 255, 120, 255]) * (160 * 90)
                video.capture_frame(rtc.VideoFrame(160, 90, rtc.VideoBufferType.RGBA, data))
            await audio.capture_frame(silence)
            await asyncio.sleep(0.02)
            frame += 1

    phase = "connect"
    try:
        await room.connect(
            URL, token, options=rtc.RoomOptions(auto_subscribe=False, single_peer_connection=False)
        )
        local = room.local_participant
        if local.identity != str(member):
            raise RuntimeError(f"unexpected synthetic identity for member {member}")
        phase = "connected_barrier"
        await asyncio.to_thread(barrier.wait, 45)
        phase = "publish"
        await local.publish_track(
            rtc.LocalAudioTrack.create_audio_track("test", audio),
            rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE),
        )
        await local.publish_track(
            rtc.LocalVideoTrack.create_video_track("test", video),
            rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_CAMERA, simulcast=False),
        )
        tasks.append(asyncio.create_task(publish_frames()))
        phase = "roster_or_publications"
        others = set(receivers(member, "all"))
        for _ in range(300):
            if set(room.remote_participants) == others and all(
                len(p.track_publications) == 2 for p in room.remote_participants.values()
            ):
                break
            await asyncio.sleep(0.1)
        else:
            raise RuntimeError(f"member {member}: incomplete remote roster or publications")

        streams = [
            pub
            for sender in receivers(member, routing)
            for pub in room.remote_participants[sender].track_publications.values()
        ]
        phase = "roster_barrier"
        await asyncio.to_thread(barrier.wait, 45)
        phase = "subscribe"
        # Keep all publishers running. Spread receivers over the original 7.2 s
        # ramp instead of making every peer renegotiate in each of 24 rounds.
        if routing == "all":
            await asyncio.sleep((member - 1) * 0.3)
        for pub in streams:
            pub.set_subscribed(True)
        phase = "first_frames"
        for _ in range(120):
            if received == expected:
                break
            await asyncio.sleep(0.25)
        snapshot = received.copy()
        report = frame_report(member, routing, subscribed, snapshot)
        print(json.dumps(report), flush=True)
        # Freeze the result before waiting. A failed peer must not tear down the
        # publishers other peers still need, or gain extra time to receive frames.
        phase = "snapshot_barrier"
        await asyncio.to_thread(barrier.wait, 60)
        phase = "unsubscribe"
        for pub in streams:
            pub.set_subscribed(False)
        for _ in range(100):
            if not any(pub.subscribed for pub in streams):
                break
            await asyncio.sleep(0.1)
        phase = "unsubscribe_barrier"
        await asyncio.to_thread(barrier.wait, 30)
        phase = "check_frames"
        check_frames(member, routing, snapshot)
        if report["unexpected_subscriptions"]:
            raise RuntimeError(f"member {member}: unexpected subscriptions")
    except BaseException as exc:
        print(
            json.dumps(dict(member=member, phase=phase, error=type(exc).__name__)),
            flush=True,
        )
        raise
    finally:
        await close_media(room, on_track, tasks, audio, video)


def worker(token, member, routing, barrier):
    try:
        asyncio.run(asyncio.wait_for(run(token, member, routing, barrier), 160))
    except BaseException:
        barrier.abort()
        raise


if __name__ == "__main__":
    routing = routing_mode(os.getenv("LOCAL_SFU_FANOUT"))
    configure_native_logging()
    tokens = grants()
    ctx = multiprocessing.get_context("spawn")
    barrier = ctx.Barrier(COUNT)
    # Give each synthetic client its own event loop and native SDK event queue.
    workers = [
        ctx.Process(target=worker, args=(token, member, routing, barrier))
        for member, token in enumerate(tokens, 1)
    ]
    try:
        for process in workers:
            process.start()
        deadline = time.monotonic() + 180
        for process in workers:
            process.join(max(0, deadline - time.monotonic()))
        exits = [process.exitcode for process in workers]
        print(json.dumps(dict(routing=routing, worker_exitcodes=exits)), flush=True)
        check_workers(exits)
    finally:
        # A missing exit code already failed check_workers. Keep the cleanup
        # result separate so a later exit cannot turn a timeout into success.
        overdue = [i for i, p in enumerate(workers, 1) if p.is_alive()]
        for process in workers:
            if process.is_alive():
                process.terminate()
                process.join(5)
        if overdue:
            print(
                json.dumps(dict(overdue=overdue, cleanup_exitcodes=[p.exitcode for p in workers])),
                flush=True,
            )
