import datetime as dt
import json
import select
import socket
import ssl
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import StreamRequestHandler, ThreadingTCPServer

import pytest
from conftest import login
from sqlalchemy import update

from app.config import Settings
from app.main import create_app
from app.models import AIConversation, User, UserAIKey
from app.models.ai import (
    AIPlatformAttempt,
    AIPlatformAudit,
    AIPlatformConnection,
    AIPlatformStatementEntry,
)
from app.services import ai_providers
from app.services.security import hash_password
from app.time import utcnow

ADMIN = "/api/v1/admin/ai"
AI = "/api/v1/ai"
KEY = "test-provider-secret-value"
NEXT_KEY = "test-rotated-secret-value"
HOST = "provider.example.com"


@pytest.fixture
def platform(client):
    settings = client.app.state.settings
    settings.ai_key_enc_secret = "fixture-independent-ai-secret-12345678"
    settings.ai_probe_daily_limit = 20
    settings.ai_probe_daily_budget_minor = 100
    settings.ai_probe_currency = "USD"
    with client.app.state.session_factory() as db:
        member = User(
            email="member@example.com", nickname="member", password_hash=hash_password("Member2028")
        )
        db.add(member)
        db.commit()
        uid = member.id
    admin = {
        "Authorization": "Bearer " + login(client, "admin@test.com", "Admin2028")["access_token"]
    }
    member = {
        "Authorization": "Bearer "
        + login(client, "member@example.com", "Member2028")["access_token"]
    }
    return client, admin, member, uid


