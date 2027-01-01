"""Offline assertions for the isolated #493 runner. No RTC dependency."""

import asyncio
import json
import subprocess
from unittest.mock import Mock

import pytest

from scripts import sfu_callback_check as probe


@pytest.mark.parametrize(("mode", "streams"), [("ring", 50), ("all", 1200)])
def test_exact_sets(mode, streams):
    total = 0
    for member in range(1, 26):
        wanted = probe.expected_frames(member, mode)
        probe.check_result(member, mode, wanted, wanted)
        total += probe.snapshot(member, mode, wanted, wanted)["received"]
    assert total == streams


def test_missing_notification_is_distinct_from_missing_first_frame():
    notified = {("1", "audio"), ("2", "video")}
    frames = {("2", "video")}
    report = probe.snapshot(25, "ring", notified, frames)
    frames.add(("1", "audio"))
    assert report["not_subscribed"] == [("1", "video")]
    assert report["first_frame_timeouts"] == [("1", "audio")]
    assert report["missing"] == [("1", "audio"), ("1", "video")]
    assert report["unexpected"] == report["unexpected_subscriptions"] == [("2", "video")]
    expected = probe.expected_frames(25, "ring")
    for events, received in [(notified, expected), (expected, frames)]:
        with pytest.raises(RuntimeError):
            probe.check_result(25, "ring", events, received)


def test_cleanup_order_and_error():
    async def exercise():
        closed = []

        async def consume():
            try:
                await asyncio.Event().wait()
            finally:
                closed.append("stream")
                raise ValueError("close failed")

        started = asyncio.Event()

        async def publish():
            try:
                started.set()
                await asyncio.Event().wait()
            finally:
                closed.append("publisher")

        tasks = [asyncio.create_task(consume()), asyncio.create_task(publish())]
        await started.wait()
        with pytest.raises(ValueError, match="close failed"):
            await probe.stop_tasks(tasks)
        assert sorted(closed) == ["publisher", "stream"]

    asyncio.run(exercise())


@pytest.mark.parametrize(("code", "error"), [(-6, b""), (1, b""), (0, b"FFI Panic: diagnostic")])
def test_observer_preserves_failure(tmp_path, monkeypatch, code, error):
    monkeypatch.setattr(probe, "distribution", Mock(return_value=Mock(version="1.4.0")))
    monkeypatch.setenv("LIVEKIT_LIB_PATH", __file__)
    monkeypatch.setenv("LOCAL_SFU_FANOUT", "all")
    process = subprocess.CompletedProcess([], code, stderr=error)
    monkeypatch.setattr(probe.subprocess, "run", Mock(return_value=process))
    directory = tmp_path / "round"
    with pytest.raises(subprocess.CalledProcessError if code else RuntimeError):
        probe.observe(directory)
    result = json.loads((directory / "process.json").read_text())
    assert result["main_exit"] == code
    assert result["panic"] == bool(error)
    with pytest.raises(FileExistsError):
        probe.observe(directory)


@pytest.mark.parametrize("failure", [-6, 1, None])
def test_failing_worker_or_late_exit_cannot_pass(tmp_path, monkeypatch, failure):
    monkeypatch.setenv("ROOM_SFU_ENABLED", "false")
    monkeypatch.setenv("LOCAL_SFU_FANOUT", "ring")
    monkeypatch.setattr(probe, "grants", lambda: ["fixture"] * 25)
    context = Mock()
    workers = [Mock(exitcode=0) for _ in range(25)]
    workers[2].exitcode = failure
    if failure is None:

        def join(*args):
            if not args:
                workers[2].exitcode = 0

        workers[2].join.side_effect = join
    context.Process.side_effect = workers
    monkeypatch.setattr(probe.multiprocessing, "get_context", lambda kind: context)
    with pytest.raises(TimeoutError if failure is None else RuntimeError):
        probe.run_clients(tmp_path)
    codes = json.loads((tmp_path / "workers.json").read_text())
    assert len(codes) == 25
    assert codes[2] == (0 if failure is None else failure)
    if failure is None:
        assert json.loads((tmp_path / "overdue.json").read_text()) == [3]
    for worker in workers:
        worker.terminate.assert_not_called()
