"""SSE transport for the isolated wallet route."""

import asyncio
import json
import time
from contextlib import aclosing
from functools import partial
from queue import Empty, Full, Queue

import anyio
from fastapi.responses import StreamingResponse

from app.errors import ApiError
from app.models import AIMessage
from app.models.ai import AIWalletRun
from app.time import utcnow

from . import ai_usage, ai_wallet
from .ai_provider_sse import StreamAbort
from .ai_providers import BeforeSendError, ProviderError

KEEPALIVE_SECONDS = 10
DELIVERY_CHARS = 4096
MAX_INLINE_REPLY_BYTES = 900_000


class WalletStreamResponse(StreamingResponse):
    async def stream_response(self, send):
        async with aclosing(self.body_iterator):
            await super().stream_response(send)


def stream_run(sessions, run, provider, call, *, settings=None):
    run_id, user_id = run.id, run.user_id
    native = bool(
        provider is not None and run.policy.get("free_ai") and run.policy.get("native_stream")
    )
    abort = StreamAbort()
    deltas = Queue(maxsize=32)

    def finish(reason=None, result=None, **details):
        with sessions() as db:
            return ai_wallet.finish(db, user_id, run_id, reason=reason, result=result, **details)

    def invoke(active, model, messages, publish):
        try:
            abort.check()
        except ProviderError as exc:
            raise BeforeSendError("upstream_interrupted") from exc
        remember = partial(ai_usage.record_provider_reference, sessions, run_id)
        if native:
            streamed = active.stream_text(
                model,
                messages,
                run.policy["max_output"],
                on_delta=publish,
                on_request_id=remember,
                abort=abort,
            )
            content, inputs, outputs, truncated, served, _ = streamed
            return content, inputs or None, outputs or None, truncated, served
        return active.complete_text(
            model, messages, run.policy["max_output"], on_request_id=remember
        )

    def generate(publish):
        # Claim only once a worker is available. A closed or expired queue item must not send.
        try:
            with sessions() as db:
                claimed = ai_wallet.claim_dispatch(
                    db, user_id, run_id, generation_timeout=provider.generation_timeout
                )
        except ApiError as exc:
            if exc.code != 42927:
                raise
            return finish(reason="channel_limit")
        if claimed is None:
            return finish(reason="interrupted")
        model, messages = call
        active_model_id = claimed.model_id
        try:
            try:
                result = invoke(provider, model, messages, publish)
            except BeforeSendError as exc:
                # Never infer retry safety from status codes, a timeout, missing usage or empty output.
                if (
                    str(exc) not in {"dns_failed", "connect_failed"}
                    or not settings
                    or not run.policy.get("automatic")
                    or run.policy.get("route_reason")
                ):
                    raise
                try:
                    abort.check()
                except ProviderError as exc:
                    raise BeforeSendError("upstream_interrupted") from exc
                try:
                    with sessions() as db:
                        alternative = ai_wallet.switch_before_send(db, settings, user_id, run_id)
                except ApiError:
                    alternative = None
                if not alternative:
                    raise
                backup, backup_model = alternative
                active_model_id = claimed.policy["backup_id"]
                result = invoke(backup, backup_model, messages, publish)
        except ProviderError as error:
            code = str(error)
            reason = "provider_" + code.removeprefix("upstream_")
            if code in {"dns_failed", "connect_failed"}:
                reason = "provider_unavailable"
            elif code == "upstream_interrupted":
                reason = "interrupted"
            return finish(
                reason=reason if reason in ai_wallet.TERMINAL_REASONS else "provider_failed",
                unsent_model_id=active_model_id if isinstance(error, BeforeSendError) else None,
                mismatched_model=getattr(error, "served_model", None),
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
        delivered = 0
        try:
            if provider is not None:
                with sessions() as db:
                    message = db.get(AIMessage, run.message_id)
                    convo_id = message.conversation_id if message else None
                yield event(
                    "status",
                    state="waiting_first_token",
                    conversation_id=convo_id,
                    **({"delivery_mode": "native_stream"} if native else {}),
                )
                loop = asyncio.get_running_loop()
                wake = asyncio.Event()

                def publish(text):
                    for offset in range(0, len(text), DELIVERY_CHARS):
                        part = text[offset : offset + DELIVERY_CHARS]
                        while True:
                            abort.check()
                            try:
                                deltas.put(part, timeout=0.1)
                                loop.call_soon_threadsafe(wake.set)
                                break
                            except Full:
                                continue

                worker = asyncio.create_task(
                    anyio.to_thread.run_sync(partial(generate, publish), abandon_on_cancel=True)
                )
                next_check = time.monotonic() + (0.5 if native else KEEPALIVE_SECONDS)
                next_heartbeat = time.monotonic() + KEEPALIVE_SECONDS
                try:
                    while True:
                        if worker.done():
                            outcome = worker.result()
                            break
                        now = time.monotonic()
                        if now >= next_check:
                            with sessions() as db:
                                current = db.get(AIWalletRun, run_id)
                            if current.state != "reserved":
                                outcome = current
                                break
                            if current.expires_at <= utcnow():
                                outcome = finish(reason="expired")
                                if outcome.state != "reserved":
                                    break
                            next_check = now + (0.5 if native else KEEPALIVE_SECONDS)
                        if now >= next_heartbeat:
                            yield ": keep-alive\n\n"
                            next_heartbeat = now + KEEPALIVE_SECONDS
                        wake.clear()
                        try:
                            part = deltas.get_nowait()
                        except Empty:
                            pass
                        else:
                            delivered += len(part)
                            yield event("delta", text=part, state="streaming", provisional=True)
                            continue
                        wait_wake = asyncio.create_task(wake.wait())
                        try:
                            await asyncio.wait(
                                {worker, wait_wake},
                                timeout=max(0, min(next_check, next_heartbeat) - time.monotonic()),
                                return_when=asyncio.FIRST_COMPLETED,
                            )
                        finally:
                            wait_wake.cancel()
                            with anyio.CancelScope(shield=True):
                                await asyncio.gather(wait_wake, return_exceptions=True)
                finally:
                    # The provider may be blocked waiting for network input or a
                    # slow consumer. Signal it before abandoning the worker.
                    abort.cancel()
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
                for start in range(delivered, len(content), DELIVERY_CHARS):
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
                    **({"provisional": False} if native else {}),
                )
            else:
                message = ai_wallet.TERMINAL_REASONS.get(outcome.reason, "生成记录不可读取")
                if native and outcome.dispatched_at is not None:
                    message = message.replace("，本次未扣额度", "").replace("，已释放预占额度", "")
                    message += "；未确认的回复未保存，本次免费用量与供应商费用仍待核对"
                yield event(
                    "error",
                    state=outcome.state if outcome.state != "succeeded" else "interrupted",
                    message=message,
                    receipt=ai_wallet.receipt(outcome),
                    **({"discard_provisional": True} if native else {}),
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
