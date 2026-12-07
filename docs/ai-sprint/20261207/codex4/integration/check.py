"""前后端联调检查：全部业务请求经 Vite 代理（27341），与浏览器同源路径一致。

用法：先启动 harness.py（后端 8000）与 `npx vite --port 27341`（前端），再执行本脚本；
      任一项失败则退出码为 1。结果写入 <输出目录>/integration-result.json。

证据标注：后端出站口被【合成上游】替换，真实供应商出站为 0，不代表真实供应商验收。
40920 门禁、授权、计量、钱包、SSE 传输均为真实产品代码。
"""
import json
import os
import re
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

REPO = next(p for p in Path(__file__).resolve().parents if (p / "web" / "src" / "api").is_dir() and (p / "server").is_dir())
WEB = REPO / "web"
OUT = Path(os.environ.get("YANSHI_INTEGRATION_OUT", REPO / "evidence"))
BASE = "http://127.0.0.1:27341"       # Vite 代理（浏览器同源路径）
HARNESS = "http://127.0.0.1:8000"     # 仅取 OpenAPI 路由表与合成上游调用记录
MODEL_ID = "00000000-0000-4000-8000-00000000c0de"
ADMIN = {"email": "admin@integration.test", "password": "Admin2028"}
UPSTREAM_KEY = "synthetic-upstream-key-" + uuid.uuid4().hex[:8]
results = []


def record(name, ok, detail):
    results.append({"name": name, "ok": bool(ok), "detail": str(detail)[:600]})
    print(f"[{'PASS' if ok else 'FAIL'}] {name} :: {str(detail)[:400]}", flush=True)
    return ok


def code_of(resp):
    try:
        return resp.json().get("code")
    except Exception:
        return None


def login(email, password):
    r = httpx.post(f"{BASE}/api/v1/auth/login", json={"email": email, "password": password}, timeout=30)
    record(f"登录 {email}", r.status_code == 200, f"HTTP {r.status_code}")
    return {"Authorization": "Bearer " + r.json()["data"]["access_token"]}


def sse(method, path, headers, body):
    """读取一条 SSE 流，返回 (状态码, 首字节耗时, 事件列表)。"""
    events, first_at = [], None
    started = time.time()
    with httpx.stream(method, BASE + path, headers=headers, json=body, timeout=180) as stream:
        status = stream.status_code
        if status != 200:
            return status, None, [{"raw": stream.read().decode("utf-8", "replace")[:400]}]
        for line in stream.iter_lines():
            if line.startswith("data:"):
                if first_at is None:
                    first_at = round(time.time() - started, 3)
                events.append(json.loads(line[5:].strip()))
    return status, first_at, events


