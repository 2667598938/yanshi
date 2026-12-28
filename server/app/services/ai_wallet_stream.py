"""SSE transport for the isolated wallet route."""

import asyncio
import json
from contextlib import aclosing
from functools import partial

import anyio
from fastapi.responses import StreamingResponse

from ..models import AIMessage
from ..models.ai import AIWalletRun
from ..time import utcnow
from . import ai_free_budget, ai_wallet
from .ai_providers import ProviderError

KEEPALIVE_SECONDS = 10
DELIVERY_CHARS = 4096
MAX_INLINE_REPLY_BYTES = 900_000


class WalletStreamResponse(StreamingResponse):
    async def stream_response(self, send):
        async with aclosing(self.body_iterator):
            await super().stream_response(send)


def stream_run(sessions, run, provider, call):
    run_id, user_id = run.id, run.user_id

    def finish(reason=None, result=None):
        with sessions() as db:
            return ai_wallet.finish(db, user_id, run_id, reason=reason, result=result)

    def generate():
        # Claim only after the thread pool has a worker. A canceled or expired queue
        # entry must never cause a new supplier request.
        with sessions() as db:
            claimed = ai_wallet.claim_dispatch(
                db, user_id, run_id, generation_timeout=provider.generation_timeout
            )
        if claimed is None:
            return finish(reason="interrupted")
        model, messages = call
        complete = provider.complete_text
        if run.policy.get("free_ai"):
            remember = partial(ai_free_budget.record_provider_reference, sessions, run_id)
            complete = partial(complete, on_request_id=remember)
        try:
            result = complete(model, messages, run.policy["max_output"])
        except ProviderError as error:
            code = str(error)
            reason = "provider_" + code.removeprefix("upstream_")
            if code in {"dns_failed", "connect_failed"}:
                reason = "provider_unavailable"
            return finish(
                reason=reason if reason in ai_wallet.TERMINAL_REASONS else "provider_failed"
            )
        return finish(result=result)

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
                worker = asyncio.create_task(
                    anyio.to_thread.run_sync(generate, abandon_on_cancel=True)
                )
                try:
                    while True:
                        done, _ = await asyncio.wait({worker}, timeout=KEEPALIVE_SECONDS)
                        if done:
                            outcome = worker.result()
                            break
                        with sessions() as db:
                            current = db.get(AIWalletRun, run_id)
                        if current.state != "reserved":
                            outcome = current
                            break
                        if current.expires_at <= utcnow():
                            outcome = finish(reason="expired")
                            if outcome.state != "reserved":
                                break
                        yield ": keep-alive\n\n"
                finally:
                    worker.cancel()
                    with anyio.CancelScope(shield=True):
                        await asyncio.gather(worker, return_exceptions=True)
            with sessions() as db:
                message = db.get(AIMessage, outcome.message_id) if outcome.message_id else None
                if outcome.state == "succeeded" and message:
                    content, convo_id = message.content, message.conversation_id
                else:
                    content, convo_id = "", None
            if content:
                for start in range(0, len(content), DELIVERY_CHARS):
                    yield event(
                        "delta", text=content[start : start + DELIVERY_CHARS], state="streaming"
                    )
                # Preserve the original reply field for ordinary API clients.
                # Larger settled answers already arrived in ordered delta frames;
                # do not duplicate them in an event that would exceed SSE limits.
                inline = (
                    {"reply": content}
                    if len(json.dumps(content, ensure_ascii=False).encode())
                    <= MAX_INLINE_REPLY_BYTES
                    else {"reply_in_deltas": True}
                )
                yield event(
                    "done",
                    state="succeeded",
                    **inline,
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
