"""Local only. Issue application grants for synthetic members, then send test frames."""

import asyncio
import json
import multiprocessing
import os
import secrets
from datetime import timedelta
from pathlib import Path

from livekit import rtc
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import Base
from app.models import Room, RoomMember, User
from app.services.room_sfu import issue_token
from app.time import utcnow

COUNT = 25
URL = "ws://127.0.0.1:17880"


def grants():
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


async def run(tokens, start, barrier):
    rooms = [rtc.Room() for _ in tokens]
    received = set()
    full = os.getenv("LOCAL_SFU_FANOUT") == "all"
    tasks = []
    sources = []

    async def consume(stream, key):
        try:
            async for item in stream:
                if item.frame.data:
                    received.add(key)
                    break
        finally:
            await stream.aclose()

    async def join(i, token):
        room = rooms[i]

        @room.on("track_subscribed")
        def subscribed(track, publication, participant):
            if track.kind == rtc.TrackKind.KIND_AUDIO:
                stream = rtc.AudioStream(track)
            else:
                stream = rtc.VideoStream(track)
            tasks.append(
                asyncio.create_task(consume(stream, (i, participant.identity, track.kind)))
            )

        await room.connect(
            URL, token, options=rtc.RoomOptions(auto_subscribe=False, single_peer_connection=False)
        )

    async def publish(i):
        local = rooms[i].local_participant
        audio = rtc.AudioSource(48000, 1)
        video = rtc.VideoSource(160, 90)
        sources.append((audio, video))
        await local.publish_track(
            rtc.LocalAudioTrack.create_audio_track("test", audio),
            rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE),
        )
        await local.publish_track(
            rtc.LocalVideoTrack.create_video_track("test", video),
            rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_CAMERA, simulcast=False),
        )

    async def publish_frames():
        silence = rtc.AudioFrame(bytes(1920), 48000, 1, 960)
        frame = 0
        while True:
            if frame % 8 == 0:
                for index, (_, video) in enumerate(sources):
                    data = bytes([(start + index) * 8, frame % 255, 120, 255]) * (160 * 90)
                    video.capture_frame(rtc.VideoFrame(160, 90, rtc.VideoBufferType.RGBA, data))
            await asyncio.gather(*(audio.capture_frame(silence) for audio, _ in sources))
            await asyncio.sleep(0.02)
            frame += 1

    try:
        await asyncio.gather(*(join(i, t) for i, t in enumerate(tokens)))
        await asyncio.to_thread(barrier.wait, 45)
        for i in range(len(rooms)):
            await publish(i)
        tasks.append(asyncio.create_task(publish_frames()))
        for _ in range(300):
            if all(
                len(room.remote_participants) == COUNT - 1
                and all(len(p.track_publications) == 2 for p in room.remote_participants.values())
                for room in rooms
            ):
                break
            await asyncio.sleep(0.1)
        expected = set()
        subscriptions = []
        for i, room in enumerate(rooms):
            assert len(room.remote_participants) == COUNT - 1
            targets = list(room.remote_participants) if full else [str((start + i + 1) % COUNT + 1)]
            streams = []
            for sender in targets:
                pubs = room.remote_participants[sender].track_publications
                assert len(pubs) == 2
                for pub in pubs.values():
                    expected.add((i, sender, pub.kind))
                    streams.append(pub)
            subscriptions.append(streams)
        await asyncio.to_thread(barrier.wait, 45)
        for slot in range(0, len(subscriptions[0]), 2):
            for streams in subscriptions:
                for pub in streams[slot : slot + 2]:
                    pub.set_subscribed(True)
            await asyncio.sleep(0.3)
        for _ in range(120):
            if received == expected:
                break
            await asyncio.sleep(0.25)
        print(
            json.dumps(
                dict(
                    first_member=start + 1,
                    members=len(rooms),
                    subscriptions=len(expected),
                    received_streams=len(received),
                    routing="all" if full else "ring",
                )
            ),
            flush=True,
        )
        assert received == expected and len(received) == 2 * len(rooms) * (COUNT - 1 if full else 1)
        await asyncio.to_thread(barrier.wait, 60)
        # Drain subscriptions before destroying the native peer connections.
        for streams in subscriptions:
            for pub in streams:
                pub.set_subscribed(False)
            await asyncio.sleep(0.15)
        for _ in range(100):
            if not any(pub.subscribed for streams in subscriptions for pub in streams):
                break
            await asyncio.sleep(0.1)
        await asyncio.to_thread(barrier.wait, 30)
        await asyncio.sleep(start * 0.05)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for room in rooms:
            await room.disconnect()
        await asyncio.sleep(0.5)
        for audio, video in sources:
            await audio.aclose()
            await video.aclose()


def worker(tokens, start, barrier):
    try:
        asyncio.run(asyncio.wait_for(run(tokens, start, barrier), 160))
    except BaseException:
        barrier.abort()
        raise


if __name__ == "__main__":
    tokens = grants()
    ctx = multiprocessing.get_context("spawn")
    barrier = ctx.Barrier(5)
    workers = [
        ctx.Process(target=worker, args=(tokens[i : i + 5], i, barrier)) for i in range(0, COUNT, 5)
    ]
    try:
        for process in workers:
            process.start()
        for process in workers:
            process.join(180)
            if process.exitcode != 0:
                raise SystemExit(f"media check failed ({process.exitcode})")
    finally:
        for process in workers:
            if process.is_alive():
                process.terminate()
                process.join(5)
