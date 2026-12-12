"""Optional two-hop acceptance. Only a hash-pinned local binary and disposable loopback data."""

import hashlib
import json
import os
import secrets
import socket
import sqlite3
import subprocess
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import httpx
import pytest
import uvicorn
from pydantic import SecretStr
from test_ai_isolated_wallet import AI, data, enable_free_ai, upstream, wallet, wallet_database

from app.models import User
from app.models.ai import AIFreeReservation, AIPlatformModel
from app.services import ai_providers

_BINARY = os.environ.get("YANSHI_LOOPBACK_NEWAPI")
_DIGEST = "95d23909e34ba3c3fd457016c2ad7fa9f4838c795279cf70ed1430132b4360ae"
pytestmark = pytest.mark.skipif(not _BINARY, reason="explicit local NewAPI artifact required")


@contextmanager
def newapi(tmp, vendor):
    binary = Path(_BINARY).resolve(strict=True)
    with binary.open("rb") as src:
        assert hashlib.file_digest(src, "sha256").hexdigest() == _DIGEST
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    token = secrets.token_hex(24)
    env = {
        "HOST": "127.0.0.1",
        "PORT": str(port),
        "GIN_MODE": "release",
        "SESSION_SECRET": secrets.token_hex(32),
        "CRYPTO_SECRET": secrets.token_hex(32),
        "HTTP_PROXY": "http://127.0.0.1:1",
        "HTTPS_PROXY": "http://127.0.0.1:1",
        "NO_PROXY": "127.0.0.1,localhost",
    }

    def launch():
        return subprocess.Popen(
            [str(binary), "--log-dir", "./logs"],
            cwd=tmp,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.STDOUT,
        )

    def ready(api, proc):
        for _ in range(120):
            assert proc.poll() is None, "loopback NewAPI exited"
            try:
                if api.get("/api/setup").status_code == 200:
                    return
            except httpx.TransportError:
                pass
            time.sleep(0.1)
        pytest.fail("loopback NewAPI startup timed out")

    with httpx.Client(base_url=base, trust_env=False) as api:
        proc = launch()
        try:
            ready(api, proc)
            pwd = secrets.token_urlsafe(24)
            assert api.post(
                "/api/setup",
                json={
                    "username": "testowner",
                    "password": pwd,
                    "confirmPassword": pwd,
                    "SelfUseModeEnabled": True,
                },
            ).json()["success"]
            proc.terminate()
            proc.wait(5)
            with sqlite3.connect(tmp / "one-api.db") as db:
                uid = db.execute("select id from users where username='testowner'").fetchone()[0]
                db.execute("update users set quota=10000000 where id=?", (uid,))
                db.execute(
                    'insert into tokens(user_id,key,status,name,expired_time,remain_quota,unlimited_quota,"group") values(?,?,1,?,-1,0,1,?)',
                    (uid, token, "loopback", "default"),
                )
                cid = db.execute(
                    'insert into channels(type,key,status,name,base_url,models,"group",channel_info) values(1,?,1,?,?,?,?,?)',
                    ("dummy", "local", vendor, "gpt-4o-mini", "default", "{}"),
                ).lastrowid
                db.execute(
                    'insert into abilities("group",model,channel_id,enabled,priority,weight) values (?,?,?,1,0,1)',
                    ("default", "gpt-4o-mini", cid),
                )
                db.execute("insert or replace into options(key,value) values('RetryTimes','0')")
            proc = launch()
            ready(api, proc)
            yield base + "/v1", "sk-" + token
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def test_real_newapi_three_deltas_before_eof_and_deterministic_replay(
    wallet, tmp_path, monkeypatch
):
    client, _, member, _, uid, mid, sessions = wallet
    connection, _ = enable_free_ai(wallet, token_limit=30000, budget_minor=200)
    with sessions.begin() as db:
        db.get(AIPlatformModel, mid).provider_model_id = "gpt-4o-mini"
        db.get(User, uid).onboarding_state = "done"
    tls = ai_providers.ssl.create_default_context()
    monkeypatch.setattr(ai_providers.ssl, "create_default_context", lambda **_: tls)
    calls = []
    milestones = []
    delay = float(os.environ.get("YANSHI_LOOPBACK_CHUNK_GAP", "1"))

    class Vendor(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append(request)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for idx, piece in enumerate(["prefix", "middle", "end"]):
                chunk = {
                    "id": "fixture",
                    "object": "chat.completion.chunk",
                    "created": 1700000000,
                    "model": "gpt-4o-mini",
                    "choices": [
                        {
                            "index": 0,
                            "delta": {"content": piece},
                            "finish_reason": "stop" if idx == 2 else None,
                        }
                    ],
                }
                milestones.append(time.monotonic())
                self.wfile.write(("data: " + json.dumps(chunk) + "\n\n").encode())
                self.wfile.flush()
                time.sleep(delay)
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()

    with ThreadingHTTPServer(("127.0.0.1", 0), Vendor) as vendor:
        Thread(target=vendor.serve_forever, daemon=True).start()
        try:
            with newapi(tmp_path, f"http://127.0.0.1:{vendor.server_port}") as (url, key):
                cfg = client.app.state.settings
                cfg.ai_relay_preview_connection_id = connection
                cfg.ai_relay_preview_user_id = uid
                cfg.ai_relay_preview_base_url = url
                cfg.ai_relay_preview_api_key = SecretStr(key)
                body = {"model_id": mid, "content": "Synthetic stream only", "scene": "review"}
                quote = data(client.post(AI + "/quotes", headers=member, json=body))
                body["quote_id"] = quote["quote_id"]
                headers = {**member, "Idempotency-Key": "once-only"}
                with socket.socket() as sock:
                    sock.bind(("127.0.0.1", 0))
                    sock.listen()
                    app = uvicorn.Server(
                        uvicorn.Config(
                            client.app, lifespan="off", access_log=False, log_level="error"
                        )
                    )
                    th = Thread(target=app.run, kwargs={"sockets": [sock]}, daemon=True)
                    th.start()
                    try:
                        with httpx.Client(
                            base_url=f"http://127.0.0.1:{sock.getsockname()[1]}",
                            trust_env=False,
                            timeout=40,
                        ) as browser_transport:
                            chunks = []
                            times = []
                            receipt = None
                            with browser_transport.stream(
                                "POST", AI + "/runs", headers=headers, json=body
                            ) as response:
                                assert response.status_code == 200
                                for line in response.iter_lines():
                                    if line.startswith("data: "):
                                        event = json.loads(line[6:])
                                        if event["type"] == "delta":
                                            chunks.append(event["text"])
                                            times.append(time.monotonic())
                                        if event["type"] == "done":
                                            receipt = event["receipt"]
                        assert chunks == ["prefix", "middle", "end"]
                        assert times[0] < milestones[2]
                        actual_messages = calls[0]["messages"]
                        assert [m["role"] for m in actual_messages] == ["system", "user"]
                        assert "learning-scene-v1/review" in actual_messages[0]["content"]
                        assert "学习复盘" in actual_messages[0]["content"]
                        assert (
                            receipt["debited_units"] == 0
                            and receipt["usage_verification"] == "pending"
                        )
                        replay = client.post(AI + "/runs", headers=headers, json=body)
                        assert receipt["run_id"] in replay.text and len(calls) == 1
                        with sessions() as db:
                            reservation = db.get(AIFreeReservation, receipt["run_id"])
                            assert (
                                reservation.provider_request_id
                                and reservation.actual_tokens is None
                            )
                        if os.environ.get("YANSHI_CHROMIUM"):
                            web = Path(__file__).resolve().parents[3] / "web"
                            cmd = [
                                "node",
                                str(web / "tests" / "ai-newapi-visible.mjs"),
                                f"http://127.0.0.1:{sock.getsockname()[1]}",
                            ]
                            subprocess.run(cmd, check=True, timeout=100)
                            assert len(calls) == 2
                    finally:
                        app.should_exit = True
                        th.join(6)
        finally:
            vendor.shutdown()
