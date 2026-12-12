"""Offline learning-scene software contracts; never calls a provider."""

import csv
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.errors import ApiError
from app.services.ai_wallet import _prepare_context
from app.tests.test_ai_relay_sse import DONE, USAGE, choice, event, parse
from app.services.ai_relay_sse import RelaySSEError

with (Path(__file__).parent / "data/learning_contract_v1.tsv").open(encoding="utf8") as f:
    CASES = list(csv.DictReader(f, delimiter="\t"))
assert [r["id"] for r in CASES] == [f"{family}0{i}" for family in "ABCDE" for i in range(1, 5)]


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_learning_contract(case):
    scene, text, mode = case["scene"], case["prompt"], case["outcome"]
    if mode == "long":
        text += ("练习材料。" * 1600)[: 8000 - len(text)]
        assert len(text) == 8000
    body = SimpleNamespace(conversation_id=None, content=text, scene=scene)
    # No history, account memory, provider or DB is needed for a new text question.
    if mode == "reject":
        with pytest.raises(ApiError) as err:
            _prepare_context(None, None, body, None)
        assert (err.value.status, err.value.code) == (400, 40022)
        return
    _, messages, size = _prepare_context(None, None, body, None)
    assert messages[-1] == {"role": "user", "content": text}
    if scene == "general":
        assert len(messages) == 1
    else:
        assert [m["role"] for m in messages] == ["system", "user"]
        system = messages[0]["content"]
        assert f"[learning-scene-v1/{scene}]" in system
        assert case["guard"] in system and "不要声称读取了学习档案" in system
    assert size == sum(128 + len(m["content"].encode()) for m in messages)
    # Reuse the protocol fixture, keep control metadata out of display text.
    marker = "synthetic-receipt-never-display"
    seen = []
    if mode in {"error", "mismatch", "incomplete"}:
        bad, code = {
            "error": (event({"error": {"message": marker}}), "upstream_stream_error"),
            "mismatch": (choice(marker, "stop", "other") + DONE, "upstream_model_mismatch"),
            "incomplete": (choice("片段") + DONE, "upstream_incomplete"),
        }[mode]
        with pytest.raises(RelaySSEError) as err:
            parse(bad, seen.append)
        assert str(err.value) == code and marker not in "".join(seen)
        return
    wire = event(
        {"id": marker, "model": "m", "choices": [{"index": 0, "delta": {"content": "要点"}}]}
    ) + choice("示例", "stop")
    result = parse(wire + ([] if mode == "missing_usage" else USAGE) + DONE, seen.append)
    assert seen == ["要点", "示例"] and result.content == "要点示例"
    assert (result.prompt_tokens, result.output_tokens) == (
        (None, None) if mode == "missing_usage" else (4, 2)
    )
