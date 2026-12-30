"""Local only. Issue application grants for synthetic members, then send test frames."""

import asyncio
import json
import multiprocessing
import os
import secrets
import time
from datetime import timedelta
from pathlib import Path

COUNT = 25
URL = "ws://127.0.0.1:17880"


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

    try:
        await room.connect(
            URL, token, options=rtc.RoomOptions(auto_subscribe=False, single_peer_connection=False)
        )
        local = room.local_participant
        if local.identity != str(member):
            raise RuntimeError(f"unexpected synthetic identity for member {member}")
        await asyncio.to_thread(barrier.wait, 45)
        await local.publish_track(
            rtc.LocalAudioTrack.create_audio_track("test", audio),
            rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE),
        )
        await local.publish_track(
            rtc.LocalVideoTrack.create_video_track("test", video),
            rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_CAMERA, simulcast=False),
        )
        tasks.append(asyncio.create_task(publish_frames()))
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
        await asyncio.to_thread(barrier.wait, 45)
        # Keep all publishers running. Spread receivers over the original 7.2 s
        # ramp instead of making every peer renegotiate in each of 24 rounds.
        if routing == "all":
            await asyncio.sleep((member - 1) * 0.3)
        for pub in streams:
            pub.set_subscribed(True)
        for _ in range(120):
            if received == expected:
                break
            await asyncio.sleep(0.25)
        snapshot = received.copy()
        print(
            json.dumps(
                dict(
                    first_member=member,
                    members=1,
                    subscriptions=len(expected),
                    subscribed=len(subscribed),
                    received_streams=len(snapshot),
                    missing=sorted(expected - snapshot),
                    unexpected=sorted(snapshot - expected),
                    routing=routing,
                )
            ),
            flush=True,
        )
        # Freeze the result before waiting. A failed peer must not tear down the
        # publishers other peers still need, or gain extra time to receive frames.
        await asyncio.to_thread(barrier.wait, 60)
        for pub in streams:
            pub.set_subscribed(False)
        for _ in range(100):
            if not any(pub.subscribed for pub in streams):
                break
            await asyncio.sleep(0.1)
        await asyncio.to_thread(barrier.wait, 30)
        await asyncio.sleep((member - 1) * 0.05)
        check_frames(member, routing, snapshot)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await room.disconnect()
        await asyncio.sleep(0.5)
        await audio.aclose()
        await video.aclose()


def worker(token, member, routing, barrier):
    try:
        asyncio.run(asyncio.wait_for(run(token, member, routing, barrier), 160))
    except BaseException:
        barrier.abort()
        raise


if __name__ == "__main__":
    routing = routing_mode(os.getenv("LOCAL_SFU_FANOUT"))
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
        for process in workers:
            if process.is_alive():
                process.terminate()
                process.join(5)