@pytest.fixture
def upstream(tmp_path, monkeypatch):
    cert, key = tmp_path / "certificate.pem", tmp_path / "key.pem"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-nodes",
            "-newkey",
            "rsa:2048",
            "-days",
            "1",
            "-keyout",
            str(key),
            "-out",
            str(cert),
            "-subj",
            f"/CN={HOST}",
            "-addext",
            f"subjectAltName=DNS:{HOST}",
        ],
        check=True,
        capture_output=True,
    )
    seen = []
    sni = []
    arrived, resume = threading.Event(), threading.Event()
    controls = {
        "reject": False,
        "redirect": False,
        "hold": False,
        "unknown_usage": False,
        "finish_reason": "stop",
        "reject_catalog": False,
        "hold_catalog": False,
        "empty_catalog": False,
        # Model named by a chat reply. None leaves the field out, as the fixture always has.
        "reply_model": None,
    }

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def reference_headers(self, default):
            for name, value in controls.get("reference_headers", [("request-id", default)]):
                self.send_header(name, value)

        def encode_json(self, payload, *, ensure_ascii=True):
            raw = json.dumps(payload, ensure_ascii=ensure_ascii)
            if replacement := controls.get("wire_replacement"):
                raw = raw.replace(*replacement)
            return raw

        def reply(self, payload, code=200, request_id=None):
            data = self.encode_json(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.reference_headers(request_id or controls.get("request_id", "vendor-test-1"))
            if code == 302:
                self.send_header("Location", f"https://{HOST}/other")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            seen.append((self.path, dict(self.headers), None))
            if controls["hold_catalog"]:
                arrived.set()
                resume.wait(timeout=10)
            if controls["reject_catalog"]:
                self.reply(
                    {"error": {"message": self.headers.get("Authorization")}}, 401, request_id=KEY
                )
            elif controls["redirect"]:
                self.reply({}, 302)
            elif controls["empty_catalog"]:
                self.reply({"data": []})
            elif self.path == "/anthropic/models":
                self.reply(
                    {
                        "data": [{"id": "claude-fixture-1"}],
                        "has_more": True,
                        "last_id": "claude-fixture-1",
                    }
                )
            elif self.path == "/anthropic/models?after_id=claude-fixture-1":
                self.reply({"data": [{"id": "claude-fixture-2"}], "has_more": False})
            else:
                self.reply({"data": [{"id": "public-alpha"}, {"id": "public-beta"}]})

        def stream(self, payload):
            parts = controls.get("stream_parts", ["O", "K"])
            anthropic = self.path == "/anthropic/messages"
            model = controls.get("reply_model") or payload["model"]
            rows = []
            if anthropic:
                rows.append(
                    {
                        "type": "message_start",
                        "message": {
                            "model": model,
                            "usage": {
                                "input_tokens": 10,
                                "output_tokens": 1,
                                "cache_read_input_tokens": 5,
                            },
                        },
                    }
                )
                offset = 0
                if controls.get("stream_reasoning"):
                    rows += [
                        {
                            "type": "content_block_start",
                            "index": 0,
                            "content_block": {"type": "thinking", "thinking": ""},
                        },
                        {
                            "type": "content_block_delta",
                            "index": 0,
                            "delta": {
                                "type": "thinking_delta",
                                "thinking": "private fixture reasoning",
                            },
                        },
                        {"type": "content_block_stop", "index": 0},
                    ]
                    offset = 1
                rows.append(
                    {
                        "type": "content_block_start",
                        "index": offset,
                        "content_block": {"type": "text", "text": ""},
                    }
                )
                rows.extend(
                    {
                        "type": "content_block_delta",
                        "index": offset,
                        "delta": {"type": "text_delta", "text": part},
                    }
                    for part in parts
                )
                rows += [
                    {"type": "content_block_stop", "index": offset},
                    {
                        "type": "message_delta",
                        "delta": {"stop_reason": controls.get("stream_stop", "end_turn")},
                        "usage": {
                            "output_tokens": controls.get("completion_tokens", 3),
                            **controls.get("anthropic_final_usage", {}),
                        },
                    },
                    {"type": "message_stop"},
                ]
                if controls["unknown_usage"]:
                    rows[0]["message"]["usage"].pop("input_tokens")
                first_text = 2 + offset * 3
            else:
                rows = [
                    {
                        "model": model,
                        "choices": [
                            {
                                "index": 0,
                                "delta": {
                                    "content": part,
                                    **(
                                        {"reasoning_content": "private fixture reasoning"}
                                        if controls.get("stream_reasoning")
                                        else {}
                                    ),
                                },
                                "finish_reason": None,
                            }
                        ],
                    }
                    for part in parts
                ]
                rows.append(
                    {
                        "choices": [
                            {
                                "index": 0,
                                "delta": {},
                                "finish_reason": controls.get("stream_stop", "stop"),
                            }
                        ]
                    }
                )
                if not controls["unknown_usage"]:
                    rows.append(
                        {
                            "choices": [],
                            "usage": {
                                "prompt_tokens": 10,
                                "completion_tokens": controls.get("completion_tokens", 3),
                                **controls.get("usage_fields", {}),
                            },
                        }
                    )
                rows.append("[DONE]")
                first_text = 0
            if controls.get("stream_incomplete"):
                rows.pop()
            if controls.get("stream_json"):
                self.reply({"choices": []})
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.reference_headers(controls.get("request_id", "native-test-1"))
            self.end_headers()
            try:
                for index, row in enumerate(rows):
                    raw = row if isinstance(row, str) else self.encode_json(row, ensure_ascii=False)
                    frame = ("data: " + raw + "\r\n\r\n").encode()
                    if controls.get("stream_split_bytes"):
                        for byte in frame:
                            self.wfile.write(bytes([byte]))
                        self.wfile.flush()
                    else:
                        self.wfile.write(frame)
                        self.wfile.flush()
                    if index == first_text and controls.get("stream_hold"):
                        arrived.set()
                        resume.wait(timeout=10)
            except (BrokenPipeError, ConnectionResetError, ssl.SSLError):
                pass

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((self.path, dict(self.headers), payload))
            if controls["hold"]:
                arrived.set()
                resume.wait(timeout=10)
            if failure := controls.get("http_failure"):
                status, code = failure
                self.reply({"error": {"code": code, "message": KEY}}, status)
            elif controls["reject"]:
                self.reply(
                    {"error": {"message": self.headers.get("authorization")}}, 400, request_id=KEY
                )
            elif payload.get("stream"):
                self.stream(payload)
            elif self.path == "/anthropic/messages":
                self.reply(
                    {
                        "content": [{"type": "text", "text": "OK"}],
                        "usage": {
                            "input_tokens": 10,
                            "output_tokens": 2,
                            "cache_read_input_tokens": 5,
                        },
                        **(
                            {"model": controls["reply_model"]}
                            if controls["reply_model"] is not None
                            else {}
                        ),
                    }
                )
            else:
                content = payload["messages"][0]["content"]
                message = {
                    "content": controls.get(
                        "reply_content", "red" if isinstance(content, list) else "OK"
                    )
                }
                if "tools" in payload:
                    message = {
                        "tool_calls": [
                            {
                                "function": {
                                    "name": "record_probe",
                                    "arguments": '{"result":"verified"}',
                                }
                            }
                        ]
                    }
                if "max_completion_tokens" in payload:
                    message = {"content": "38", "reasoning_content": "fixture reasoning"}
                usage = (
                    {}
                    if controls["unknown_usage"]
                    else {
                        "prompt_tokens": 10,
                        "completion_tokens": controls.get("completion_tokens", 3),
                        "prompt_tokens_details": {"cached_tokens": 2},
                        "completion_tokens_details": {"reasoning_tokens": 1},
                        **controls.get("usage_fields", {}),
                    }
                )
                self.reply(
                    {
                        "choices": [
                            {"message": message, "finish_reason": controls["finish_reason"]}
                        ],
                        "usage": usage,
                        **(
                            {"model": controls["reply_model"]}
                            if controls["reply_model"] is not None
                            else {}
                        ),
                    }
                )

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(cert, key)
    server_context.set_servername_callback(lambda _socket, name, _context: sni.append(name))
    server.socket = server_context.wrap_socket(server.socket, server_side=True)
    client_context = ssl.create_default_context(cafile=str(cert))
    monkeypatch.setattr(ai_providers.ssl, "create_default_context", lambda: client_context)

    def approved_address(host):
        assert host == HOST
        return [(socket.AF_INET, server.server_address)]

    # Only the approved address source is replaced. HTTP, the socket, TLS and hostname verification are real.
    monkeypatch.setattr(ai_providers, "public_addresses", approved_address)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield seen, sni, controls, arrived, resume
    finally:
        resume.set()
        server.shutdown()
        server.server_close()
        worker.join()


def data(response):
    assert response.status_code == 200, response.text
    return response.json()["data"]


def connection(client, headers, protocol="openai_compatible", suffix="/v1"):
    return data(
        client.post(
            ADMIN + "/connections",
            headers=headers,
            json={
                "name": "Provider",
                "protocol": protocol,
                "base_url": f"https://{HOST}{suffix}",
                "api_key": KEY,
            },
        )
    )


def enable_probes(client, admin, model_id, capabilities):
    return data(
        client.patch(
            f"{ADMIN}/models/{model_id}",
            headers=admin,
            json={
                "capabilities": capabilities,
                "supplier_rates": {
                    "currency": "USD",
                    "input_minor_per_million": 100000,
                    "output_minor_per_million": 200000,
                },
                "probe_max_cost_minor": 10,
            },
        )
    )


@pytest.mark.parametrize(
    ("protocol", "suffix", "paths", "catalog_count"),
    [
        ("openai_compatible", "/v1", ["/v1/models"], 2),
        ("openai_compatible", "/v1", ["/v1/models"], 0),
        (
            "anthropic",
            "/anthropic",
            ["/anthropic/models", "/anthropic/models?after_id=claude-fixture-1"],
            2,
        ),
    ],
)
def test_connection_check_reads_catalog_without_creating_models_or_attempts(
    platform,
    upstream,
    protocol,
    suffix,
    paths,
    catalog_count,
):
    client, admin, member, _ = platform
    cfg = connection(client, admin, protocol, suffix)
    route = f"{ADMIN}/connections/{cfg['id']}/test"
    assert client.post(route).status_code == 401
    assert client.post(route, headers=member).status_code == 403
    assert upstream[0] == []

    upstream[2]["empty_catalog"] = catalog_count == 0
    response = client.post(route, headers=admin)
    assert data(response) == {
        "connection_id": cfg["id"],
        "status": "reachable",
        "catalog_count": catalog_count,
    }
    assert KEY not in response.text
    assert [(path, payload) for path, _, payload in upstream[0]] == [(path, None) for path in paths]
    headers = {key.lower(): value for key, value in upstream[0][0][1].items()}
    if protocol == "anthropic":
        assert headers["x-api-key"] == KEY
    else:
        assert headers["authorization"] == f"Bearer {KEY}"
    assert data(client.get(ADMIN + "/models", headers=admin))["items"] == []
    assert data(client.get(ADMIN + "/logs", headers=admin))["items"] == []
    assert data(client.get(ADMIN + "/overview", headers=admin))["probe_budget"]["attempts"] == 0


def test_connection_check_redacts_supplier_rejection_and_refuses_disabled_or_missing_channels(
    platform, upstream
):
    client, admin, _, _ = platform
    cfg = connection(client, admin)
    route = f"{ADMIN}/connections/{cfg['id']}/test"
    assert client.post(ADMIN + "/connections/missing/test", headers=admin).status_code == 404
    upstream[2]["reject_catalog"] = True
    response = client.post(route, headers=admin)
    assert (response.status_code, response.json()["code"]) == (502, 50221)
    assert KEY not in response.text

    data(client.patch(f"{ADMIN}/connections/{cfg['id']}", headers=admin, json={"enabled": False}))
    assert client.post(route, headers=admin).status_code == 409
    assert len(upstream[0]) == 1


@pytest.mark.parametrize("provider_rejects", [False, True])
def test_connection_check_rejects_a_result_for_a_rotated_key(platform, upstream, provider_rejects):
    client, admin, _, _ = platform
    cfg = connection(client, admin)
    route = f"{ADMIN}/connections/{cfg['id']}"
    _, _, controls, arrived, resume = upstream
    controls["hold_catalog"] = True
    controls["reject_catalog"] = provider_rejects
    with ThreadPoolExecutor() as pool:
        future = pool.submit(client.post, route + "/test", headers=admin)
        try:
            assert arrived.wait(timeout=5)
            data(client.post(route + "/rotate", headers=admin, json={"api_key": NEXT_KEY}))
        finally:
            resume.set()
        response = future.result(timeout=5)
    assert (response.status_code, response.json()["code"]) == (409, 40921)
    assert KEY not in response.text and NEXT_KEY not in response.text


def test_supplier_statement_matches_by_connection_and_keeps_estimate(platform, upstream):
    client, admin, member, _ = platform
    cfg = connection(client, admin)
    model = data(
        client.post(
            ADMIN + "/models",
            headers=admin,
            json={
                "name": "Statement fixture",
                "connection_id": cfg["id"],
                "provider_model_id": "statement-fixture",
            },
        )
    )
    model_id = model["id"]
    route = f"{ADMIN}/connections/{cfg['id']}/statement-entries"
    probe_route = f"{ADMIN}/models/{model_id}/probe"
    payload = {
        "statement_ref": "fixture-doc",
        "line_ref": "line-1",
        "provider_request_id": "vendor-test-1",
        "currency": "USD",
        "amount_minor": 14,
    }
    assert client.post(route, headers=member, json=payload).status_code == 403
    assert client.get(route, headers=member).status_code == 403
    pending = data(client.post(route, headers=admin, json=payload))
    assert pending["status"] == "unmatched" and pending["attempt_id"] is None
    enable_probes(client, admin, model_id, ["text"])
    attempt = data(client.post(probe_route, headers=admin, json={"capability": "text"}))
    assert attempt["estimated_cost_minor"] == 2 and attempt["cost_minor"] is None
    wrong_currency = data(
        client.post(
            route, headers=admin, json={**payload, "line_ref": "currency", "currency": "CNY"}
        )
    )
    assert wrong_currency["status"] == "currency_mismatch" and wrong_currency["attempt_id"] is None
    matched = data(client.post(route, headers=admin, json=payload))
    assert matched["id"] == pending["id"] and matched["attempt_id"] == attempt["id"]
    assert matched["status"] == "amount_difference"
    assert data(client.post(route, headers=admin, json=payload)) == matched
    assert client.post(route, headers=admin, json={**payload, "amount_minor": 0}).status_code == 409
    duplicate = data(
        client.post(route, headers=admin, json={**payload, "line_ref": "another-line"})
    )
    assert duplicate["status"] == "already_reconciled" and duplicate["attempt_id"] is None
    logs = data(client.get(ADMIN + "/logs", headers=admin))["items"]
    assert logs[0]["estimated_cost_minor"] == 2 and logs[0]["cost_minor"] == 14
    assert logs[0]["statement_entry_id"] == matched["id"]
    assert (
        data(client.get(ADMIN + "/overview", headers=admin))["probe_budget"]["statement_exceeded"]
        is True
    )
    assert client.post(probe_route, headers=admin, json={"capability": "text"}).status_code == 429
    page = data(client.get(route, params={"limit": 2}, headers=admin))
    assert page["next_before_id"] and len(page["items"]) == 2
    audit = data(client.get(ADMIN + "/audit", headers=admin))["items"]
    assert (
        sum(
            entry["action"] == "supplier.statement"
            and entry["changes"]["after"] == "amount_difference"
            for entry in audit
        )
        == 1
    )


@pytest.mark.parametrize("entered_early", [False, True])
def test_supplier_statement_pause_uses_first_match_utc_day(platform, upstream, entered_early):
    client, admin, _, _ = platform
    cfg = connection(client, admin)
    model = data(
        client.post(
            ADMIN + "/models",
            headers=admin,
            json={
                "name": "UTC boundary fixture",
                "connection_id": cfg["id"],
                "provider_model_id": "utc-boundary",
            },
        )
    )
    probe_route = f"{ADMIN}/models/{model['id']}/probe"
    statement_route = f"{ADMIN}/connections/{cfg['id']}/statement-entries"
    payload = {
        "statement_ref": "day-boundary",
        "line_ref": "1",
        "provider_request_id": "vendor-test-1",
        "currency": "USD",
        "amount_minor": 11,
    }
    yesterday = utcnow().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(minutes=1)

    if entered_early:
        pending = data(client.post(statement_route, headers=admin, json=payload))
        assert pending["status"] == "unmatched"
        with client.app.state.session_factory.begin() as db:
            db.get(AIPlatformStatementEntry, pending["id"]).created_at = yesterday
            db.execute(
                update(AIPlatformAudit)
                .where(AIPlatformAudit.action == "supplier.statement")
                .values(created_at=yesterday)
            )

    enable_probes(client, admin, model["id"], ["text"])
    observed = data(client.post(probe_route, headers=admin, json={"capability": "text"}))
    with client.app.state.session_factory.begin() as db:
        db.get(AIPlatformAttempt, observed["id"]).created_at = yesterday

    matched = data(client.post(statement_route, headers=admin, json=payload))
    assert matched["status"] == "amount_difference" and matched["attempt_id"] == observed["id"]
    if entered_early:
        assert matched["id"] == pending["id"]
    budget = data(client.get(ADMIN + "/overview", headers=admin))["probe_budget"]
    assert budget["attempts"] == 0 and budget["statement_exceeded"] is True
    assert client.post(probe_route, headers=admin, json={"capability": "text"}).status_code == 429
    assert len(upstream[0]) == 1

    with client.app.state.session_factory.begin() as db:
        db.execute(
            update(AIPlatformAudit)
            .where(AIPlatformAudit.action == "supplier.statement")
            .values(created_at=yesterday)
        )
    assert data(client.post(statement_route, headers=admin, json=payload)) == matched
    budget = data(client.get(ADMIN + "/overview", headers=admin))["probe_budget"]
    assert budget["statement_exceeded"] is False
    assert client.post(probe_route, headers=admin, json={"capability": "text"}).status_code == 200
    assert len(upstream[0]) == 2


@pytest.mark.parametrize(
    ("protocol", "named"),
    [
        ("openai_compatible", "public-alpha-20250101"),
        ("anthropic", "claude-fixture-1-20250101"),
        ("openai_compatible", "public-alpha-flash"),
        ("openai_compatible", "another-vendor-model"),
    ],
)
def test_probe_records_the_model_the_reply_names_without_refusing(
    platform, upstream, protocol, named
):
    client, admin, _, _ = platform
    cfg = connection(client, admin, protocol, "/anthropic" if protocol == "anthropic" else "/v1")
    provider_model_id = "claude-fixture-1" if protocol == "anthropic" else "public-alpha"
    model = data(
        client.post(
            ADMIN + "/models",
            headers=admin,
            json={
                "name": "Identity fixture",
                "connection_id": cfg["id"],
                "provider_model_id": provider_model_id,
            },
        )
    )
    enable_probes(client, admin, model["id"], ["text"])
    upstream[2]["reply_model"] = named
    attempt = data(
        client.post(
            f"{ADMIN}/models/{model['id']}/probe", headers=admin, json={"capability": "text"}
        )
    )
    # The name in the reply is recorded; it does not decide whether the model may be used.
    assert attempt["status"] == "succeeded" and attempt["error"] is None
    assert attempt["served_model"] == named
    assert attempt["requested_model"] == provider_model_id
    assert attempt["model_matches"] is named.endswith("-20250101")
    logged = data(client.get(ADMIN + "/logs", headers=admin))["items"][0]
    assert logged == attempt
    assert attempt["provider_request_id"] == "vendor-test-1" and attempt["usage_quality"] == "exact"
    assert (
        client.patch(
            f"{ADMIN}/models/{model['id']}", headers=admin, json={"status": "published"}
        ).status_code
        == 200
    )


def test_supplier_statement_unknown_usage_zero_cost_and_ambiguous_request(platform, upstream):
    client, admin, _, _ = platform
    cfg = connection(client, admin)
    model = data(
        client.post(
            ADMIN + "/models",
            headers=admin,
            json={
                "name": "Unknown fixture",
                "connection_id": cfg["id"],
                "provider_model_id": "unknown-fixture",
            },
        )
    )
    model_id = model["id"]
    enable_probes(client, admin, model_id, ["text"])
    upstream[2]["unknown_usage"] = True
    probe_route = f"{ADMIN}/models/{model_id}/probe"
    attempt = data(client.post(probe_route, headers=admin, json={"capability": "text"}))
    assert attempt["usage_quality"] == "unknown" and attempt["cost_minor"] is None
    route = f"{ADMIN}/connections/{cfg['id']}/statement-entries"
    payload = {
        "statement_ref": "fixture-doc",
        "line_ref": "free",
        "provider_request_id": "vendor-test-1",
        "currency": "USD",
        "amount_minor": 0,
    }
    result = data(client.post(route, headers=admin, json=payload))
    assert result["status"] == "matched_no_estimate"
    logs = data(client.get(ADMIN + "/usage", headers=admin))["items"]
    assert logs[0]["usage_quality"] == "unknown" and logs[0]["cost_minor"] == 0
    for _ in range(2):
        entry = data(client.post(probe_route, headers=admin, json={"capability": "text"}))
        with client.app.state.session_factory.begin() as db:
            db.get(AIPlatformAttempt, entry["id"]).provider_request_id = "repeated-id"
    ambiguous = data(
        client.post(
            route,
            headers=admin,
            json={**payload, "line_ref": "ambiguous", "provider_request_id": "repeated-id"},
        )
    )
    assert ambiguous["status"] == "ambiguous" and ambiguous["attempt_id"] is None


def test_admin_supplier_pricing_draft_is_editable_and_separate_from_probe_rates(platform, upstream):
    client, admin, member, _ = platform
    cfg = connection(client, admin)
    model = data(
        client.post(
            ADMIN + "/models",
            headers=admin,
            json={
                "name": "Price fixture",
                "connection_id": cfg["id"],
                "provider_model_id": "price-fixture",
            },
        )
    )
    assert model["supplier_pricing_draft"] is None
    model_id = model["id"]
    route = f"{ADMIN}/models/{model_id}"
    active = enable_probes(client, admin, model_id, ["text"])["supplier_rates"]
    draft = {
        "basis": "per_million_tokens",
        "unit": "platform_credit",
        "group": "fixture-group",
        "credit_conversion": {"currency": "CNY", "currency_per_credit": "0.99991234"},
        "group_multiplier": "0.6",
        "source": "synthetic price evidence",
        "tiers": [
            {"condition": "short input", "input": "0.5000", "output": "4", "cache_read": "0.0250"},
            {
                "condition": "long input",
                "input": "1.2500",
                "output": "8",
                "cache_write_1h": "0.12500001",
            },
        ],
    }
    assert (
        client.patch(route, headers=member, json={"supplier_pricing_draft": draft}).status_code
        == 403
    )
    saved = data(client.patch(route, headers=admin, json={"supplier_pricing_draft": draft}))
    assert saved["supplier_pricing_draft"]["tiers"][1]["cache_write_1h"] == "0.12500001"
    assert saved["supplier_pricing_draft"]["credit_conversion"] == draft["credit_conversion"]
    assert saved["supplier_rates"] == active
    assert (
        data(client.patch(route, headers=admin, json={"name": "Renamed"}))["supplier_pricing_draft"]
        == saved["supplier_pricing_draft"]
    )
    attempt = data(client.post(route + "/probe", headers=admin, json={"capability": "text"}))
    assert attempt["estimated_cost_minor"] == 2 and attempt["cost_minor"] is None
    per_request = {"basis": "per_request", "unit": "CNY", "tiers": [{"per_request": "0.1250"}]}
    invalid = {**per_request, "tiers": [{"per_request": "0.1250", "input": "2"}]}
    assert (
        client.patch(route, headers=admin, json={"supplier_pricing_draft": invalid}).status_code
        == 400
    )
    assert (
        data(
            client.patch(
                route,
                headers=admin,
                json={
                    "supplier_pricing_draft": per_request,
                },
            )
        )["supplier_pricing_draft"]["tiers"][0]["per_request"]
        == "0.1250"
    )
    audit = data(client.get(ADMIN + "/audit", headers=admin))["items"][0]
    assert audit["changes"]["before"]["supplier_pricing_draft"] == saved["supplier_pricing_draft"]
    assert audit["changes"]["after"]["supplier_pricing_draft"]["basis"] == "per_request"
    assert (
        data(client.patch(route, headers=admin, json={"supplier_pricing_draft": None}))[
            "supplier_pricing_draft"
        ]
        is None
    )


def test_access_lifecycle_discovery_rotation_and_audit(platform, upstream):
    client, admin, member, uid = platform
    seen, sni, _, _, _ = upstream
    assert client.get(ADMIN + "/connections").status_code == 401
    assert client.get(AI + "/catalog").status_code == 401
    for method, path in [
        ("get", "/overview"),
        ("get", "/connections"),
        ("post", "/connections"),
        ("get", "/usage"),
        ("get", "/logs"),
        ("get", "/audit"),
    ]:
        assert client.request(method, ADMIN + path, headers=member, json={}).status_code == 403
    cfg = connection(client, admin)
    cfg_id = cfg["id"]
    cfg_path = f"{ADMIN}/connections/{cfg_id}"
    assert KEY not in json.dumps(cfg)
    with client.app.state.session_factory() as db:
        assert KEY not in db.get(AIPlatformConnection, cfg_id).key_cipher
    assert (
        client.patch(
            cfg_path, headers=admin, json={"base_url": "https://different.example.com/v1"}
        ).status_code
        == 400
    )
    discovered = data(client.post(cfg_path + "/discover", headers=admin))["items"]
    assert [item["provider_model_id"] for item in discovered] == ["public-alpha", "public-beta"]
    assert data(client.post(cfg_path + "/discover", headers=admin))["items"] == discovered
    a, b = [item["id"] for item in discovered]
    assert a != "public-alpha"
    manual = {"name": "External manual", "connection_id": cfg_id, "provider_model_id": "manual-v2"}
    assert data(client.post(ADMIN + "/models", headers=admin, json=manual))["status"] == "draft"
    assert client.post(ADMIN + "/models", headers=admin, json=manual).status_code == 409
    assert (
        client.patch(f"{ADMIN}/models/{a}", headers=admin, json={"status": "published"}).status_code
        == 409
    )
    enable_probes(client, admin, a, ["text", "vision", "tools", "reasoning"])
    enable_probes(client, admin, b, ["text"])
    for model_id, caps in [(a, ["text", "vision", "tools", "reasoning"]), (b, ["text"])]:
        for capability in caps:
            result = data(
                client.post(
                    f"{ADMIN}/models/{model_id}/probe",
                    headers=admin,
                    json={"capability": capability},
                )
            )
            assert result["status"] == "succeeded"
            assert result["usage_quality"] == "exact"
            assert result["input_tokens"] == 10
            assert result["usage_details"] == {"cached_input_tokens": 2, "reasoning_tokens": 1}
            assert result["estimated_cost_minor"] == 2
            assert result["cost_minor"] is None
        data(
            client.patch(f"{ADMIN}/models/{model_id}", headers=admin, json={"status": "published"})
        )
    data(client.patch(f"{ADMIN}/models/{b}", headers=admin, json={"access": "all"}))
    assert (
        client.put(
            ADMIN + "/routing", headers=admin, json={"default_model_id": a, "fallback_model_id": a}
        ).status_code
        == 400
    )
    data(
        client.put(
            ADMIN + "/routing", headers=admin, json={"default_model_id": a, "fallback_model_id": b}
        )
    )
    catalog = data(client.get(AI + "/catalog", headers=member))
    assert [item["id"] for item in catalog["models"]] == [b]
    assert catalog["default_model_id"] is None and catalog["fallback_model_id"] == b
    assert catalog["chat_available"] is False and catalog["blocked_code"] == 40920
    assert catalog["personal_api_enabled"] is False
    data(client.put(f"{ADMIN}/models/{a}/grants/{uid}", headers=admin, json={"allowed": True}))
    assert data(client.get(AI + "/catalog", headers=member))["default_model_id"] == a
    data(client.put(f"{ADMIN}/models/{a}/grants/{uid}", headers=admin, json={"allowed": False}))
    assert data(client.get(AI + "/catalog", headers=member))["default_model_id"] is None
    data(client.patch(f"{ADMIN}/models/{b}", headers=admin, json={"status": "unlisted"}))
    assert data(client.get(AI + "/catalog", headers=member))["models"] == []
    data(client.patch(f"{ADMIN}/models/{b}", headers=admin, json={"status": "disabled"}))
    assert (
        client.post(
            f"{ADMIN}/models/{b}/probe", headers=admin, json={"capability": "text"}
        ).status_code
        == 409
    )
    assert sni and all(name == HOST for name in sni)
    assert all(event[1]["Host"] == HOST for event in seen)
    data(client.post(cfg_path + "/rotate", headers=admin, json={"api_key": NEXT_KEY}))
    data(client.post(cfg_path + "/discover", headers=admin))
    assert seen[-1][1]["Authorization"] == "Bearer " + NEXT_KEY
    assert all(
        item["status"] != "published"
        for item in data(client.get(ADMIN + "/models", headers=admin))["items"]
    )
    data(client.patch(cfg_path, headers=admin, json={"enabled": False}))
    assert client.post(cfg_path + "/discover", headers=admin).status_code == 409
    overview = data(client.get(ADMIN + "/overview", headers=admin))
    assert overview.pop("wallet_configuration") == {
        "wallet_enabled": False,
        "billing_mode": "credits",
        "supplier_limits_configured": False,
        "published_text_models": 0,
        "models_with_gaps": [],
    }
    budget = overview.pop("probe_budget")
    metrics = overview.pop("probe_metrics")
    assert budget["attempts"] == 5 and budget["reserved_minor"] == 50
    assert metrics["requests"] == 5 and metrics["by_status"] == {"succeeded": 5}
    assert overview == {
        "connections": 1,
        "models": 3,
        "routing": {"default_model_id": None, "fallback_model_id": None},
        "billing_ready": False,
    }
    page = data(client.get(ADMIN + "/usage", headers=admin, params={"limit": 2, "model_id": a}))
    assert len(page["items"]) == 2 and page["next_before_id"]
    older = data(
        client.get(
            ADMIN + "/logs",
            headers=admin,
            params={"before_id": page["next_before_id"], "model_id": a},
        )
    )
    assert len(older["items"]) == 2
    history = json.dumps(data(client.get(ADMIN + "/audit", headers=admin)))
    assert (
        "connection.rotate" in history
        and "model.grant" in history
        and "model.verification" in history
    )
    assert KEY not in history and NEXT_KEY not in history


def test_anthropic_pagination_budget_and_no_user_dispatch(platform, upstream):
    client, admin, member, _ = platform
    seen, _, controls, arrived, resume = upstream
    cfg = connection(client, admin, "anthropic", "/anthropic")
    discovered = data(client.post(f"{ADMIN}/connections/{cfg['id']}/discover", headers=admin))[
        "items"
    ]
    assert [model["provider_model_id"] for model in discovered] == [
        "claude-fixture-1",
        "claude-fixture-2",
    ]
    model_id = discovered[0]["id"]
    enable_probes(client, admin, model_id, ["text"])
    probe_path = f"{ADMIN}/models/{model_id}/probe"
    controls["hold"] = True
    with ThreadPoolExecutor() as pool:
        first = pool.submit(client.post, probe_path, headers=admin, json={"capability": "text"})
        try:
            assert arrived.wait(timeout=5)
            assert (
                client.post(probe_path, headers=admin, json={"capability": "text"}).status_code
                == 429
            )
        finally:
            resume.set()
        observed = data(first.result(timeout=10))
        assert observed["input_tokens"] == 15
        assert observed["usage_details"] == {"cache_read_input_tokens": 5}
    assert seen[-1][1]["x-api-key"] == KEY
    settings = client.app.state.settings
    settings.ai_probe_daily_budget_minor = 10
    assert client.post(probe_path, headers=admin, json={"capability": "text"}).status_code == 429
    settings.ai_probe_daily_budget_minor = 100
    settings.ai_probe_daily_limit = 1
    assert client.post(probe_path, headers=admin, json={"capability": "text"}).status_code == 429
    count = len(seen)
    assert (
        client.put(
            AI + "/key", headers=member, json={"api_key": KEY, "provider": "openai"}
        ).status_code
        == 403
    )
    conversation = data(
        client.post(
            AI + "/conversations",
            headers=member,
            json={"title": "Existing history", "scene": "general"},
        )
    )
    assert data(client.get(f"{AI}/conversations/{conversation['id']}", headers=member))
    for headers in (member, admin):
        for route in ("/runs", "/chat", "/chat/stream", "/mistake-extract", "/models"):
            payload = {"model_id": model_id}
            if route == "/runs":
                payload.update(
                    scene="general",
                    content="Synthetic prompt",
                    use_learning_records=False,
                    image_keys=[],
                )
            response = client.post(AI + route, headers=headers, json=payload)
            assert response.status_code == 409, response.text
            assert response.json()["code"] == 40920
    assert len(seen) == count


def test_invalid_dns_redirect_and_unknown_usage(platform, upstream):
    client, admin, _, _ = platform
    seen, _, controls, _, _ = upstream
    for url in (
        "http://provider.example.com",
        "https://127.0.0.1/v1",
        "https://test.local/v1",
        f"https://{HOST}@other.example.com/v1",
        f"https://{HOST}:8443/v1",
        f"https://{HOST}/../v1",
        f"https://{HOST}/v1?secret=value",
    ):
        result = client.post(
            ADMIN + "/connections",
            headers=admin,
            json={
                "name": "Unsafe",
                "protocol": "openai_compatible",
                "base_url": url,
                "api_key": KEY,
            },
        )
        assert result.status_code == 400
        assert KEY not in result.text
    cfg = connection(client, admin)
    path = f"{ADMIN}/connections/{cfg['id']}/discover"
    controls["redirect"] = True
    assert client.post(path, headers=admin).status_code == 502
    assert [event[0] for event in seen] == ["/v1/models"]
    controls["redirect"] = False
    row = data(client.post(path, headers=admin))["items"][0]
    enable_probes(client, admin, row["id"], ["text"])
    path = f"{ADMIN}/models/{row['id']}/probe"
    controls["unknown_usage"] = True
    result = data(client.post(path, headers=admin, json={"capability": "text"}))
    assert result["status"] == "succeeded" and result["usage_quality"] == "unknown"
    assert result["estimated_cost_minor"] is None
    for finish_reason, status in [("length", "truncated"), ("cancelled", "canceled")]:
        controls["finish_reason"] = finish_reason
        result = data(client.post(path, headers=admin, json={"capability": "text"}))
        assert result["status"] == status
    controls["reject"] = True
    result = data(client.post(path, headers=admin, json={"capability": "text"}))
    assert result["status"] == "failed"
    assert result["provider_request_id"] is None
    assert KEY not in json.dumps(result)
    controls["http_failure"] = (429, "rate_limit")
    limited = data(client.post(path, headers=admin, json={"capability": "text"}))
    assert limited["status"] == "unknown" and limited["error"] == "upstream_rate_limited"


@pytest.mark.parametrize(
    "address",
    ["127.0.0.1", "10.0.0.3", "169.254.0.1", "224.0.0.1", "::1", "fec0::1", "::ffff:8.8.8.8"],
)
def test_reject_private_or_special_dns_answers(monkeypatch, address):
    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    sockaddr = (address, 443, 0, 0) if family == socket.AF_INET6 else (address, 443)
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *_args, **_kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("8.8.8.8", 443)),
            (family, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", sockaddr),
        ],
    )
    with pytest.raises(ai_providers.ProviderError, match="blocked_address"):
        ai_providers.public_addresses(HOST)


