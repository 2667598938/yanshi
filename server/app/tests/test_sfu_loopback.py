"""The acceptance gate must work even when the optional media SDK is absent."""

import pytest

from scripts.check_sfu_loopback import COUNT, check_frames, check_workers, receivers, routing_mode


def test_all_25_subscribe_to_each_other_once():
    assert COUNT == 25
    pairs = [(member, sender) for member in range(1, 26) for sender in receivers(member, "all")]
    assert len(pairs) == 600
    assert set(pairs) == {
        (member, str(sender))
        for member in range(1, 26)
        for sender in range(1, 26)
        if member != sender
    }


def test_ring_wraps_and_typo_cannot_silently_use_ring():
    assert routing_mode(None) == "ring"
    assert routing_mode("ring") == "ring"
    assert routing_mode("all") == "all"
    assert receivers(25, "ring") == ["1"]
    assert receivers(1, "ring") == ["2"]
    for invalid in ("", "ALL", "full", "al"):
        with pytest.raises(ValueError):
            routing_mode(invalid)


def test_gate_requires_audio_and_video_from_every_sender():
    expected = {(str(i), kind) for i in range(2, 26) for kind in ("audio", "video")}
    check_frames(1, "all", expected)
    missing = expected - {("9", "video")}
    for received in (missing, missing | {("1", "video")}, expected | {("26", "audio")}):
        with pytest.raises(RuntimeError):
            check_frames(1, "all", received)
    check_frames(1, "ring", {("2", "audio"), ("2", "video")})


@pytest.mark.parametrize("failure", [1, -15, -6, None])
def test_all_workers_must_exit_normally_even_after_all_frames(failure):
    check_workers([0] * 25)
    with pytest.raises(RuntimeError):
        check_workers([0] * 24 + [failure])
    with pytest.raises(RuntimeError):
        check_workers([0] * 24)