def main():
    admin = login(**ADMIN)

    # ---------- A. 前端静态资源 ----------
    page = httpx.get(f"{BASE}/", timeout=30)
    record("前端页面 / 可访问", page.status_code == 200 and 'id="app"' in page.text, f"HTTP {page.status_code}")
    entry = httpx.get(f"{BASE}/src/main.js", timeout=30)
    record("前端入口模块 /src/main.js", entry.status_code == 200, f"HTTP {entry.status_code}")

    # ---------- B. 前后端接口契约 ----------
    spec = httpx.get(f"{HARNESS}/openapi.json", timeout=30).json()["paths"]
    routes = set(spec)
    norm = lambda p: re.sub(r"\{[^}]+\}", "{}", p.split("?")[0])  # noqa: E731
    backend = {norm(p) for p in routes}
    literals = set()
    for file in (WEB / "src" / "api").glob("*.js"):
        text = file.read_text(encoding="utf-8")
        text = re.sub(r"\b(connection|model)\((?:\$\{[^}]+\}|id|\w+)\)", r"/\1/{}", text)
        text = text.replace("${base}", "/admin/ai").replace("base + ", "'/admin/ai' + ")
        for match in re.finditer(r"(['\"`])((?:/admin/ai|/ai)/[^'\"`]*)\1", text):
            path = re.sub(r"\$\{[^}]+\}|\+ encodeURIComponent\(\w+\) \+", "{}", match.group(2))
            path = re.sub(r"\{\}/\{\}", "{}", path)
            literals.add(norm("/api/v1" + path))
    missing = sorted(p for p in literals if p not in backend)
    record(f"前后端接口契约：前端引用 {len(literals)} 个 AI 接口路径全部存在于后端",
           not missing, f"缺失={missing}" if missing else "全部匹配")

    # ---------- C. 门禁（配置模型之前，真实 40920 口径） ----------
    email = f"member-{uuid.uuid4().hex[:6]}@integration.test"
    r = httpx.post(f"{BASE}/api/v1/admin/members", headers=admin,
                   json={"email": email, "nickname": "联调成员", "password": "Member2028"}, timeout=30)
    record("管理员创建成员", r.status_code == 200, f"HTTP {r.status_code} {r.text[:120]}")
    member = login(email, "Member2028")
    members = httpx.get(f"{BASE}/api/v1/admin/members", headers=admin, timeout=30).json()["data"]
    uid = next(x["id"] for x in members if x["email"] == email)

    outbound_before = httpx.get(f"{HARNESS}/__harness/outbound", timeout=30).json()["count"]
    r = httpx.post(f"{BASE}/api/v1/ai/chat/stream", headers=member,
                   json={"scene": "general", "content": "应当被拦截"}, timeout=30)
    record("门禁：旧版 /ai/chat/stream 被 40920 拦截", r.status_code == 409 and code_of(r) == 40920,
           f"HTTP {r.status_code} code={code_of(r)}")
    r = httpx.put(f"{BASE}/api/v1/ai/key", headers=member, json={"provider": "deepseek", "api_key": "x"}, timeout=30)
    record("门禁：普通入口写入本人密钥被 40321 拦截", r.status_code == 403 and code_of(r) == 40321,
           f"HTTP {r.status_code} code={code_of(r)}")
    r = httpx.post(f"{BASE}/api/v1/ai/runs", headers={**member, "Idempotency-Key": "gate-1"},
                   json={"model_id": str(uuid.uuid4()), "scene": "general", "content": "未授权模型"}, timeout=30)
    record("门禁：未授权模型的 /ai/runs 被拒", r.status_code == 403 and code_of(r) == 40321,
           f"HTTP {r.status_code} code={code_of(r)}")
    catalog = httpx.get(f"{BASE}/api/v1/ai/catalog", headers=member, timeout=30).json()["data"]
    record("门禁：无可用模型时目录标记 blocked_code=40920", catalog.get("blocked_code") == 40920 and not catalog.get("chat_available"),
           f"chat_available={catalog.get('chat_available')} blocked_code={catalog.get('blocked_code')}")
    outbound_after = httpx.get(f"{HARNESS}/__harness/outbound", timeout=30).json()["count"]
    record("门禁拦截期间上游出站为 0", outbound_after == outbound_before, f"出站 {outbound_before} -> {outbound_after}")

    # ---------- D. 管理员：连接 / 连接检查(#138) / 模型 / 探测(#139) ----------
    r = httpx.post(f"{BASE}/api/v1/admin/ai/connections", headers=admin, json={
        "name": "合成上游", "protocol": "openai_compatible",
        # 文档保留域名：公网地址校验按真实 DNS 执行；出站口已被合成上游替换，不会向该域名发起任何请求。
        "base_url": "https://example.com/v1", "api_key": UPSTREAM_KEY, "enabled": True}, timeout=30)
    record("管理员创建供应商连接", r.status_code == 200, f"HTTP {r.status_code} {r.text[:200]}")
    connection_id = r.json()["data"]["id"]
    r = httpx.post(f"{BASE}/api/v1/admin/ai/connections/{connection_id}/test", headers=admin, timeout=60)
    body = r.json().get("data", {}) if r.status_code == 200 else {}
    record("#138 只读连接检查返回 reachable", r.status_code == 200 and body.get("status") == "reachable",
           f"HTTP {r.status_code} {json.dumps(body, ensure_ascii=False)}")
    listing = httpx.get(f"{BASE}/api/v1/admin/ai/connections", headers=admin, timeout=30)
    record("连接列表不回显密钥", listing.status_code == 200 and UPSTREAM_KEY not in listing.text,
           f"HTTP {listing.status_code}")

    seed = httpx.post(f"{HARNESS}/__harness/seed-model", json={"connection_id": connection_id}, timeout=30)
    record("按配置落库隔离验收模型", seed.status_code == 200 and seed.json()["model_id"] == MODEL_ID, seed.text[:160])

    # 默认未配置探测日限额：探测应被拒（探测会产生真实费用，默认关闭）
    r = httpx.post(f"{BASE}/api/v1/admin/ai/models/{MODEL_ID}/probe", headers=admin, json={"capability": "text"}, timeout=60)
    record("默认未配置探测日限额时探测被拒", r.status_code == 429 and code_of(r) == 42921,
           f"HTTP {r.status_code} code={code_of(r)} {r.text[:120]}")
    httpx.post(f"{HARNESS}/__harness/mode", json={"probe": True}, timeout=30)

    r = httpx.patch(f"{BASE}/api/v1/admin/ai/models/{MODEL_ID}", headers=admin, json={
        "capabilities": ["text"], "probe_max_cost_minor": 10,
        "supplier_rates": {"currency": "USD", "input_minor_per_million": 100000, "output_minor_per_million": 200000}}, timeout=30)
    record("管理员为模型配置能力与供应商费率", r.status_code == 200, f"HTTP {r.status_code} {r.text[:200]}")
    r = httpx.patch(f"{BASE}/api/v1/admin/ai/models/{MODEL_ID}", headers=admin, json={"status": "published"}, timeout=30)
    record("未通过文本探测前上架被拒", r.status_code == 409 and code_of(r) == 40921,
           f"HTTP {r.status_code} code={code_of(r)} {r.text[:120]}")

    r = httpx.post(f"{BASE}/api/v1/admin/ai/models/{MODEL_ID}/probe", headers=admin, json={"capability": "text"}, timeout=60)
    attempt = r.json().get("data", {}) if r.status_code == 200 else {}
    record("#139 能力探测成功", r.status_code == 200 and attempt.get("status") == "succeeded",
           f"HTTP {r.status_code} {json.dumps(attempt, ensure_ascii=False)[:240]}")
    overview = httpx.get(f"{BASE}/api/v1/admin/ai/overview", headers=admin, timeout=30).json()["data"]
    metrics = overview.get("probe_metrics") or {}
    record("#139 概览聚合到当日探测指标", metrics.get("requests", 0) >= 1 and metrics.get("by_status", {}).get("succeeded", 0) >= 1,
           f"probe_metrics={json.dumps(metrics, ensure_ascii=False)[:300]}")
    r = httpx.get(f"{BASE}/api/v1/admin/ai/overview", headers=member, timeout=30)
    record("普通成员访问管理接口被拒", r.status_code == 403, f"HTTP {r.status_code}")

    r = httpx.patch(f"{BASE}/api/v1/admin/ai/models/{MODEL_ID}", headers=admin, json={"status": "published"}, timeout=30)
    record("探测通过后管理员上架模型", r.status_code == 200 and r.json()["data"].get("status") == "published",
           f"HTTP {r.status_code} {r.text[:200]}")
    r = httpx.put(f"{BASE}/api/v1/admin/ai/models/{MODEL_ID}/grants/{uid}", headers=admin, json={"allowed": True}, timeout=30)
    record("管理员把模型授权给成员", r.status_code == 200, f"HTTP {r.status_code} {r.text[:160]}")

    # ---------- E. 成员：目录 → 报价 → 钱包流 → 收据 ----------
    catalog = httpx.get(f"{BASE}/api/v1/ai/catalog", headers=member, timeout=30).json()["data"]
    record("授权后目录可见模型且可对话", catalog.get("chat_available") is True and any(m.get("id") == MODEL_ID for m in catalog.get("models", [])),
           f"chat_available={catalog.get('chat_available')} models={len(catalog.get('models', []))}")

    content = "联调：请用一句话解释什么是极限"
    r = httpx.post(f"{BASE}/api/v1/ai/quotes", headers=member, json={"model_id": MODEL_ID, "scene": "general", "content": content}, timeout=30)
    quote = r.json().get("data", {}) if r.status_code == 200 else {}
    record("报价 /ai/quotes", r.status_code == 200 and bool(quote.get("id") or quote.get("quote_id")),
           f"HTTP {r.status_code} {json.dumps(quote, ensure_ascii=False)[:200]}")
    quote_id = quote.get("id") or quote.get("quote_id")

    # 先验证：钱包额度为 0 时运行被拒（不产生上游出站）
    before = httpx.get(f"{HARNESS}/__harness/outbound", timeout=30).json()["count"]
    r = httpx.post(f"{BASE}/api/v1/ai/runs", headers={**member, "Idempotency-Key": "broke-1"},
                   json={"model_id": MODEL_ID, "scene": "general", "content": content}, timeout=60)
    record("钱包额度为 0 时运行被拒且不出站", r.status_code in (402, 409)
           and httpx.get(f"{HARNESS}/__harness/outbound", timeout=30).json()["count"] == before,
           f"HTTP {r.status_code} code={code_of(r)}")

    r = httpx.post(f"{BASE}/api/v1/admin/ai/wallet/grants", headers=admin, json={
        "user_id": uid, "grant_key": "integration-fund-1", "units": 800, "scope": "general",
        "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=60)).isoformat()}, timeout=30)
    record("管理员发放钱包额度", r.status_code == 200, f"HTTP {r.status_code} {r.text[:160]}")
    wallet = httpx.get(f"{BASE}/api/v1/ai/wallet", headers=member, timeout=30).json()["data"]
    balance0 = wallet.get("available")
    record("成员钱包到账", balance0 == 800, f"wallet={json.dumps(wallet, ensure_ascii=False)}")

    status, first_at, events = sse("POST", "/api/v1/ai/runs", {**member, "Idempotency-Key": "run-1"},
                                  {"model_id": MODEL_ID, "scene": "general", "content": content, "quote_id": quote_id})
    kinds = [e.get("type") for e in events]
    done = next((e for e in events if e.get("type") == "done"), None)
    record("钱包流 /ai/runs 建连（经 Vite 代理）", status == 200, f"HTTP {status} events={kinds}")
    record("SSE 首帧及时到达（代理未缓冲）", first_at is not None and first_at < 5, f"首字节 {first_at}s")
    record("SSE 收到 status → delta → done", kinds[:1] == ["status"] and "delta" in kinds and done is not None, f"事件序列={kinds}")
    record("done 帧带回复与收据", bool(done and done.get("reply") and done.get("receipt")),
           f"reply={str(done.get('reply'))[:60] if done else None} receipt={json.dumps(done.get('receipt'), ensure_ascii=False)[:200] if done else None}")
    run_id = (events[0] or {}).get("run_id") if events else None
    message_id = (events[0] or {}).get("message_id") if events else None

    if run_id:
        r = httpx.get(f"{BASE}/api/v1/ai/runs/{run_id}/receipt", headers=member, timeout=30)
        receipt = r.json().get("data", {}) if r.status_code == 200 else {}
        record("收据 /ai/runs/{id}/receipt", r.status_code == 200 and receipt.get("state") == "succeeded",
               f"HTTP {r.status_code} {json.dumps(receipt, ensure_ascii=False)[:220]}")
    wallet = httpx.get(f"{BASE}/api/v1/ai/wallet", headers=member, timeout=30).json()["data"]
    balance1 = wallet.get("available")
    record("成功运行后钱包按用量扣减", isinstance(balance1, int) and 0 < balance0 - balance1 < 800,
           f"available {balance0} -> {balance1}")

    status2, _, events2 = sse("POST", "/api/v1/ai/runs", {**member, "Idempotency-Key": "run-1"},
                              {"model_id": MODEL_ID, "scene": "general", "content": content, "quote_id": quote_id})
    replay_id = (events2[0] or {}).get("run_id") if events2 else None
    wallet = httpx.get(f"{BASE}/api/v1/ai/wallet", headers=member, timeout=30).json()["data"]
    record("同一 Idempotency-Key 重放返回同一运行且不重复扣费",
           run_id is not None and replay_id == run_id and wallet.get("available") == balance1,
           f"run {run_id} -> {replay_id} available {balance1} -> {wallet.get('available')}")

    convs = httpx.get(f"{BASE}/api/v1/ai/conversations", headers=member, timeout=30)
    conv_list = convs.json()["data"] if convs.status_code == 200 else []
    record("会话列表 /ai/conversations 含本次会话", convs.status_code == 200 and len(conv_list) >= 1,
           f"HTTP {convs.status_code} 会话数={len(conv_list)}")
    if conv_list:
        cid = conv_list[0]["id"]
        hist = httpx.get(f"{BASE}/api/v1/ai/conversations/{cid}", headers=member, timeout=30)
        record("会话详情 /ai/conversations/{id}", hist.status_code == 200, f"HTTP {hist.status_code} {hist.text[:160]}")

    # ---------- F. 取消闭环（合成上游延迟 5 秒，流保持打开时发取消） ----------
    httpx.post(f"{HARNESS}/__harness/mode", json={"slow": 5}, timeout=30)
    started = time.time()
    with httpx.stream("POST", f"{BASE}/api/v1/ai/runs", headers={**member, "Idempotency-Key": "run-cancel"},
                      json={"model_id": MODEL_ID, "scene": "general", "content": "联调：这条将被停止"}, timeout=180) as stream:
        lines = stream.iter_lines()
        first_event = next((json.loads(line[5:].strip()) for line in lines if line.startswith("data:")), None)
        first3 = round(time.time() - started, 3)
        record("延迟上游下首帧仍即时到达", stream.status_code == 200 and first3 < 3, f"HTTP {stream.status_code} 首字节 {first3}s")
        run3 = (first_event or {}).get("run_id")
        mid3 = (first_event or {}).get("message_id")
        if run3 and mid3:
            c1 = httpx.post(f"{BASE}/api/v1/ai/messages/{mid3}/cancel", headers=member, json={"run_id": run3}, timeout=30)
            c2 = httpx.post(f"{BASE}/api/v1/ai/messages/{mid3}/cancel", headers=member, json={"run_id": run3}, timeout=30)
            s1, s2 = (c1.json().get("data") or {}).get("state"), (c2.json().get("data") or {}).get("state")
            record("流打开期间取消 /ai/messages/{id}/cancel", c1.status_code == 200 and s1 == "canceled",
                   f"HTTP {c1.status_code} {c1.text[:160]}")
            record("取消幂等（第二次返回同一终态）", c2.status_code == 200 and s2 == "canceled",
                   f"HTTP {c2.status_code} {c2.text[:160]}")
            tail = [json.loads(line[5:].strip()) for line in lines if line.startswith("data:")]
            last = tail[-1] if tail else {}
            record("流以取消终态收尾", last.get("type") == "error" and last.get("state") == "canceled",
                   f"尾帧={json.dumps(last, ensure_ascii=False)[:200]}")
        else:
            record("取消闭环（缺少 run_id/message_id）", False, f"首帧={first_event}")
    time.sleep(7)  # 等待被取消的合成上游线程返回，核对不会被迟到扣费
    if run3 and mid3:
        wallet = httpx.get(f"{BASE}/api/v1/ai/wallet", headers=member, timeout=30).json()["data"]
        record("取消后预占额度释放且无迟到扣费", wallet.get("available") == balance1 and wallet.get("reserved") == 0,
               f"available {balance1} -> {wallet.get('available')} reserved={wallet.get('reserved')}")
        r = httpx.get(f"{BASE}/api/v1/ai/runs/{run3}/receipt", headers=member, timeout=30)
        record("被取消运行的收据状态为 canceled", r.status_code == 200 and r.json()["data"].get("state") == "canceled",
               f"HTTP {r.status_code} {r.text[:160]}")
        hist = httpx.get(f"{BASE}/api/v1/ai/conversations", headers=member, timeout=30).json()["data"]
        record("取消后刷新会话列表仍正常", isinstance(hist, list), f"会话数={len(hist)}")
        r = httpx.get(f"{BASE}/api/v1/admin/ai/wallet/reconciliation/runs/{run3}", headers=admin, timeout=30)
        record("管理员对账可查到该运行", r.status_code == 200, f"HTTP {r.status_code} {r.text[:160]}")
        follow = httpx.post(f"{BASE}/api/v1/ai/runs", headers={**member, "Idempotency-Key": "run-after-cancel"},
                            json={"model_id": MODEL_ID, "scene": "general", "content": "联调：停止后继续提问",
                                  "conversation_id": (first_event or {}).get("conversation_id")}, timeout=60)
        record("取消后可在同一会话立即继续对话", follow.status_code in (200, 402),
               f"HTTP {follow.status_code} {'' if follow.status_code == 200 else follow.text[:160]}")
    httpx.post(f"{HARNESS}/__harness/mode", json={"slow": 0}, timeout=30)

    # ---------- G. 免费额度模式 ----------
    httpx.post(f"{HARNESS}/__harness/mode", json={"free": True}, timeout=30)
    wallet = httpx.get(f"{BASE}/api/v1/ai/wallet", headers=member, timeout=30).json()["data"]
    r = httpx.post(f"{BASE}/api/v1/ai/runs", headers={**member, "Idempotency-Key": "free-unconfigured"},
                   json={"model_id": MODEL_ID, "scene": "general", "content": "联调：未配置免费策略"}, timeout=60)
    record("未配置免费策略时免费运行被拒", r.status_code == 409 and code_of(r) == 40925,
           f"HTTP {r.status_code} code={code_of(r)} {r.text[:120]}")
    budget = {"currency": "USD", "daily_minor": 50, "warning_percent": 80}
    for scope, target, body in (("platform", "default", budget), ("providers", connection_id, budget),
                                ("models", MODEL_ID, {**budget, "max_request_minor": 5})):
        r = httpx.put(f"{BASE}/api/v1/admin/ai/free-ai/policies/{scope}/{target}", headers=admin, json=body, timeout=30)
        record(f"管理员配置免费预算策略：{scope}", r.status_code == 200, f"HTTP {r.status_code} {r.text[:160]}")
    r = httpx.put(f"{BASE}/api/v1/admin/ai/free-ai/policies/users/{uid}", headers=admin, json={"daily_tokens": 1000}, timeout=30)
    record("管理员配置成员免费 Token 额度", r.status_code == 200, f"HTTP {r.status_code} {r.text[:160]}")

    status4, _, events4 = sse("POST", "/api/v1/ai/runs", {**member, "Idempotency-Key": "run-free"},
                              {"model_id": MODEL_ID, "scene": "general", "content": "联调：免费额度模式"})
    done4 = next((e for e in events4 if e.get("type") == "done"), None)
    wallet4 = httpx.get(f"{BASE}/api/v1/ai/wallet", headers=member, timeout=30).json()["data"]
    record("免费额度模式下运行成功且不扣钱包", status4 == 200 and bool(done4) and wallet4.get("available") == wallet.get("available"),
           f"HTTP {status4} events={json.dumps(events4, ensure_ascii=False)[:300]} available {wallet.get('available')} -> {wallet4.get('available')}")
    r = httpx.get(f"{BASE}/api/v1/admin/ai/free-ai/usage/users/{uid}", headers=admin, timeout=30)
    free_usage = r.json().get("data", {}) if r.status_code == 200 else {}
    record("管理员可查成员免费额度用量", r.status_code == 200 and free_usage.get("requests", 0) >= 1,
           f"HTTP {r.status_code} requests={free_usage.get('requests')}")
    usage1 = httpx.get(f"{BASE}/api/v1/ai/usage", headers=member, timeout=30)
    record("成员用量 /ai/usage 可访问", usage1.status_code == 200,
           f"HTTP {usage1.status_code} 口径说明：requests/remaining 为旧版每日计数（旧入口已被 40920 拦截，恒为 0/5），"
           f"不含隔离钱包与免费运行；免费用量以管理端 free-ai/usage 为准（已登记为待产品确认项）")
    httpx.post(f"{HARNESS}/__harness/mode", json={"free": False}, timeout=30)

    # ---------- H. 管理后台其余面板接口 ----------
    for path in ("/api/v1/admin/ai/models", "/api/v1/admin/ai/usage", "/api/v1/admin/ai/logs",
                 f"/api/v1/admin/ai/wallet/reconciliation?user_id={uid}&limit=20", "/api/v1/admin/ai/audit"):
        r = httpx.get(f"{BASE}{path}", headers=admin, timeout=30)
        record(f"后台面板接口 {path.split('/api/v1')[-1].split('?')[0]}", r.status_code == 200,
               f"HTTP {r.status_code} {'' if r.status_code == 200 else r.text[:200]}")

    outbound = httpx.get(f"{HARNESS}/__harness/outbound", timeout=30).json()
    paths = {}
    for item in outbound["items"]:
        paths[f"{item['method']} {item['path']}"] = paths.get(f"{item['method']} {item['path']}", 0) + 1
    record("合成上游调用记录（非真实供应商）", True, f"count={outbound['count']} {paths}")

    passed = sum(1 for x in results if x["ok"])
    print(f"\n==== 联调汇总：{passed}/{len(results)} 通过 ====", flush=True)
    out = OUT / "integration-result.json"
    out.write_text(json.dumps({"passed": passed, "total": len(results), "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