@pytest.mark.parametrize("secret", ["", "short", "shared-jwt-secret-value-long-enough"])
def test_production_requires_independent_key(secret):
    with pytest.raises(RuntimeError, match="AI_KEY_ENC_SECRET"):
        create_app(
            Settings(
                environment="production",
                jwt_secret="shared-jwt-secret-value-long-enough",
                ai_key_enc_secret=secret,
            )
        )


def test_migration_keeps_existing_conversations_and_encrypted_keys(tmp_path, monkeypatch):
    from pathlib import Path

    from alembic.config import Config
    from sqlalchemy import create_engine, inspect, text
    from sqlalchemy.orm import Session

    from alembic import command

    root = Path(__file__).resolve().parents[2]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    url = f"sqlite:///{tmp_path / 'upgrade.sqlite'}"
    monkeypatch.setenv("DATABASE_URL", url)
    previous = "68fa3d9f4664"
    command.upgrade(config, previous)
    engine = create_engine(url)
    with Session(engine) as db:
        # Seed the schema at 68fa3d9f4664 without later User columns.
        db.execute(
            text("""INSERT INTO users (id, email, nickname, password_hash, role, status, created_at)
                    VALUES (1, 'legacy@example.com', 'Legacy', 'fixture', 'member', 'active', CURRENT_TIMESTAMP)""")
        )
        db.add_all(
            [
                AIConversation(id=1, user_id=1, title="Existing history"),
                UserAIKey(user_id=1, base_url="", key_cipher="fixture-ciphertext"),
            ]
        )
        db.commit()
    command.upgrade(config, "79bd2bf9eaca")
    with engine.begin() as db:
        db.execute(
            text("""INSERT INTO ai_platform_connections (id, name, protocol, base_url, key_cipher, enabled, revision)
                       VALUES ('fixture', 'fixture', 'openai_compatible', 'https://provider.example.com/v1', 'fixture', 1, 1)""")
        )
        db.execute(
            text("""INSERT INTO ai_platform_attempts (id, connection_id, actor_id, capability, status, usage_quality,
                       reserved_cost_minor, reserved_currency, created_at)
                       VALUES (1, 'fixture', 1, 'text', 'succeeded', 'unknown', 1, 'USD', CURRENT_TIMESTAMP)""")
        )
        db.execute(
            text("""INSERT INTO ai_platform_models (id, connection_id, provider_model_id, name, capabilities,
                       verified_capabilities, status, access, supplier_rates, revision)
                       VALUES ('prior-model', 'fixture', 'prior-provider-model', 'Prior model', '[]', '[]',
                       'draft', 'restricted', :rates, 1)"""),
            {
                "rates": json.dumps(
                    {
                        "currency": "CNY",
                        "input_minor_per_million": 50,
                        "output_minor_per_million": 100,
                    }
                )
            },
        )
    command.upgrade(config, "d32f84a741e6")
    with engine.begin() as db:
        db.execute(
            text("""INSERT INTO ai_wallet_buckets (id, user_id, grant_key, available, reserved, expires_at)
                       VALUES (1, 1, 'prior-test-grant', 17, 0, CURRENT_TIMESTAMP)""")
        )
        db.execute(
            text("""INSERT INTO ai_wallet_events (bucket_id, actor_id, kind, available_delta, reserved_delta, created_at)
                       VALUES (1, 1, 'grant', 17, 0, CURRENT_TIMESTAMP)""")
        )
    command.upgrade(config, "head")
    assert "ai_platform_models" in inspect(engine).get_table_names()
    with engine.connect() as db:
        assert (
            json.loads(
                db.scalar(text("SELECT usage_details FROM ai_platform_attempts WHERE id = 1"))
            )
            == {}
        )
        assert db.scalar(text("SELECT count(*) FROM ai_platform_statement_entries")) == 0
        assert db.execute(
            text("SELECT scope, available FROM ai_wallet_buckets WHERE id = 1")
        ).one() == ("general", 17)
        assert (
            db.scalar(text("SELECT available_delta FROM ai_wallet_events WHERE bucket_id = 1"))
            == 17
        )
        rates, draft = db.execute(
            text("SELECT supplier_rates, supplier_pricing_draft FROM ai_platform_models")
        ).one()
        assert json.loads(rates)["input_minor_per_million"] == 50 and draft is None
    command.downgrade(config, previous)
    assert "ai_platform_models" not in inspect(engine).get_table_names()
    command.upgrade(config, "head")
    with engine.connect() as db:
        assert (
            db.scalar(text("SELECT title FROM ai_conversations WHERE id = 1")) == "Existing history"
        )
        assert (
            db.scalar(text("SELECT key_cipher FROM user_ai_keys WHERE user_id = 1"))
            == "fixture-ciphertext"
        )
    engine.dispose()


