"""Opt-in staging/test pilot, bound to the provider selected by the wallet itself.

No HTTP issuer, default approval, client-selected source or production activation.
The embedding application must supply verified observation and independent
approval. TEST denotes the synthetic settlement scope, not supplier money.
"""
from dataclasses import dataclass, field
from datetime import timedelta
from time import monotonic, time
from uuid import uuid4

from ..errors import ApiError
from ..models import AIConversation, AIMessage, User
from ..models.ai import AIPlatformConnection, AIPlatformModel, AIWalletBucket, AIWalletRun
from ..time import utcnow
from . import ai_model_governance, ai_stream_admission as gate, ai_wallet
from .ai_providers import ProviderError
from .ai_wallet_sse_source import open_stream
from .ai_relay_sse import RelaySSEError, read_relay_sse


@dataclass(frozen=True)
class Binding:
    user_id: int
    model_id: str
    model_revision: int
    connection_id: str
    connection_revision: int
    upstream_model: str
    evidence: tuple = field(repr=False, default=())
    tag: str = field(default_factory=lambda: uuid4().hex)
    renew: bool = False

    def matches(self, db, uid, mid):
        if db.info["settings"].environment not in ("test", "staging") or (uid,str(mid))!=(self.user_id,self.model_id):
            return False
        model=db.get(AIPlatformModel,self.model_id)
        connection=db.get(AIPlatformConnection,self.connection_id)
        scope=gate.Binding(self.connection_id,self.connection_revision,self.model_id,self.model_revision,
                           self.upstream_model,"openai_compatible","same_stream_terminal_usage","TEST")
        if len(self.evidence)!=3: return False
        observed,approved,trust=self.evidence
        if not gate.eligible(scope,observed,approved,now=int(time()),**trust): return False
        return bool(model and model.status=="published" and "text" in model.verified_capabilities
                    and model.provider_model_id==self.upstream_model and model.revision==self.model_revision
                    and model.connection_id==self.connection_id and connection and connection.enabled
                    and connection.protocol=="openai_compatible" and connection.revision==self.connection_revision)


def binding_for(app):
    if app.state.settings.environment not in ("test", "staging"):
        return None
    binding=getattr(app.state,"ordinary_wallet_admission",None)
    return binding if isinstance(binding,Binding) else None


def active(db, binding, run):
    return bool(binding and run and run.policy.get("admitted_stream_tag")==binding.tag
        and not run.policy.get("relay_preview") and not run.policy.get("free_ai")
        and binding.matches(db, run.user_id,run.model_id))


def extend(db, binding, uid, rid):
    if not binding or not binding.renew or db.info["settings"].environment not in ("test","staging"):return None
    ai_wallet.lock_wallet(db,uid)
    ai_model_governance.lock_configuration(db)
    run=db.get(AIWalletRun,rid,populate_existing=True)
    now=utcnow()
    if not active(db,binding,run) or run.user_id!=uid or run.state!="reserved" or not run.dispatched_at or run.expires_at<=now or not run.allocation:
        return None
    user=db.get(User,uid)
    if not user or user.status!="active": return None
    try: ai_wallet._eligible_model(db,uid,run.model_id)
    except ApiError: return None
    msg=db.get(AIMessage,run.message_id)
    convo=db.get(AIConversation,msg.conversation_id) if msg else None
    if not convo or convo.user_id!=uid or convo.request_token!=rid or convo.busy_until!=run.expires_at:return None
    limit=min(run.dispatched_at+timedelta(seconds=75),now+timedelta(seconds=20))
    for item in run.allocation:
        bucket=db.get(AIWalletBucket,item["bucket_id"])
        if not bucket or bucket.user_id!=uid or bucket.reserved<item["units"] or bucket.expires_at<=now:return None
        limit=min(limit,bucket.expires_at)
    if limit>run.expires_at:
        run.expires_at=convo.busy_until=limit
    db.commit()
    return run.expires_at


def read(app,sessions,binding,run,provider,call,emit):
    start=monotonic();hard=start+75;phase=start+30
    lease=start+(run.expires_at-utcnow()).total_seconds()
    next_check=0.0
    held=""
    def check():
        nonlocal next_check
        at=monotonic()
        if at>=min(hard,phase,lease):raise ProviderError("upstream_timeout")
        if at>=next_check:
            next_check=at+0.4
            with sessions() as db:
                current=db.get(AIWalletRun,run.id)
                if not current or current.state!="reserved":raise ProviderError("upstream_canceled")
        return min(hard,phase,lease)
    def show(text):
        nonlocal lease,phase,held
        check()
        # Never expose the selected connection credential,
        # including a credential straddling two publicly-visible content chunks.
        key=provider.key
        raw=held+text
        if not key or key in raw:raise ProviderError("upstream_protocol_error")
        n=min(len(key)-1,len(raw))
        while n and not raw.endswith(key[:n]):n-=1
        out,held=(raw[:-n],raw[-n:]) if n else (raw,"")
        if not out:return
        if binding.renew and lease-monotonic()<12:
            with sessions() as db:
                db.info["settings"]=app.state.settings
                until=extend(db,binding_for(app),run.user_id,run.id)
            if not until: raise ProviderError("upstream_canceled")
            lease=monotonic()+(until-utcnow()).total_seconds()
        emit(out);phase=monotonic()+20
    try:
        with open_stream(provider,call[0],call[1],run.policy["max_output"],check) as read_line:
            def lines():
                while True:
                    raw=read_line()
                    check()
                    if not raw:return
                    yield raw
            result=read_relay_sse(lines(),on_delta=show,expected_model=call[0])
            check()
            if held:emit(held)
            return result.content,result.prompt_tokens,result.output_tokens,result.truncated,result.served_model
    except TimeoutError:raise ProviderError("upstream_timeout") from None
    except RelaySSEError as exc:raise ProviderError(exc.code) from None
