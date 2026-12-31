"""The local SFU gate must fail closed without a working native log path."""

import asyncio
import os
import subprocess
from types import SimpleNamespace

import pytest

from scripts import check_sfu_loopback as sfu

NATIVE = b"[fixture DEBUG livekit_ffi::room_apis::server] disposing ffi server\n"


@pytest.mark.parametrize(
    "status,log,expected",
    [
        (0, b"", RuntimeError),
        (0, b"disposing ffi server\n", RuntimeError),
        (-6, NATIVE, subprocess.CalledProcessError),
        (1, b"probe failed\n", subprocess.CalledProcessError),
        (0, NATIVE, None),
    ],
)
def test_probe_keeps_stderr_and_requires_native_logging(
    monkeypatch, capsysbinary, status, log, expected
):
    monkeypatch.setenv("LIVEKIT_RTC_CAPTURE_LOGS", "1")
    monkeypatch.setenv("RUST_LOG", "off")

    def probe(command, *, stderr, check, timeout):
        assert timeout == 30
        assert os.environ["LIVEKIT_RTC_CAPTURE_LOGS"] == "0"
        assert os.environ["RUST_LOG"] == "debug"
        assert stderr == subprocess.PIPE and not check
        return subprocess.CompletedProcess(command, status, stderr=log)

    monkeypatch.setattr(subprocess, "run", probe)
    if expected:
        with pytest.raises(expected) as failure:
            sfu.configure_native_logging()
        if status:
            assert failure.value.returncode == status
    else:
        sfu.configure_native_logging()
    assert capsysbinary.readouterr().err == log


def test_hung_probe_keeps_stderr_and_fails(monkeypatch, capsysbinary):
    monkeypatch.setenv("LIVEKIT_RTC_CAPTURE_LOGS", "1")
    monkeypatch.setenv("RUST_LOG", "off")

    def hang(command, *, timeout, **kwargs):
        raise subprocess.TimeoutExpired(command, timeout, stderr=NATIVE)

    monkeypatch.setattr(subprocess, "run", hang)
    with pytest.raises(subprocess.TimeoutExpired):
        sfu.configure_native_logging()
    assert capsysbinary.readouterr().err == NATIVE


def test_unsubscribed_tracks_are_not_first_frame_timeouts():
    audio, video = ("2", "audio"), ("2", "video")
    foreign = ("3", "video")
    subscribed = {audio, foreign}
    received = {foreign}
    report = sfu.frame_report(1, "ring", subscribed, received)
    received.add(audio)
    assert report["missing"] == [audio, video]
    assert report["unexpected"] == report["unexpected_subscriptions"] == [foreign]
    assert report["first_frame_timeouts"] == [audio]
    assert report["not_subscribed"] == [video]
    assert report["received_streams"] == 1


@pytest.mark.parametrize("failure", [None, "task", "room", "audio", "video"])
def test_cleanup_propagates_failures_and_closes_both_sources(failure):
    closed = []

    async def step(name):
        closed.append(name)
        if name == failure:
            raise RuntimeError(name)

    async def consume():
        try:
            if failure != "task":
                await asyncio.Event().wait()
        finally:
            await step("task")

    async def run():
        ready = asyncio.Event()
        callback = object()

        def off(event, fn):
            assert (event, fn) == ("track_subscribed", callback)
            closed.append("off")

        room = SimpleNamespace(off=off, disconnect=lambda: step("room"))
        audio = SimpleNamespace(aclose=lambda: step("audio"))
        video = SimpleNamespace(aclose=lambda: step("video"))
        task = asyncio.create_task(consume())
        asyncio.get_running_loop().call_soon(ready.set)
        await ready.wait()
        await sfu.close_media(room, callback, [task], audio, video)

    if failure:
        with pytest.raises(RuntimeError, match=failure):
            asyncio.run(run())
    else:
        asyncio.run(run())
    assert sorted(closed[:2]) == ["off", "task"]
    assert closed[2:] == ["room", "audio", "video"]