def test_connect_proxy_uses_numeric_authority_and_preserves_tls(platform, upstream):
    client, admin, _, _ = platform
    seen, sni, _, _, _ = upstream
    _, destination = ai_providers.public_addresses(HOST)[0]
    requests = []

    class ConnectRelay(StreamRequestHandler):
        rbufsize = 0

        def handle(self):
            line = self.rfile.readline().decode("ascii").strip()
            headers = []
            while header := self.rfile.readline().strip():
                headers.append(header)
            requests.append((line, headers))
            if line.split()[:2] != ["CONNECT", f"{destination[0]}:443"]:
                self.wfile.write(b"HTTP/1.1 403 Forbidden\r\n\r\n")
                return
            with socket.create_connection(destination, timeout=5) as provider_socket:
                self.wfile.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                routes = {self.connection: provider_socket, provider_socket: self.connection}
                while ready := select.select(list(routes), [], [], 5)[0]:
                    for source in ready:
                        chunk = source.recv(65536)
                        if not chunk:
                            return
                        routes[source].sendall(chunk)

    with ThreadingTCPServer(("127.0.0.1", 0), ConnectRelay) as proxy:
        client.app.state.settings.ai_egress_proxy_url = (
            f"http://127.0.0.1:{proxy.server_address[1]}"
        )
        worker = threading.Thread(target=proxy.serve_forever, daemon=True)
        worker.start()
        try:
            cfg = connection(client, admin)
            items = data(client.post(f"{ADMIN}/connections/{cfg['id']}/discover", headers=admin))[
                "items"
            ]
            assert len(items) == 2
        finally:
            proxy.shutdown()
            worker.join()
    assert requests[0][0].split()[:2] == ["CONNECT", f"{destination[0]}:443"]
    assert all(b"Authorization" not in header for header in requests[0][1])
    assert sni == [HOST]
    assert seen[0][1]["Authorization"] == "Bearer " + KEY


