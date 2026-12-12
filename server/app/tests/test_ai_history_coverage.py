from types import SimpleNamespace

import pytest

from app.services.ai_history_turns import bounded_complete_turns


def turn(index, text, trace="{}"):
    def row(role, value):
        return SimpleNamespace(
            role=role, content=value, image_keys=None, tool_trace=trace, id=index
        )

    return [row("assistant", "示例"), row("user", text)]


@pytest.mark.parametrize(
    ("rows", "expected", "why"),
    [
        ([], [], None),
        (turn(1, "研" * 8000), [], "byte_limit"),
        ([r for i in reversed(range(5)) for r in turn(i, "短问")], [1, 2, 3, 4], "turn_limit"),
        (
            [r for i in reversed(range(4)) for r in turn(i, "短问")]
            + turn(0, "不计", '{"failed":true}'),
            [0, 1, 2, 3],
            None,
        ),
    ],
)
def test_coverage_describes_actual_eligible_projection_only(rows, expected, why):
    coverage = {"omitted_by": None}
    actual = bounded_complete_turns(rows, coverage=coverage)
    assert actual == bounded_complete_turns(rows)
    assert [q.id for q, _ in actual[0]] == expected
    assert coverage == {"included_turns": len(expected), "omitted_by": why}
