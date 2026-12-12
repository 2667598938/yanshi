import json
import unittest

from app.services.ai_relay_sse import RelaySSEError, read_relay_sse


def event(obj):
    return [b"data: " + json.dumps(obj, ensure_ascii=False).encode() + b"\r\n", b"\r\n"]


def choice(text, finish=None, model="m"):
    item = {"index": 0, "delta": {"content": text}, "finish_reason": finish}
    return event({"model": model, "choices": [item]})


DONE = [b"data: [DONE]\n", b"\n"]
USAGE = event(
    {"choices": [], "usage": {"prompt_tokens": 4, "completion_tokens": 2, "total_tokens": 6}}
)


def parse(lines, callback=lambda text: None):
    return read_relay_sse(lines, expected_model="m", on_delta=callback)


class TestRelaySSE(unittest.TestCase):
    def test_deltas_precede_completion(self):
        seen = []

        def upstream():
            yield b": heartbeat\n"
            yield b"\n"
            yield from choice("你")
            assert seen == ["你"]
            yield from choice("好", "stop")
            assert seen == ["你", "好"]
            yield from USAGE
            yield from DONE

        result = parse(upstream(), seen.append)
        assert (result.content, result.prompt_tokens, result.output_tokens) == ("你好", 4, 2)
        assert result.served_model == "m" and not result.truncated

    def test_missing_usage_is_not_zero(self):
        result = parse(choice("partial", "length") + DONE)
        assert result.truncated and result.prompt_tokens is None and result.output_tokens is None

    def test_untrusted_or_incomplete(self):
        bad_counts = {"prompt_tokens": True, "completion_tokens": 1}
        invalid_usage = event({"choices": [], "usage": bad_counts})
        unnamed = event(
            {"choices": [{"index": 0, "delta": {"content": "x"}, "finish_reason": "stop"}]}
        )
        cases = [
            (unnamed + DONE, "upstream_model_mismatch"),
            (choice("x") + DONE, "upstream_incomplete"),
            (choice("x", "stop") + USAGE, "upstream_incomplete"),
            (choice("x") + event({"error": {"message": "private"}}), "upstream_stream_error"),
            (choice("x") + choice("wrong", "stop", "other") + DONE, "upstream_model_mismatch"),
            (choice("x", "stop") + invalid_usage + DONE, "upstream_protocol_error"),
            (choice("x", "stop") + USAGE + USAGE + DONE, "upstream_protocol_error"),
            (choice("x", "stop") + choice("late") + DONE, "upstream_protocol_error"),
            ([b"data: \xff", b""], "upstream_protocol_error"),
            ([b"data: {", b""], "upstream_protocol_error"),
            ([b'data: {"choices":[],"choices":[]}', b""], "upstream_protocol_error"),
            ([b"x" * 262145], "response_too_large"),
        ]
        for lines, code in cases:
            with self.subTest(code=code), self.assertRaises(RelaySSEError) as exc:
                parse(lines)
            self.assertEqual(exc.exception.code, code)
            self.assertEqual(str(exc.exception), code)