def test_overview_aggregates_utc_probe_metrics_and_verified_costs(platform, monkeypatch):
    client, admin, member, _ = platform
    now = dt.datetime(2026, 5, 19, 12)
    start = now.replace(hour=0)
    monkeypatch.setattr("app.routers.ai_admin.utcnow", lambda: now)
    overview = ADMIN + "/overview"
    assert client.get(overview, headers=member).status_code == 403
    empty = data(client.get(overview, headers=admin))["probe_metrics"]
    assert empty == {
        "source": "admin_probes",
        "period_start": "2026-05-19T00:00:00Z",
        "period_end": "2026-05-20T00:00:00Z",
        "requests": 0,
        "terminal_requests": 0,
        "by_status": {},
        "success_rate": None,
        "average_latency_ms": None,
        "latency_samples": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "usage_pending": 0,
        "cost_pending": 0,
        "actual_costs": [],
    }

    cfg = connection(client, admin)
    fields = dict(
        actor_id=1,
        connection_id=cfg["id"],
        capability="text",
        reserved_currency="USD",
        reserved_cost_minor=10,
        created_at=now - dt.timedelta(minutes=5),
    )
    rows = [
        dict(
            status="succeeded",
            latency_ms=100,
            input_tokens=10,
            output_tokens=3,
            usage_quality="exact",
            currency="USD",
            estimated_cost_minor=2,
            provider_request_id="probe-zero",
            created_at=start,
        ),
        dict(status="failed", latency_ms=300, currency="USD", estimated_cost_minor=4),
        dict(
            status="truncated",
            latency_ms=200,
            input_tokens=4,
            output_tokens=1,
            usage_quality="exact",
            reserved_currency="EUR",
            currency="EUR",
            cost_minor=7,
        ),
        dict(status="superseded", input_tokens=2),
        dict(status="canceled"),
        dict(status="dispatching", created_at=now - dt.timedelta(minutes=2)),
        dict(status="dispatching", created_at=now - dt.timedelta(seconds=30)),
        dict(
            status="succeeded",
            cost_minor=80,
            currency="USD",
            created_at=start - dt.timedelta(seconds=1),
        ),
        dict(
            status="succeeded",
            cost_minor=90,
            currency="USD",
            created_at=start + dt.timedelta(days=1),
        ),
    ]
    with client.app.state.session_factory.begin() as db:
        db.add_all(AIPlatformAttempt(**(fields | row)) for row in rows)

    statement = data(
        client.post(
            f"{ADMIN}/connections/{cfg['id']}/statement-entries",
            headers=admin,
            json={
                "statement_ref": "overview-fixture",
                "line_ref": "1",
                "provider_request_id": "probe-zero",
                "currency": "USD",
                "amount_minor": 0,
            },
        )
    )
    assert statement["status"] == "amount_difference"
    metrics = data(client.get(overview, headers=admin))["probe_metrics"]
    assert metrics == {
        **empty,
        "requests": 7,
        "terminal_requests": 6,
        "by_status": {
            "succeeded": 1,
            "failed": 1,
            "truncated": 1,
            "superseded": 1,
            "canceled": 1,
            "unknown": 1,
            "dispatching": 1,
        },
        "success_rate": pytest.approx(1 / 6),
        "average_latency_ms": 200,
        "latency_samples": 3,
        "input_tokens": 16,
        "output_tokens": 4,
        "usage_pending": 4,
        "cost_pending": 4,
        "actual_costs": [
            {"currency": "EUR", "amount_minor": 7},
            {"currency": "USD", "amount_minor": 0},
        ],
    }


