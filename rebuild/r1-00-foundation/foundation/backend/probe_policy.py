"""Non-business test policy; no integration adapters and no production mode."""
import json
import re
import sys
from typing import Literal

EVENTS = frozenset({'probe_started', 'probe_completed', 'probe_rejected'})
CODES = frozenset({'OK', 'INVALID_SCOPE', 'GATE_CLOSED', 'NETWORK_DENIED'})


def require_synthetic(mode: str, external: bool = False) -> None:
    if mode != 'synthetic' or external is not False:
        raise ValueError('INVALID_SCOPE')


def audit_line(event: str, trace_id: str, code: str) -> str:
    if event not in EVENTS or code not in CODES or not re.fullmatch(r'[a-f0-9]{32}', trace_id):
        raise ValueError('INVALID_LOG_FIELDS')
    return json.dumps({'event': event, 'trace_id': trace_id, 'code': code, 'environment': 'synthetic'},
                      separators=(',', ':'), sort_keys=True)


def install_socket_guard() -> None:
    """Python audit hook within this test process only, not OS-wide containment."""
    denied = frozenset({'socket.connect', 'socket.getaddrinfo', 'socket.gethostbyname',
                        'socket.gethostbyname_ex', 'socket.gethostbyaddr', 'socket.getnameinfo', 'socket.sendto'})
    def hook(event, _args):
        if event in denied:
            raise PermissionError('NETWORK_DENIED')
    sys.addaudithook(hook)
