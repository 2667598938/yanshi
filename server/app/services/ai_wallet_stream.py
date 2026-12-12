"""SSE transport for the isolated wallet route."""

import json
from contextlib import aclosing
from functools import partial

import anyio
from fastapi.responses import StreamingResponse

from ..models import AIMessage
from . import ai_free_budget, ai_wallet
from .ai_providers import ProviderError


class WalletStreamResponse(StreamingResponse):
    async def stream_response(self, send):
        async with aclosing(self.body_iterator):
            await super().stream_response(send)


def stream_run(sessions, run, provider, call):
    if provider is not None and run.policy.get("relay_preview"):
        from .ai_relay_stream import preview_stream

        return preview_stream(sessions, run, provider, call)
    run_id, user_id = run.id, run.user_id

    def finish(reason=None, result=None):
        with sessions() as db:
            return ai_wallet.finish(db, user_id, run_id, reason=reason, result=result)

    async def events():
        sequence = 0

        def event(kind, **fields):
            nonlocal sequence
            sequence += 1
            payload = {
                "type": kind,
                "run_id": run_id,
                "sequence": sequence,
                "message_id": run.message_id,
                **fields,
            }
            return f"id: {run_id}:{sequence}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"

        outcome = run
        try:
            if provider is not None:
                with sessions() as db:
                    message = db.get(AIMessage, run.message_id)
                    convo_id = message.conversation_id if message else None
                yield event("status", state="waiting_first_token", conversation_id=convo_id)
                not_dispatched = object()

                def generate():
                    # The thread pool can queue work longer than a reservation lives.
                    # Claim from a fresh transaction only after this worker is running.
                    with sessions() as db:
                        if ai_wallet.claim_dispatch(db, user_id, run_id) is None:
                            return not_dispatched
                    model, messages = call
                    complete = provider.complete_text
                    if run.policy.get("free_ai"):
                        remember = partial(
                            ai_free_budget.record_provider_reference, sessions, run_id
                        )
                        complete = partial(complete, on_request_id=remember)
                    return complete(model, messages, run.policy["max_output"])

                try:
                    result = await anyio.to_thread.run_sync(generate, abandon_on_cancel=True)
                except ProviderError as error:
                    reason = {
                        "upstream_rate_limited": "provider_rate_limited",
                        "upstream_unavailable": "provider_unavailable",
                        "upstream_timeout": "provider_timeout",
                        "upstream_incomplete": "provider_incomplete",
                    }.get(str(error), "provider_failed")
                    outcome = finish(reason=reason)
                else:
                    outcome = (
                        finish(reason="interrupted")
                        if result is not_dispatched
                        else finish(result=result)
                    )
            with sessions() as db:
                message = db.get(AIMessage, outcome.message_id) if outcome.message_id else None
                if outcome.state == "succeeded" and message:
                    content, convo_id = message.content, message.conversation_id
                else:
                    content, convo_id = "", None
            if content:
                yield event("delta", text=content, state="streaming")
                yield event(
                    "done",
                    state="succeeded",
                    reply=content,
                    conversation_id=convo_id,
                    prompt_tokens=outcome.input_tokens,
                    completion_tokens=outcome.output_tokens,
                    truncated=outcome.reason == "output_limit",
                    receipt=ai_wallet.receipt(outcome),
                )
            else:
                yield event(
                    "error",
                    state=outcome.state if outcome.state != "succeeded" else "interrupted",
                    message=ai_wallet.TERMINAL_REASONS.get(outcome.reason, "生成记录不可读取"),
                    receipt=ai_wallet.receipt(outcome),
                )
        finally:
            if outcome.state == "reserved":
                # ASGI abort can cancel the generator while the provider thread is pending.
                with anyio.CancelScope(shield=True):
                    finish(reason="interrupted")

    return WalletStreamResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-store", "X-Accel-Buffering": "no"},
    )
