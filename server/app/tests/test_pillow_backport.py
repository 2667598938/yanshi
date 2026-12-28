"""Offline checks for the Pillow build gate. Native checks run at installation."""

import hashlib
import sys

import pytest

from scripts import pillow_backport as build


def test_source_change_stops_before_unpacking(tmp_path, monkeypatch):
    name, (_, digest) = next(iter(build.INPUTS.items()))
    source = tmp_path / "source"
    source.mkdir()
    (source / name).write_bytes(b"corrupt")
    monkeypatch.setattr(build, "INPUTS", {name: ("unused", digest)})
    with pytest.raises(ValueError, match="unexpected SHA-256"):
        build.inputs(tmp_path, source)


def test_bad_artifact_stops_before_pip(tmp_path, monkeypatch):
    (tmp_path / build.BUILD).write_bytes(b"tampered")
    monkeypatch.setattr(build.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sys.implementation, "cache_tag", "cpython-312")
    monkeypatch.setattr(sys, "argv", ["backport", "install", "--out", str(tmp_path)])
    monkeypatch.setattr(build.subprocess, "run", lambda *a, **kw: pytest.fail("ran pip"))
    with pytest.raises(ValueError, match="unexpected SHA-256"):
        build.main()


def test_native_mismatch_rejected_before_boundary(monkeypatch):
    from PIL import ImageMath

    monkeypatch.setattr(build, "NATIVE_SHA", hashlib.sha256(b"wrong").hexdigest())
    monkeypatch.setattr(ImageMath, "lambda_eval", lambda *a, **kw: pytest.fail("unsafe check"))
    with pytest.raises((ValueError, RuntimeError), match="unexpected"):
        build.verify()
