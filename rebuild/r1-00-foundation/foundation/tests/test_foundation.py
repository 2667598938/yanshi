import asyncio
import json
import socket
from pathlib import Path

import httpx
import pytest
from foundation.backend.probe_app import create_probe_app
from foundation.backend.probe_policy import require_synthetic, audit_line
from foundation.scripts.codegen_gate import result

ROOT = Path(__file__).resolve().parents[2]


def call(method, path):
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_probe_app()),
                                     base_url='http://test.invalid') as client:
            return await client.request(method, path)
    return asyncio.run(run())


def test_actual_asgi_health():
    r = call('GET', '/__probe__/health')
    assert r.status_code == 200
    assert r.json() == {'environment': 'synthetic', 'process': 'available', 'dependency_readiness': 'not_assessed'}


@pytest.mark.parametrize('path', ['/docs', '/redoc', '/openapi.json', '/api/v1/tasks', '/owner', '/'])
def test_no_business_or_docs_routes(path):
    assert call('GET', path).status_code == 404


def test_no_write_route():
    assert call('POST', '/__probe__/health').status_code == 405


@pytest.mark.parametrize('mode,external', [('production', False), ('development', False), ('synthetic', True), ('', False)])
def test_fail_closed_config(mode, external):
    with pytest.raises(ValueError, match='INVALID_SCOPE'):
        require_synthetic(mode, external)


def test_redacted_log():
    line = audit_line('probe_completed', 'a'*32, 'OK')
    assert set(json.loads(line)) == {'event', 'trace_id', 'code', 'environment'}
    assert json.loads(line)['environment'] == 'synthetic'


@pytest.mark.parametrize('fields', [('other_event', 'a'*32, 'OK'), ('probe_completed', 'user email', 'OK'),
                                    ('probe_completed', 'a'*32, 'SYNTHETIC_SENSITIVE_INPUT')])
def test_log_rejects_unregistered_fields(fields):
    with pytest.raises(ValueError, match='INVALID_LOG_FIELDS'):
        audit_line(*fields)


def test_socket_hook_blocks_connection():
    with socket.socket() as s, pytest.raises(PermissionError, match='NETWORK_DENIED'):
        s.connect(('192.0.2.1', 443))


def test_socket_hook_blocks_dns():
    with pytest.raises(PermissionError, match='NETWORK_DENIED'):
        socket.getaddrinfo('probe.invalid', 443)


def test_socket_hook_blocks_datagram():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s, pytest.raises(PermissionError, match='NETWORK_DENIED'):
        s.sendto(b'probe', ('192.0.2.1', 9))


def test_codegen_denied():
    assert result() == {'allowed': False, 'gate': 'B08', 'reason': 'FORMAL_CONTRACT_NOT_APPROVED',
                        'source_volumes': 7, 'historical_original_pass': 1, 'new_codegen_files': 0}


def test_baseline_scope():
    b = json.loads((ROOT / 'baseline-lock.json').read_text())
    assert b['remote_commit'] == '6bcca995ad06fbd6ce70957b9f18da62e758d63f'
    assert b['local_history'].startswith('standalone')
