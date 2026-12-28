"""From server/, PYTHONPATH=. python ../docs/.../verify_contract.py (offline)."""

import hashlib
import json
from pathlib import Path
from unittest.mock import patch

from app.services.ai_providers import Provider

HERE = Path(__file__).resolve().parent
old = HERE.parent / "20261228-ai-provider-failure-evidence/live-results.json"
record = next(
    row
    for row in json.loads(old.read_bytes())["records"]
    if row["provider"] == "tianyi" and row["capability"] == "reasoning"
)
captures = []
for profile in ("standard", "completion_tokens", "completion_tokens_no_thinking"):
    p = Provider(
        "openai_compatible", "https://fixture.invalid/v1", "synthetic-only", request_profile=profile
    )
    # Historical counters only. The content and finish reason are synthetic negative controls.
    obj = {
        "model": record["model"],
        "choices": [{"message": {"content": "38"}, "finish_reason": "stop"}],
        "usage": {
            "prompt_tokens": record["input_tokens"],
            "completion_tokens": record["output_tokens"],
            "completion_tokens_details": {
                "reasoning_tokens": record["usage_details"]["reasoning_tokens"]
            },
        },
    }
    with patch("app.services.ai_providers.request_json", return_value=(obj, None)) as transport:
        status, usage, _, _ = p.probe(record["model"], "reasoning")
        transport.assert_called_once()
        _, method, path, _, body = transport.call_args.args
    assert status == "truncated" and usage == (30, 258, {"reasoning_tokens": 256})
    assert body["max_completion_tokens"] == record["effective_output_limit"] == 256
    assert "max_tokens" not in body
    captures.append(dict(profile=profile, method=method, path=path, body=body, status=status))
print(
    json.dumps(
        dict(
            live=False,
            source_sha256=hashlib.sha256(old.read_bytes()).hexdigest(),
            replay=obj,
            captures=captures,
        ),
        ensure_ascii=False,
        indent=2,
    )
)
