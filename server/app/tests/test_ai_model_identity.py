import pytest

from app.modules.ai.services.ai_providers import _model_matches


@pytest.mark.parametrize(
    ("requested", "returned"),
    [
        ("glm-5.3", "glm-5.3"),
        ("Xing-VL2.0", "xing-vl2.0"),
        ("deepseek-v4.1-flash", "deepseek-v4.1-flash"),
        # Dated snapshots of the requested model still identify it.
        ("gpt-4o-mini", "gpt-4o-mini-2024-07-18"),
        ("deepseek-v4.1-flash", "deepseek-v4.1-flash-1017"),
        ("claude-sonnet-4-5", "claude-sonnet-4-5-20250929"),
        ("gemini-2.0-flash", "gemini-2.0-flash-001"),
        ("glm-5.3", " glm-5.3 "),
        # An upstream that names no model is not reported as a mismatch.
        ("glm-5.3", None),
        ("glm-5.3", ""),
        ("glm-5.3", "   "),
        ("glm-5.3", {"id": "glm-5.3"}),
    ],
)
def test_model_identity_accepts_the_requested_model_and_its_snapshots(requested, returned):
    assert _model_matches(requested, returned) is True


@pytest.mark.parametrize(
    ("requested", "returned"),
    [
        ("glm-5.3", "gpt-6.2-sol"),
        ("glm-5.4", "gpt-6.2-sol"),
        ("gpt-5.6-sol", "gpt-6.2-sol"),
        # A sibling variant is another model.
        ("glm-5.3", "glm-5.3-flashx"),
        ("glm-5.3", "glm-5.30"),
        ("step-5", "step-5-preview"),
        ("deepseek-v4.1-flash-1017", "deepseek-v4.1-flash"),
        ("gpt-4o-mini-2024-07-18", "gpt-4o-mini-2024-08-06"),
    ],
)
def test_model_identity_rejects_another_model_or_a_sibling_variant(requested, returned):
    assert _model_matches(requested, returned) is False


@pytest.mark.parametrize("served", ["glm-5.300", "glm-5.3-١٢", "glm-5.320261228"])
def test_numeric_sibling_is_not_a_snapshot(served):
    assert not _model_matches("glm-5.3", served)
