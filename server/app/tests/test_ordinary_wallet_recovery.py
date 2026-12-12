"""Opt-in, only local native HTTP, real FastAPI /runs, synthetic data and wallet."""
import json
import os
import socket
import ssl
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
import uvicorn
from sqlalchemy import select

from app.models import AIConversation, AIMessage
from app.models.ai import AIPlatformConnection, AIPlatformModel, AIWalletRun
from app.services.ai_wallet_admitted_stream import Binding
from test_ai_isolated_wallet import AI, ADMIN, balance, data, events, grant, upstream, wallet, wallet_database


@contextmanager
def serve(app):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0));sock.listen()
        srv=uvicorn.Server(uvicorn.Config(app,lifespan="off",access_log=False,log_level="error"))
        th=threading.Thread(target=srv.run,kwargs={"sockets":[sock]},daemon=True);th.start()
        try:yield "http://127.0.0.1:"+str(sock.getsockname()[1])
        finally:srv.should_exit=True;th.join(5)


@contextmanager
def proxy(origin,use):
    if not use:
        yield origin;return
    vite=(Path(__file__).resolve().parents[3]/"web/node_modules/vite/dist/node/index.js").as_uri()
    script="""const {createServer}=await import(process.argv[1]);const s=await createServer({configFile:false,cacheDir:process.argv[3],envFile:false,logLevel:'silent',server:{host:'127.0.0.1',port:0,watch:null,proxy:{'/api':{target:process.argv[2]}}}});await s.listen();console.log(s.httpServer.address().port);process.on('SIGTERM',async()=>{await s.close();process.exit(0)});"""
    with tempfile.TemporaryDirectory() as cache, subprocess.Popen(["node","--input-type=module","-e",script,vite,origin,cache],stdout=subprocess.PIPE,text=True) as p:
        try:yield "http://127.0.0.1:"+str(int(p.stdout.readline().strip()))
        finally:p.terminate();p.wait(6)


def admission(ident):
    from hashlib import sha256
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from app.services import ai_stream_admission as g
    _, model, mr, conn, cr, upstream_name = ident
    b=g.Binding(conn,cr,model,mr,upstream_name,"openai_compatible","same_stream_terminal_usage","TEST")
    now=int(time.time())
    o=g.Observation(b,"synthetic-meter-receipt",True,True,True,now-1,now+180)
    a=g.Approval(b,sha256(g._payload(o)).hexdigest(),"isolated-review",now,now+180)
    w,v=Ed25519PrivateKey.generate(),Ed25519PrivateKey.generate()
    return o,a,dict(witness=g.Authority(w.public_key().public_bytes_raw(),b,"observe"),
                    approver=g.Authority(v.public_key().public_bytes_raw(),b,"approve"),
                    witness_signature=w.sign(g._payload(o)),approval_signature=v.sign(g._payload(a)),
                    active={sha256(g._payload(a)).hexdigest()})


