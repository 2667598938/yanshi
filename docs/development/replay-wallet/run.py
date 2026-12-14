"""Reproduce the wallet migration boundary on two disposable SQLite copies."""

import os
import secrets
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CANDIDATE = "8589308188324fb6b6bba083d3d15eeec86091f7"
BEFORE = "e40b76fd213a"
AFTER = "f8c47a13e021"
VALUE = '{"fixture":true}'


def migrate(db, *args, blocked=False):
    env = dict(
        HOME=str(db.parent), PATH=os.defpath, ENVIRONMENT="test",
        JWT_SECRET=secrets.token_hex(32), AI_KEY_ENC_SECRET=secrets.token_hex(32),
        DATABASE_URL="sqlite:///" + db.as_posix(),
    )
    result = subprocess.run(
        [sys.executable, "-I", "-m", "alembic", *args],
        cwd=db.parent / "server", env=env, capture_output=True, text=True,
    )
    print(db.name, *args, result.returncode, flush=True)
    if blocked:
        if result.returncode != 1 or "Cannot discard recorded wallet stream outcomes" not in result.stderr:
            raise RuntimeError("expected the recorded-outcome downgrade guard", result.stderr[-800:])
    elif result.returncode:
        raise RuntimeError(result.stderr[-800:])


def seed(conn):
    conn.executescript("""
        PRAGMA foreign_keys=ON;
        INSERT INTO users (id,email,password_hash,nickname,role,status,created_at)
        VALUES (42,'fixture@example.invalid','unused','fixture','member','active',CURRENT_TIMESTAMP);
        INSERT INTO ai_platform_connections (id,name,protocol,base_url,key_cipher,enabled,revision)
        VALUES ('c','c','mock','https://example.invalid','unused',0,1);
        INSERT INTO ai_platform_models (id,connection_id,provider_model_id,name,capabilities,
            verified_capabilities,status,access,revision)
        VALUES ('m','c','mock','mock','[]','[]','draft','restricted',1);
        INSERT INTO ai_wallet_runs (id,user_id,model_id,request_key,request_hash,policy,allocation,
            quoted_max,debited,state,expires_at,created_at)
        VALUES ('r',42,'m','a','b','{}','{}',0,0,'reserved',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP);
    """)
    return conn.execute("SELECT * FROM ai_wallet_runs").fetchone()


def verify(db, revision, original, value):
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT version_num FROM alembic_version").fetchall() == [(revision,)]
        assert not conn.execute("PRAGMA foreign_key_check").fetchall()
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        rows = conn.execute("SELECT * FROM ai_wallet_runs").fetchall()
        assert rows == [original if revision == BEFORE else (*original, value)]


def replay(work):
    with tempfile.TemporaryFile() as stream:
        subprocess.run(["git", "archive", CANDIDATE, "server"], cwd=ROOT, stdout=stream, check=True)
        stream.seek(0)
        with tarfile.open(fileobj=stream) as archive:
            archive.extractall(work, filter="data")
    if (work / "server/.env").exists():
        raise RuntimeError("refusing to load an archived .env")
    source = work / "source.sqlite"
    migrate(source, "upgrade", BEFORE)
    with closing(sqlite3.connect(source)) as conn:
        original = seed(conn)
    verify(source, BEFORE, original, None)
    migrate(source, "upgrade", "head")
    verify(source, AFTER, original, None)
    for name, value in [("null", None), ("json", VALUE)]:
        db = work / f"{name}.sqlite"
        with closing(sqlite3.connect(source)) as old, closing(sqlite3.connect(db)) as copy:
            old.backup(copy)
            if value is not None:
                copy.execute("UPDATE ai_wallet_runs SET stream_outcome=?", (value,))
                copy.commit()
        migrate(db, "downgrade", BEFORE, blocked=value is not None)
        if value is None:
            verify(db, BEFORE, original, None)
            migrate(db, "upgrade", "head")
        verify(db, AFTER, original, value)
        migrate(db, "check")
    print(CANDIDATE, "both cases passed")


if __name__ == "__main__":
    if not __debug__:
        sys.exit("enable Python assertions before running the replay")
    with tempfile.TemporaryDirectory(prefix="yanshi-wallet-") as folder:
        replay(Path(folder).resolve())
