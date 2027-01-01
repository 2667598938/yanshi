"""Run with the backend Python lock. All subprocess cases are synthetic."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TimingTest(unittest.TestCase):
    def run_case(self, source, expected):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "test_example.py").write_text(source, encoding="utf-8")
            run = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "-p", "tools.pytest_exit_timing"],
                cwd=directory,
                env=dict(os.environ, PYTHONPATH=str(ROOT), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=30,
            )
        self.assertEqual(run.returncode, expected, run.stdout)
        return run.stdout

    def test_shutdown_order_and_tmp_path(self):
        log = self.run_case(
            "import atexit\n"
            "def test_fixture(tmp_path):\n"
            "    (tmp_path / 'data').write_text('synthetic')\n"
            "    atexit.register(print, 'cleanup-marker', flush=True)\n",
            0,
        )
        markers = [
            "phase=configured", "phase=session_finish_start", "phase=session_finish_end",
            "phase=unconfigure_start", "phase=unconfigure_end", "phase=before_test_callbacks",
            "cleanup-marker", "phase=after_test_callbacks",
        ]
        positions = [log.index(marker) for marker in markers]
        self.assertEqual(positions, sorted(positions), log)

    def test_failure_is_not_swallowed(self):
        self.run_case("def test_failure(): assert False\n", 1)

    def test_collection_error_is_not_swallowed(self):
        self.run_case("raise ValueError('synthetic')\n", 2)

    def test_empty_run_does_not_pass(self):
        self.run_case("", 5)


if __name__ == "__main__":
    unittest.main()
