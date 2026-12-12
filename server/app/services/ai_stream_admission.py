"""Passive candidate only. No issuer, key loading, storage, route, dispatch or billing.

All arguments are internal: binding is the selected server-side route, trust is
the deployment trust store, active is a fresh revocable approval-store snapshot.
Never use client input as either trust or approval. No caller is wired up.
"""
import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Literal

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


@dataclass(frozen=True)
class Binding:
    connection: str
    connection_revision: int
    model: str
    model_revision: int
    served_model: str
    protocol: str
    usage_source: str
    currency: str


@dataclass(frozen=True)
class Observation:
    binding: Binding
    receipt: str
    incremental: bool
    terminal: bool
    usage_verified: bool
    issued: int
    expires: int


@dataclass(frozen=True)
class Approval:
    binding: Binding
    observation_digest: str
    decision: str
    issued: int
    expires: int


@dataclass(frozen=True)
class Authority:
    public_key: bytes
    scope: Binding
    role: Literal["observe", "approve"]


def _payload(item):
    domain = {Observation: "observed", Approval: "approved"}[type(item)]
    return b"yanshi.stream-admission.v1/" + domain.encode() + b"\x00" + json.dumps(
        asdict(item), sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False
    ).encode("ascii")


def eligible(binding, observation, approval, *, witness=None, approver=None,
             witness_signature=None, approval_signature=None, active=frozenset(), now):
    """True means only eligible for pre-dispatch evaluation; never selects a fallback.

    Revocation uses a positive active set of signed approval digests. A result
    does not attest usage for a particular run or authorize settlement.
    """
    if not (type(binding) is Binding and type(observation) is Observation
            and type(approval) is Approval and type(witness) is Authority
            and type(approver) is Authority and type(now) is int):
        return False
    if not (binding == observation.binding == approval.binding == witness.scope == approver.scope
            and type(binding.model_revision) is int and type(binding.connection_revision) is int
            and min(binding.model_revision, binding.connection_revision) >= 1
            and all(type(s) is str and 0 < len(s) <= 128 for s in
                    (binding.connection, binding.model, binding.served_model, binding.currency,
                     observation.receipt, approval.decision))
            and binding.protocol == "openai_compatible"
            and binding.usage_source == "same_stream_terminal_usage"
            and type(approval.observation_digest) is str and len(approval.observation_digest) == 64
            and observation.incremental is True and observation.terminal is True
            and observation.usage_verified is True
            and all(type(t) is int for t in (observation.issued, observation.expires,
                                             approval.issued, approval.expires))
            and observation.issued <= approval.issued <= now < min(observation.expires, approval.expires)
            and witness.role == "observe" and approver.role == "approve"
            and witness.public_key != approver.public_key and isinstance(active, (set, frozenset))):
        return False
    observed, approved = _payload(observation), _payload(approval)
    if (approval.observation_digest != hashlib.sha256(observed).hexdigest()
            or hashlib.sha256(approved).hexdigest() not in active):
        return False
    try:
        for key, signature, payload in ((witness.public_key, witness_signature, observed),
                                       (approver.public_key, approval_signature, approved)):
            Ed25519PublicKey.from_public_bytes(key).verify(signature, payload)
    except (TypeError, ValueError, InvalidSignature):
        return False
    return True
