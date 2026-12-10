"""cleanup_dev 环境守卫：生产/非开发库拒绝执行，且不触碰数据库文件。"""

import os
import subprocess
import sys
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parents[2]


def run_cleanup(tmp_path, **env):
    full_env = {
        **os.environ,
        "DATABASE_URL": f"sqlite:///{tmp_path}/dev.sqlite",
        **env,
    }
    return subprocess.run(
        [sys.executable, "scripts/cleanup_dev.py"],
        cwd=SERVER_DIR,
        env=full_env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_cleanup_dev_refuses_production(tmp_path):
    result = run_cleanup(tmp_path, ENVIRONMENT="production")
    assert result.returncode != 0
    assert "拒绝执行" in result.stderr + result.stdout
    assert not (tmp_path / "dev.sqlite").exists()


def test_cleanup_dev_refuses_non_dev_database(tmp_path):
    result = run_cleanup(
        tmp_path,
        ENVIRONMENT="development",
        DATABASE_URL=f"sqlite:///{tmp_path}/yanshi.sqlite",
    )
    assert result.returncode != 0
    assert "拒绝执行" in result.stderr + result.stdout
    assert not (tmp_path / "yanshi.sqlite").exists()


def test_cleanup_dev_refuses_non_sqlite(tmp_path):
    result = run_cleanup(
        tmp_path,
        ENVIRONMENT="development",
        DATABASE_URL="postgresql://localhost/yanshi",
    )
    assert result.returncode != 0
    assert "拒绝执行" in result.stderr + result.stdout
