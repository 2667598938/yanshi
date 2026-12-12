"""Closed ordinary-wallet trial: one producer; subscription is read-only.

Only the admitted process-local test binding can claim the already quoted run.
Commit each exposed prefix before observation. SSE ids encode durable character
offsets, not heartbeats. No new storage or automatic model selection.
"""
import asyncio
import json
import threading
from time import monotonic

from fastapi.responses import StreamingResponse

from ..models import AIMessage
from ..models.ai import AIWalletRun
from ..time import utcnow
from . import ai_wallet
from .ai_providers import ProviderError
from .ai_wallet_admitted_stream import binding_for, read

_SLOTS = threading.BoundedSemaphore(4)
_JOBS = {}
_LOCK = threading.Lock()


def _run(app, run, provider, call, job):
    sessions = app.state.session_factory
    uid, rid = run.user_id, run.id

    def finish(**kw):
        with sessions() as db:
            db.info["settings"] = app.state.settings
            ai_wallet.finish(db, uid, rid, **kw)

    pending = []
    pending_size = 0
    last_flush = 0.0

    def flush():
        nonlocal pending_size, last_flush
        if not pending:
            return
        text = "".join(pending)
        pending.clear()
        pending_size = 0
        last_flush = monotonic()
        with sessions() as db:
            ai_wallet.lock_wallet(db, uid)
            row = db.get(AIWalletRun, rid)
            if row.state != "reserved" or row.expires_at <= utcnow():
                raise ProviderError("upstream_canceled")
            msg = db.get(AIMessage, row.message_id)
            msg.content += text
            db.commit()

    def emit(text):
        nonlocal pending_size
        pending.append(text)
        pending_size += len(text)
        # Persist the first visible text immediately; coalesce tiny subsequent
        # deltas to avoid a database write per token.
        if pending_size >= 8192 or monotonic() - last_flush >= .08:
            flush()

    try:
        binding = binding_for(app)
        with sessions() as db:
            db.info["settings"] = app.state.settings
            claimed = ai_wallet.claim_dispatch(db, uid, rid, stream_binding=binding)
        if not claimed:
            finish(reason="interrupted")
            return
        result = read(app, sessions, binding, claimed, provider, call, emit)
        flush()
        # No reader is charged simply for server-side work. Wait briefly for
        # the ASGI sender to accept the entire final public prefix, not metadata.
        with job["condition"]:
            delivered = job["condition"].wait_for(
                lambda: job["sent"] >= len(result[0]), timeout=1.5
            )
        # The transport observation is not the upstream execution outcome.
        # No final reader means zero charge, not an invented upstream interruption.
        finish(
            result=result, stream_binding=binding_for(app),
            delivery_evidence="server_sent_complete" if delivered else (
                "server_sent_partial" if job["sent"] else "unconfirmed"
            ),
        )
    except ProviderError as e:
        code = str(e)
        reason = "provider_" + code.removeprefix("upstream_")
        if code == "upstream_model_mismatch":
            reason = "model_unverified"
        finish(reason=reason if reason in ai_wallet.TERMINAL_REASONS else "provider_failed")
    except Exception:
        # A transport/DB failure is not success and never authorizes redispatch.
        finish(reason="provider_failed")
    finally:
        with _LOCK:
            _JOBS.pop(rid, None)
        _SLOTS.release()


def observe(request, run, provider, call):
    app = request.app
    rid = run.id
    sessions = app.state.session_factory
    cursor = request.headers.get("last-event-id", "")
    prefix, _, suffix = cursor.rpartition(":")
    # Durable ids: 1=status, 1+character offset=delivered prefix, next=terminal.
    offset = int(suffix) - 1 if prefix == rid and suffix.isascii() and suffix.isdigit() and len(suffix) <= 8 else 0
    offset = max(0, offset)

    # The JSON protocol validates contiguous event numbers on *each* HTTP
    # subscription. SSE's id field is a different, durable resume cursor.
    sequence = 0

    def frame(index, kind, **fields):
        nonlocal sequence
        sequence += 1
        obj = dict(type=kind, run_id=rid, sequence=sequence, message_id=run.message_id, **fields)
        return f"id: {rid}:{index}\ndata: {json.dumps(obj,ensure_ascii=False)}\n\n"

    async def stream():
        nonlocal offset
        recorded_partial = False
        if call is not None:
            if _SLOTS.acquire(blocking=False):
                job = {"condition": threading.Condition(), "sent": 0}
                with _LOCK:
                    _JOBS[rid] = job
                threading.Thread(target=_run,args=(app,run,provider,call,job),daemon=True).start()
            else:
                with sessions() as db:
                    ai_wallet.finish(db,run.user_id,rid,reason="provider_rate_limited")
        with sessions() as db:
            msg = db.get(AIMessage,run.message_id)
            conversation_id = msg.conversation_id
            offset = min(offset,len(msg.content))
        if not offset:
            yield frame(1,"status",state="waiting_first_token",conversation_id=conversation_id)
        heartbeat = monotonic()+10
        while True:
            with sessions() as db:
                row = db.get(AIWalletRun,rid)
                if row.state == "reserved" and row.expires_at <= utcnow():
                    row = ai_wallet.finish(db,run.user_id,rid,reason="expired")
                content = db.get(AIMessage,row.message_id).content or ""
            if len(content)>offset:
                end=len(content)
                yield frame(1+end,"delta",text=content[offset:end],state="streaming")
                with _LOCK:
                    job=_JOBS.get(rid)
                if job:
                    with job["condition"]:
                        if offset <= job["sent"]:
                            job["sent"]=max(end,job["sent"])
                        job["condition"].notify_all()
                if not recorded_partial:
                    # This is an ASGI transport observation. Never update an ended
                    # run because someone reads its retained text much later.
                    with sessions() as db:
                        ai_wallet.lock_wallet(db,run.user_id)
                        current = db.get(AIWalletRun, rid)
                        if current.state == "reserved" and current.stream_outcome is None:
                            current.stream_outcome = {
                                "execution_status": "running",
                                "delivery_evidence": "server_sent_partial",
                                "billing_status": "reserved",
                                "usage_verification": "pending",
                            }
                        db.commit()
                    recorded_partial = True
                offset=end
            if row.state!="reserved":
                rec=ai_wallet.receipt(row)
                if row.state=="succeeded":
                    yield frame(2+len(content),"done",state=row.state,reply=content,
                                conversation_id=conversation_id,prompt_tokens=row.input_tokens,
                                completion_tokens=row.output_tokens,truncated=row.reason=="output_limit",receipt=rec)
                else:
                    yield frame(2+len(content),"error",state=row.state,
                                message=ai_wallet.TERMINAL_REASONS.get(row.reason,"生成未完成"),receipt=rec)
                return
            if monotonic()>=heartbeat:
                yield ": keep-alive\n\n"
                heartbeat=monotonic()+10
            await asyncio.sleep(.05)
    return StreamingResponse(stream(),media_type="text/event-stream",
                             headers={"Cache-Control":"no-store","X-Accel-Buffering":"no"})