@pytest.mark.parametrize(
    ("protocol", "suffix", "input_tokens"),
    [
        ("openai_compatible", "/v1", 10),
        ("anthropic", "/anthropic", 15),
    ],
)
def test_native_text_probe_requires_real_stream_and_usage(
    platform, upstream, protocol, suffix, input_tokens
):
    client, admin, member, _ = platform
    cfg = connection(client, admin, protocol, suffix)
    model = data(
        client.post(
            ADMIN + "/models",
            headers=admin,
            json={
                "connection_id": cfg["id"],
                "provider_model_id": "fixture-chat",
                "name": "Native fixture",
            },
        )
    )
    route = f"{ADMIN}/models/{model['id']}/probe"
    enable_probes(client, admin, model["id"], ["text", "stream_text"])
    assert client.post(route, headers=member, json={"capability": "stream_text"}).status_code == 403
    assert not upstream[0]
    attempt = data(client.post(route, headers=admin, json={"capability": "stream_text"}))
    assert attempt["status"] == "succeeded"
    assert attempt["input_tokens"] == input_tokens and attempt["output_tokens"] == 3
    assert attempt["provider_request_id"] == "native-test-1"
    assert upstream[0][-1][2]["stream"] is True
    if protocol == "openai_compatible":
        assert upstream[0][-1][2]["stream_options"] == {"include_usage": True}
    models = data(client.get(ADMIN + "/models", headers=admin))["items"]
    assert models[0]["verified_capabilities"] == ["stream_text"]
    upstream[2]["unknown_usage"] = True
    second = data(client.post(route, headers=admin, json={"capability": "stream_text"}))
    assert second["status"] == "failed" and second["usage_quality"] == "unknown"
    assert (
        data(client.get(ADMIN + "/models", headers=admin))["items"][0]["verified_capabilities"]
        == []
    )


