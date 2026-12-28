"""Explicit, single-attempt live checks with stdin credentials and bounded synthetic input.

Run from a trusted terminal with echo disabled. Never put credentials in a job,
command argument or file. This verifies Provider behavior, not wallet HTTP billing.
"""

import argparse
import hashlib
import json
import logging
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.modules.ai.services.ai_litellm import adapters
from app.modules.ai.services.ai_providers import BeforeSendError, Provider, ProviderError

CAPABILITIES = {"text", "stream_text", "vision", "tools", "reasoning"}


class InvalidProbeLimit(Exception):
    """Raised after SDK conversion and before transport is invoked."""


class VerificationProvider(Provider):
    def __init__(self, *args, output_limit, **kwargs):
        super().__init__(*args, **kwargs)
        self.output_limit = output_limit
        self.rendered_limit = None

    def _render(self, *args, **kwargs):
        payload = super()._render(*args, **kwargs)
        # Inspect the exact body the adapter will send. Some capabilities use
        # fixed budgets that cannot simply be lowered to the caller's limit.
        limits = [payload[k] for k in ("max_tokens", "max_completion_tokens") if k in payload]
        if len(limits) != 1 or type(limits[0]) is not int or limits[0] <= 0:
            raise InvalidProbeLimit
        self.rendered_limit = limits[0]
        if self.rendered_limit > self.output_limit:
            raise InvalidProbeLimit
        return payload


def request_digest(provider, value):
    safe = provider._safe_request_id(value)
    return hashlib.sha256(safe.encode()).hexdigest() if safe else None


def run_job(config, job):
    """No retry, model replacement or transport override is permitted here."""
    kind, model = job.get("kind"), job.get("model")
    if kind not in {"catalog", "probe", "context"}:
        return {"status": "not_run", "error": "invalid_job"}
    allowed_models = config.get("allowed_models")
    if kind != "catalog" and (
        config.get("allow_generation") is not True
        or not isinstance(model, str)
        or not isinstance(allowed_models, list)
        or not all(isinstance(value, str) for value in allowed_models)
        or model not in allowed_models
    ):
        return {"status": "not_run", "error": "generation_not_authorized"}
    limit = job.get("limit", 256)
    if type(limit) is not int or not 32 <= limit <= 256:
        return {"status": "not_run", "error": "invalid_limit"}
    capability = job.get("capability")
    if kind == "probe" and capability not in CAPABILITIES:
        return {"status": "not_run", "error": "invalid_capability"}
    protocol = job.get("protocol", "openai_compatible")
    if protocol not in {"openai_compatible", "anthropic"}:
        return {"status": "not_run", "error": "invalid_protocol"}
    provider = VerificationProvider(
        protocol,
        config["base_url"],
        config["key"],
        output_limit=limit,
        generation_timeout=60,
        proxy_url=config.get(
            "proxy_url", os.environ.get("HTTPS_PROXY", os.environ.get("https_proxy", ""))
        ),
        request_profile=job.get("profile", config.get("profile", "standard")),
    )
    provider.require_model_match = True
    row = {"kind": kind, "model": model, "protocol": protocol, "capability": capability}
    references = []
    started = time.monotonic()
    try:
        if kind == "catalog":
            row.update(
                status="passed",
                count=len(provider.discover()),
                generation_entitlement_verified=False,
            )
        elif kind == "probe":
            status, usage, reference, served = provider.probe(
                model, capability, max_output_tokens=limit
            )
            bound = provider.rendered_limit
            confirmed = (
                bound is not None
                and type(usage[0]) is int
                and usage[0] > 0
                and type(usage[1]) is int
                and 0 < usage[1] <= bound
            )
            row.update(
                status="passed" if status == "succeeded" and confirmed else "failed",
                provider_outcome=status,
                input_tokens=usage[0],
                output_tokens=usage[1],
                usage_details=usage[2],
                usage_confirmed=confirmed,
                effective_output_limit=bound,
                served_model=served,
                request_id_sha256=request_digest(provider, reference),
            )
        else:
            marker = "YANSHI_DIAGNOSTIC_28"
            rows = [
                f"Entry {i:04d}: synthetic study context with value {i:04d}." for i in range(480)
            ]
            rows[117] = "The verification marker is " + marker + "."
            messages = [
                {
                    "role": "system",
                    "content": "Follow the final instruction using the previous context.",
                },
                {"role": "user", "content": "\n".join(rows)},
                {"role": "assistant", "content": "Context received."},
                {
                    "role": "user",
                    "content": "Return only the verification marker from the context.",
                },
            ]
            text, inputs, outputs, truncated, served = provider.complete_text(
                model, messages, limit, on_request_id=references.append
            )
            verified = (
                text.strip().strip(".!") == marker
                and not truncated
                and type(inputs) is int
                and inputs > 0
                and type(outputs) is int
                and provider.rendered_limit is not None
                and 0 < outputs <= provider.rendered_limit
            )
            row.update(
                status="passed" if verified else "failed",
                input_tokens=inputs,
                output_tokens=outputs,
                truncated=truncated,
                effective_output_limit=provider.rendered_limit,
                served_model=served,
                request_id_sha256=request_digest(provider, references[0]) if references else None,
            )
    except InvalidProbeLimit:
        row.update(
            status="not_run",
            error="probe_limit_exceeded" if provider.rendered_limit else "invalid_rendered_limit",
            failure_phase="not_sent",
            requested_output_limit=limit,
            rendered_output_limit=provider.rendered_limit,
        )
    except ProviderError as error:
        row.update(
            status="failed",
            error=str(error),
            failure_phase="not_sent" if isinstance(error, BeforeSendError) else "sent_or_unknown",
            http_status=getattr(error, "http_status", None),
            diagnostic_terms=getattr(error, "diagnostic_terms", ()),
            served_model=getattr(error, "served_model", None),
            request_id_sha256=request_digest(
                provider,
                getattr(error, "request_id", None) or (references[0] if references else None),
            ),
        )
        if provider.rendered_limit is not None:
            row["effective_output_limit"] = provider.rendered_limit
        if usage := getattr(error, "reported_usage", None):
            row.update(
                reported_input_tokens=usage[0],
                reported_output_tokens=usage[1],
                reported_usage_details=usage[2],
                usage_confirmed=False,
            )
    row["elapsed_ms"] = round((time.monotonic() - started) * 1000)
    return row


