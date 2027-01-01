"""Opt-in timing for the Linux backend CI job (#511). Never log test data."""

import atexit
import sys
import threading
import time
from pathlib import Path

import pytest

_START = time.monotonic()


def _children():
    # Linux reports children per task. A thread can exit mid-sample.
    try:
        return sum(len(f.read_text().split()) for f in Path("/proc/self/task").glob("*/children"))
    except OSError:
        return "unknown"


def _mark(phase):
    # No traces, thread names, paths or command lines. Never join or stop a thread.
    try:
        workers = sum(
            not thread.daemon and thread is not threading.main_thread()
            for thread in threading.enumerate()
        )
        sys.stdout.flush()
        print(
            f"pytest-timing phase={phase} elapsed_s={time.monotonic() - _START:.3f}"
            f" cpu_s={time.process_time():.3f} non_daemon_workers={workers} children={_children()}",
            file=sys.__stderr__,
            flush=True,
        )
    except (OSError, ValueError):
        # A runner may already have closed stderr during cancellation.
        pass


def pytest_configure(config):
    _mark("configured")
    # atexit is LIFO. The two markers bracket callbacks registered during tests,
    # not all CPython finalization. The shell records actual process exit.
    atexit.register(_mark, "after_test_callbacks")


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_sessionfinish(session, exitstatus):
    _mark("session_finish_start")
    try:
        return (yield)
    finally:
        _mark("session_finish_end")


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_unconfigure(config):
    _mark("unconfigure_start")
    try:
        return (yield)
    finally:
        _mark("unconfigure_end")
        atexit.register(_mark, "before_test_callbacks")