@pytest.mark.parametrize(
    ("protocol", "suffix"),
    [
        ("openai_compatible", "/v1"),
        ("anthropic", "/anthropic"),
    ],
)
def test_provider_native_stream_reassembles_split_utf8_and_omits_hidden_reasoning(
    upstream, protocol, suffix
):
    upstream[2].update(
        stream_parts=["你好", "😀", "世界"], stream_split_bytes=True, stream_reasoning=True
    )
    provider = ai_providers.Provider(protocol, f"https://{HOST}{suffix}", KEY)
    chunks, refs = [], []
    result = provider.stream_text(
        "fixture-chat",
        [{"role": "user", "content": "问"}],
        32,
        on_delta=chunks.append,
        on_request_id=refs.append,
    )
    assert "".join(chunks) == result[0] == "你好😀世界"
    assert refs == ["native-test-1"]
    assert result[1] == (15 if protocol == "anthropic" else 10)
    assert result[2:5] == (3, False, "fixture-chat")
    assert upstream[1] == [HOST]


@pytest.mark.parametrize("control", ["stream_incomplete", "stream_json", "secret"])
def test_provider_native_fails_closed_on_incomplete_protocol_or_split_secret(upstream, control):
    if control == "secret":
        upstream[2]["stream_parts"] = ["safe " + KEY[:11], KEY[11:]]
    else:
        upstream[2][control] = True
    provider = ai_providers.Provider("openai_compatible", f"https://{HOST}/v1", KEY)
    chunks = []
    with pytest.raises(ai_providers.ProviderError):
        provider.stream_text(
            "fixture-chat", [{"role": "user", "content": "test"}], 32, on_delta=chunks.append
        )
    assert KEY not in "".join(chunks)
    if control == "secret":
        assert chunks == ["safe "]
    assert len(upstream[0]) == 1


