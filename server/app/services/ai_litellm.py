"""Use the LiteLLM SDK for pure request conversion only, never for HTTP or retries."""

import os
from copy import deepcopy
from functools import cache


@cache
def adapters():
    # Set these before the very first import, including on a cold worker. Never let a
    # process setting enable background downloads or remote pricing in the gateway.
    os.environ["LITELLM_OFFLINE_MODE"] = "true"
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "true"
    import litellm
    from litellm.llms.anthropic.chat.transformation import AnthropicConfig
    from litellm.llms.openai.chat.gpt_transformation import OpenAIGPTConfig

    litellm.suppress_debug_info = True
    litellm.turn_off_message_logging = True
    return AnthropicConfig, OpenAIGPTConfig


def render(anthropic, model, messages, options, *, probe_png=None):
    """No credentials, endpoint, client, external media or user-supplied tool arguments."""
    turns = []
    for turn in messages:
        if (
            set(turn) != {"role", "content"}
            or turn["role"] not in {"system", "user", "assistant"}
            or not isinstance(turn["content"], str)
        ):
            raise ValueError("invalid text turn")
        turns.append(dict(turn))
    if probe_png is not None:
        # Locally generated fixture only. Never expose SDK URL ingestion to user content.
        turns[-1]["content"] = [
            {"type": "text", "text": turns[-1]["content"]},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{probe_png}"}},
        ]
    anthropic_config, openai_config = adapters()
    adapter = anthropic_config() if anthropic else openai_config()
    params = deepcopy(options)
    if anthropic and "tools" in params:
        params = adapter.map_openai_params(params, {}, model, drop_params=False)
    payload = adapter.transform_request(
        model=model, messages=turns, optional_params=params, litellm_params={}, headers={}
    )
    # The published ID, quote limit and streaming mode belong to the platform.
    if (
        payload["model"] != model
        or payload.get("stream") != options.get("stream")
        or payload.get("max_tokens") != options.get("max_tokens")
        or payload.get("max_completion_tokens") != options.get("max_completion_tokens")
        or set(payload) - {"model", "messages", "system", *options}
    ):
        raise ValueError("unexpected provider parameters")
    return payload