def read_json_line(stream):
    line = stream.readline(65537)
    if len(line) > 65536 or (line and not line.endswith("\n")):
        raise ValueError("invalid_input")
    return json.loads(line) if line else None


def contains_credential(value, secrets):
    """Scan original strings, including dict keys, before JSON can escape them."""
    if isinstance(value, str):
        return any(secret and secret in value for secret in secrets)
    if isinstance(value, dict):
        return any(
            contains_credential(key, secrets) or contains_credential(item, secrets)
            for key, item in value.items()
        )
    if isinstance(value, (tuple, list)):
        return any(contains_credential(item, secrets) for item in value)
    return False


def source_snapshot():
    root = Path(__file__).resolve().parents[2]
    paths = [
        Path(__file__).resolve(),
        root / "server/app/modules/ai/services/ai_providers.py",
        root / "server/app/modules/ai/services/ai_litellm.py",
        root / "server/app/modules/ai/services/ai_provider_sse.py",
    ]
    return {
        "code_revision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True
        ).strip(),
        "source_files_sha256": {
            str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in paths
        },
        "source_worktree_dirty": subprocess.run(
            ["git", "diff", "HEAD", "--quiet", "--", *(str(path) for path in paths)],
            cwd=root,
            check=False,
        ).returncode
        != 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    adapters()
    snapshot = source_snapshot()
    providers = {}
    records = []
    print("READY_FOR_STDIN_CREDENTIALS", flush=True)
    try:
        providers = read_json_line(sys.stdin)
        if not isinstance(providers, dict) or any(
            not isinstance(config, dict)
            or not isinstance(config.get("key"), str)
            or not config["key"]
            for config in providers.values()
        ):
            raise ValueError("invalid_config")
        print("CREDENTIALS_LOADED_IN_MEMORY", flush=True)
        while (job := read_json_line(sys.stdin)) is not None:
            if job.get("exit") is True:
                break
            alias = job.get("provider")
            try:
                result = run_job(providers[alias], job)
            except Exception as error:
                result = {"status": "failed", "error": type(error).__name__}
            result.update(provider=alias, observed_at=datetime.now(UTC).isoformat())
            if contains_credential(result, [config["key"] for config in providers.values()]):
                result = {"status": "failed", "error": "credential_output_blocked"}
            records.append(result)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(
                json.dumps(
                    {
                        "scope": "Provider layer only; no real wallet HTTP billing or actual supplier charges verified",
                        **snapshot,
                        "actual_supplier_charges": None,
                        "records": records,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
                + "\n"
            )
            print(json.dumps(result, ensure_ascii=False), flush=True)
    finally:
        providers.clear()
        print("CREDENTIALS_DISCARDED", flush=True)


if __name__ == "__main__":
    main()