def test_connection_request_profile_is_configurable_and_revokes_old_model_verification(
    platform, upstream
):
    client, admin, member, _ = platform
    cfg = connection(client, admin)
    assert cfg["request_profile"] == "standard"
    model = data(
        client.post(
            ADMIN + "/models",
            headers=admin,
            json={
                "name": "Profile fixture",
                "connection_id": cfg["id"],
                "provider_model_id": "any-model",
            },
        )
    )
    enable_probes(client, admin, model["id"], ["text"])
    data(
        client.post(
            f"{ADMIN}/models/{model['id']}/probe", headers=admin, json={"capability": "text"}
        )
    )
    data(
        client.patch(
            f"{ADMIN}/models/{model['id']}",
            headers=admin,
            json={"status": "published", "access": "all"},
        )
    )
    path = f"{ADMIN}/connections/{cfg['id']}"
    assert (
        client.patch(
            path, headers=member, json={"request_profile": "completion_tokens"}
        ).status_code
        == 403
    )
    updated = data(
        client.patch(path, headers=admin, json={"request_profile": "completion_tokens_no_thinking"})
    )
    assert updated["request_profile"] == "completion_tokens_no_thinking"
    assert KEY not in json.dumps(updated)
    models = data(client.get(ADMIN + "/models", headers=admin))["items"]
    assert models[0]["verified_capabilities"] == [] and models[0]["status"] == "draft"
    with client.app.state.session_factory() as db:
        connection_row = db.get(AIPlatformConnection, cfg["id"])
        from app.services.ai_platform_connections import open_provider

        adapter = open_provider(connection_row, client.app.state.settings)
        payload = adapter._completion_payload(
            "arbitrary-model", [{"role": "user", "content": "OK"}], 32, stream=True
        )
        assert payload["max_completion_tokens"] == 32
        assert payload["chat_template_kwargs"] == {"enable_thinking": False}
        assert "max_tokens" not in payload
        assert adapter._probe_payload("arbitrary-model", "reasoning")["chat_template_kwargs"] == {
            "enable_thinking": True
        }
    assert (
        client.patch(path, headers=admin, json={"request_profile": "invented"}).status_code == 400
    )
    anthropic = connection(client, admin, "anthropic", "/anthropic")
    assert (
        client.patch(
            f"{ADMIN}/connections/{anthropic['id']}",
            headers=admin,
            json={"request_profile": "completion_tokens"},
        ).status_code
        == 400
    )


@pytest.mark.parametrize(
    "profile", ["standard", "completion_tokens", "completion_tokens_no_thinking"]
)
def test_request_profile_applies_without_provider_hostname_or_model_name(profile):
    p = ai_providers.Provider(
        "openai_compatible", "https://any.example.com/v1", KEY, request_profile=profile
    )
    payload = p._completion_payload(
        "arbitrary-model", [{"role": "user", "content": "test"}], 55, stream=True
    )
    cap_name = "max_tokens" if profile == "standard" else "max_completion_tokens"
    assert payload[cap_name] == 55
    assert ("chat_template_kwargs" in payload) == (profile == "completion_tokens_no_thinking")
    assert payload["stream_options"] == {"include_usage": True}
    for capability in ["text", "vision", "tools", "reasoning"]:
        probe = p._probe_payload("other-model", capability)
        if profile == "completion_tokens_no_thinking":
            assert probe["chat_template_kwargs"]["enable_thinking"] == (capability == "reasoning")


@pytest.mark.parametrize(
    "shape", ["final_choice", "empty_choice", "early_usage", "duplicate_usage"]
)
def test_openai_sse_usage_in_terminal_choice_or_separate_frame(shape):
    from app.services.ai_provider_sse import openai_text

    p = ai_providers.Provider("openai_compatible", "https://provider.example.com/v1", KEY)
    usage = {"prompt_tokens": 161, "completion_tokens": 5, "total_tokens": 166}
    first = {
        "model": "test-model",
        "choices": [
            {"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}
        ],
    }
    text = {"choices": [{"index": 0, "delta": {"content": "OK"}, "finish_reason": None}]}
    last = {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}
    trailer = {"choices": [], "usage": usage}
    rows = [first, text, last, trailer]
    if shape == "final_choice":
        last["usage"] = usage
        rows.pop()
    if shape == "early_usage":
        text["usage"] = usage
    if shape == "duplicate_usage":
        last["usage"] = usage
    rows = [json.dumps(r) for r in rows] + ["[DONE]"]
    if shape in {"early_usage", "duplicate_usage"}:
        with pytest.raises(ai_providers.ProviderError, match="upstream_protocol_error"):
            openai_text(iter(rows), p, "test-model", None)
    else:
        assert openai_text(iter(rows), p, "test-model", None)[:4] == ("OK", 161, 5, False)
