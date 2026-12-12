"""Pure synthetic proofs; temporary independent keys, no network/DB or issuer."""
from dataclasses import replace
from hashlib import sha256

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.services import ai_stream_admission as g


@pytest.mark.parametrize("case", ["ok", "revoked", "expired", "future", "connection",
    "model_revision", "connection_revision", "currency", "usage_source", "terminal",
    "incremental", "usage_verified", "changed_approval", "changed_receipt", "same_key",
    "wrong_role", "scope", "bad_signature", "no_authority", "no_approval", "wrong_model"])
def test_passive_decision(case):
    b = g.Binding("fixture-connection", 2, "fixture-model", 3, "served",
                  "openai_compatible", "same_stream_terminal_usage", "TEST")
    o = g.Observation(b, "observed-event", True, True, True, 10, 20)
    if case in ("terminal", "incremental", "usage_verified"):
        o = replace(o, **{case:False})
    d = g.Approval(b, sha256(g._payload(o)).hexdigest(), "decision", 12, 19)
    w = Ed25519PrivateKey.generate()
    a = w if case == "same_key" else Ed25519PrivateKey.generate()
    kw = dict(witness=g.Authority(w.public_key().public_bytes_raw(), b, "observe"),
              approver=g.Authority(a.public_key().public_bytes_raw(), b, "approve"),
              witness_signature=w.sign(g._payload(o)), approval_signature=a.sign(g._payload(d)),
              active={sha256(g._payload(d)).hexdigest()}, now=15)
    if case in ("connection","model_revision","connection_revision","currency","usage_source"):
        val = 4 if case.endswith("revision") else "other"
        b = replace(b, **{case:val})
    if case == "wrong_model": b = replace(b,served_model="other")
    if case == "revoked": kw["active"] = set()
    if case == "expired": kw["now"] = 19
    if case == "future": kw["now"] = 11
    if case == "wrong_role": kw["approver"] = replace(kw["approver"],role="observe")
    if case == "scope": kw["witness"] = replace(kw["witness"],scope=replace(b,model="other"))
    if case == "changed_approval": d = replace(d, decision="different")
    if case == "changed_receipt": o = replace(o, receipt="different")
    if case == "bad_signature": kw["approval_signature"] = kw["witness_signature"]
    if case == "no_authority": kw["witness"] = None
    if case == "no_approval": d = None
    assert g.eligible(b, o, d, **kw) is (case == "ok")