@pytest.mark.parametrize("case",["direct","proxy","cap","off","missing","mismatch","eof","cancel","resume","short","buffered","unobserved","missing-unobserved","revoked","slow-first"])
def test_synthetic_stream(wallet,upstream,case):
    if case in {"direct","proxy","cap"} and os.getenv("YANSHI_SYNTHETIC_LONG_STREAM")!="1":pytest.skip("local opt-in only")
    client,admin,member,_,uid,mid,sessions=wallet
    grant(wallet,5000)
    price=f"{ADMIN}/models/{mid}/user-credit-pricing"
    rates={"input_units_per_million":1000000,"output_units_per_million":1000000,"max_output":2000}
    v=data(client.put(price+"/draft",headers=admin,json=rates))["draft"]["version"]
    data(client.post(price+"/publish",headers=admin,json={"version":v}))
    with sessions() as db:
        m=db.get(AIPlatformModel,mid);c=db.get(AIPlatformConnection,m.connection_id)
        ident=(uid,mid,m.revision,c.id,c.revision,m.provider_model_id)
    name=ident[-1];seen=[];witness=threading.Event()
    def block(row):return b"data: "+json.dumps(row).encode()+b"\n\n"
    def choice(text="",reason=None):return block({"model":name,"choices":[{"index":0,"delta":{"content":text},"finish_reason":reason}]})
    def respond(self,req):
        assert req["model"]==name and req["stream"] is True
        seen.append(True)
        self.send_response(200);self.send_header("Content-Type","text/event-stream");self.end_headers()
        if case in {"buffered","slow-first"}:time.sleep(13 if case=="slow-first" else 1.2)
        count=17 if case=="cap" else 14
        for i in range(count):
            if i==1 and not witness.wait(8):return
            if i:time.sleep(5 if case in {"direct","proxy","cap"} else (.001 if case=="buffered" else .10))
            if case=="eof" and i==2:return
            if case=="mismatch":
                self.wfile.write(block({"model":"other","choices":[]}));return
            try:self.wfile.write(choice("word "*120));self.wfile.flush()
            except OSError:return
        try:
            self.wfile.write(choice(reason="stop")+(b"" if case in {"missing","missing-unobserved"} else block({"choices":[],"usage":{"prompt_tokens":10,"completion_tokens":1680}}))+b"data: [DONE]\n\n");self.wfile.flush()
        except OSError:pass
    upstream[2]["synthetic_stream"]=respond
    try:
        if case!="off":
            client.app.state.ordinary_wallet_admission=Binding(*ident,evidence=admission(ident),renew=True)
        q={"model_id":mid,"content":"neutral exercise"};q["quote_id"]=data(client.post(AI+"/quotes",headers=member,json=q))["quote_id"]
        headers={**member,"Idempotency-Key":"one"}
        with serve(client.app) as endpoint,proxy(endpoint,case=="proxy") as addr,httpx.Client(trust_env=False,timeout=85,verify=ssl.create_default_context()) as http:
            rows=[];times=[];leases=[];start=time.monotonic()
            if case in {"resume","unobserved","missing-unobserved"}:
                with http.stream("POST",addr+AI+"/runs",headers=headers,json=q) as first:
                    for line in first.iter_lines():
                        if line.startswith("id: "):
                            durable_cursor=line[4:]
                        if line.startswith("data: "):
                            previous=json.loads(line[6:])
                            if previous["type"]=="delta":
                                witness.set();break
                time.sleep(.2)
                if case in {"unobserved","missing-unobserved"}:
                    # This ordinary reader never reattaches while the producer runs.
                    for _ in range(60):
                        receipt=data(client.get(f"{AI}/runs/{previous['run_id']}/receipt",headers=member))
                        if receipt["state"]!="reserved": break
                        time.sleep(.1)
                    assert receipt["execution_status"]=="completed"
                    assert receipt["delivery_evidence"]=="server_sent_partial"
                    assert receipt["billing_status"]=="not_debited"
                    assert receipt["state"]==("succeeded" if case=="unobserved" else "failed")
                    assert receipt["reason"]==(None if case=="unobserved" else "usage_unverified")
                    assert receipt["usage_verification"]==("verified" if case=="unobserved" else "pending")
                    assert receipt["output_tokens"]==(1680 if case=="unobserved" else None)
                    with sessions() as db:
                        message_id = db.get(AIWalletRun, previous["run_id"]).message_id
                        conversation_id = db.get(AIMessage, message_id).conversation_id
                    history = data(client.get(f"{AI}/conversations/{conversation_id}", headers=member))
                    answer = next(m for m in history["messages"] if m["id"] == message_id)
                    assert answer["stream_outcome"] == {
                        key: receipt[key] for key in (
                            "execution_status", "delivery_evidence", "billing_status", "usage_verification"
                        )
                    }
                    assert answer["terminal_reason"] == receipt["reason"]
                    replay=events(client.post(AI+"/runs",headers=headers,json=q))
                    assert "".join(e["text"] for e in replay if e["type"]=="delta")=="word "*1680
                    assert replay[-1]["receipt"]==receipt and receipt["debited_units"]==0 and len(seen)==1
                    assert balance(wallet)["available"]==5000 and balance(wallet)["reserved"]==0
                    return
                headers={**headers,"Last-Event-ID":durable_cursor}
            with http.stream("POST",addr+AI+"/runs",headers=headers,json=q) as response:
                assert response.status_code==200
                for line in response.iter_lines():
                    if not line.startswith("data: "):continue
                    evt=json.loads(line[6:]);rows.append(evt)
                    assert evt["sequence"] == len(rows), "each subscription must start at 1 and increment by 1"
                    if evt["type"]=="delta":
                        if case=="revoked" and not witness.is_set():
                            client.app.state.ordinary_wallet_admission.evidence[2]["active"].clear()
                        if case=="cancel" and not witness.is_set():
                            cancel=client.post(f"{AI}/messages/{evt['message_id']}/cancel",headers=member,json={"run_id":evt["run_id"]}); assert data(cancel)["state"]=="canceled"
                        witness.set();times.append(time.monotonic()-start)
                        with sessions() as db:
                            # Settlement can commit between separate SELECTs. Compare the
                            # run lease and the conversation lock in one statement snapshot.
                            r, cv = db.execute(
                                select(AIWalletRun, AIConversation)
                                .select_from(AIWalletRun)
                                .join(AIMessage, AIMessage.id == AIWalletRun.message_id)
                                .join(AIConversation, AIConversation.id == AIMessage.conversation_id)
                                .where(AIWalletRun.id == evt["run_id"])
                            ).one()
                            if r.state=="reserved":
                                assert r.expires_at==cv.busy_until
                                leases.append((r.expires_at-r.dispatched_at).total_seconds())
            receipt=rows[-1]["receipt"];rid=receipt["run_id"]
            assert data(client.get(f"{AI}/runs/{rid}/receipt",headers=member))==receipt
            assert events(client.post(AI+"/runs",headers=headers,json=q))[-1]["receipt"]==receipt
            elapsed=time.monotonic()-start
            if case=="off":
                assert not seen and len(upstream[0])==1 and len(times)==1
            elif case in {"missing","mismatch","eof","cancel","revoked"}:
                assert len(seen)==1 and len(upstream[0])==1 and rows[-1]["type"]=="error"
                assert receipt["debited_units"]==0 and receipt["usage_verification"]=="pending"
                if case in {"eof","cancel"}:
                    assert receipt["execution_status"]==("incomplete" if case=="eof" else "unknown_after_cancel")
                    assert receipt["billing_status"]=="not_debited"
                assert receipt["reason"]=={"missing":"usage_unverified","mismatch":"model_unverified","eof":"provider_incomplete","cancel":"canceled","revoked":"usage_unverified"}[case]
                assert balance(wallet)["available"]==5000 and balance(wallet)["reserved"]==0
            elif case in {"resume","short","buffered","slow-first"}:
                assert len(seen)==1 and len(upstream[0])==1 and rows[-1]["type"]=="done"
                assert rows[-1]["reply"]=="word "*1680 and receipt["debited_units"]==1690
                assert balance(wallet)["available"]==3310 and balance(wallet)["reserved"]==0
                if case=="resume":
                    assert previous["text"]+"".join(x["text"] for x in rows if x["type"]=="delta")==rows[-1]["reply"]
                assert receipt["execution_status"]=="completed" and receipt["delivery_evidence"]=="server_sent_complete"
                assert receipt["billing_status"]=="settled" and receipt["usage_verification"]=="verified"
                if case=="slow-first": assert times[0]>=12 and len(times)>1
                ratio=times[0]/elapsed
                print(f"{case}: first={times[0]:.3f} total={elapsed:.3f} ratio={ratio:.3f} deltas={len(times)}")
            else:
                assert len(seen)==1 and len(upstream[0])==1 and min(leases)<=60 and 65<max(leases)<=75
                if case=="cap":
                    assert rows[-1]["type"]=="error" and receipt["debited_units"]==0 and 73<=elapsed<=82
                    assert balance(wallet)["available"]==5000
                else:
                    assert len(times)==14 and 64<=times[-1]<74 and rows[-1]["type"]=="done"
                    assert receipt["debited_units"]==1690 and balance(wallet)["available"]==3310
                    assert receipt["input_tokens"]==10 and receipt["output_tokens"]==1680
                assert balance(wallet)["reserved"]==0
                print(f"{case}: first={times[0]:.2f} last={times[-1]:.2f} elapsed={elapsed:.2f} leases={min(leases):.2f}..{max(leases):.2f} chunks={len(times)} dispatch=1 debit={receipt['debited_units']} state={receipt['state']}")
    finally:witness.set()
