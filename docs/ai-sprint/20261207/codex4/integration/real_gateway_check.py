"""真实供应商经研时后端的验收（真实出站，会产生少量真实费用）。

流程：创建连接 → 连接列表不回显密钥 → #138 连接检查 → 供应商模型列表 → #139 文本探测与概览指标
→ 上架与授权 → 报价 → /ai/runs 真实流式运行 → 收据与钱包扣减 → 最后验证发现模型。

用法：先启动 real_harness.py，再执行 SUPPLIER=<名称> python real_gateway_check.py
可选环境变量：YANSHI_REAL_PREFER（候选模型优先顺序）、YANSHI_REAL_PROMPT（运行消息）。
密钥从仓库之外的私有文件读取（YANSHI_SUPPLIERS_FILE 指定），仅用于经管理接口创建连接；
本脚本的输出与结果文件不含密钥。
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

NAME = os.environ["SUPPLIER"]
REPO = next(p for p in Path(__file__).resolve().parents if (p / "server" / "app" / "main.py").exists())
_FILE = os.environ.get("YANSHI_SUPPLIERS_FILE") or ""
if not Path(_FILE).is_file():
    sys.exit("请用环境变量 YANSHI_SUPPLIERS_FILE 指定仓库之外的供应商配置文件")
SUPPLIERS = json.loads(Path(_FILE).read_text(encoding="utf-8"))
CFG = SUPPLIERS[NAME]
BASE = "http://127.0.0.1:" + os.environ.get("YANSHI_REAL_PORT", "8000")
MODEL_ID = os.environ.get("YANSHI_REAL_MODEL_ID", "00000000-0000-4000-8000-00000000c0de")
PROMPT = os.environ.get("YANSHI_REAL_PROMPT") or "请用一句话介绍你自己"
OUT = Path(os.environ.get("YANSHI_INTEGRATION_OUT", REPO / "evidence"))
OUT.mkdir(parents=True, exist_ok=True)
SKIP = re.compile(r"embed|rerank|whisper|tts|audio|image|dall|moderation|realtime|ocr|asr|speech|video|search|batch|finetune", re.I)
PREFER = re.compile(os.environ.get("YANSHI_REAL_PREFER") or (r"deepseek|qwen|hunyuan|glm|telechat|gpt-4o-mini|gpt-4\.1-mini|lite|flash|turbo"), re.I)
results = []


def record(ok, name, detail):
    results.append({"name": name, "ok": bool(ok), "detail": str(detail)[:500]})
    print(f"[{'PASS' if ok else 'FAIL'}] {name} :: {str(detail)[:360]}", flush=True)


def code_of(resp):
    try:
        return resp.json().get("code")
    except Exception:
        return None


def login(email, password):
    r = httpx.post(f"{BASE}/api/v1/auth/login", json={"email": email, "password": password}, timeout=30)
    return {"Authorization": "Bearer " + r.json()["data"]["access_token"]}


def main():
    admin = login("admin@integration.test", "Admin2028")
    email = f"member-{uuid.uuid4().hex[:6]}@real.test"
    httpx.post(f"{BASE}/api/v1/admin/members", headers=admin,
               json={"email": email, "nickname": "真实供应商验收", "password": "Member2028"}, timeout=30)
    member = login(email, "Member2028")
    members = httpx.get(f"{BASE}/api/v1/admin/members", headers=admin, timeout=30).json()["data"]
    uid = next(x["id"] for x in members if x["email"] == email)

    r = httpx.post(f"{BASE}/api/v1/admin/ai/connections", headers=admin, json={
        "name": CFG["label"], "protocol": "openai_compatible",
        "base_url": CFG["base_url"], "api_key": CFG["api_key"], "enabled": True}, timeout=30)
    record(r.status_code == 200, "创建供应商连接", f"HTTP {r.status_code} {r.text[:150]}")
    connection_id = r.json()["data"]["id"]
    leak = httpx.get(f"{BASE}/api/v1/admin/ai/connections", headers=admin, timeout=30)
    record(leak.status_code == 200 and CFG["api_key"] not in leak.text, "连接列表不回显密钥", f"HTTP {leak.status_code}")

    started = time.time()
    r = httpx.post(f"{BASE}/api/v1/admin/ai/connections/{connection_id}/test", headers=admin, timeout=120)
    body = r.json().get("data") or {}
    record(r.status_code == 200 and body.get("status") == "reachable", "#138 真实连接检查",
           f"HTTP {r.status_code} {round((time.time() - started) * 1000)}ms {json.dumps(body, ensure_ascii=False)}")

    # 候选模型名直接取自供应商模型列表（与研时"发现模型"读取的是同一接口）。
    # "发现模型"会先把全部模型登记为草稿并占用模型名，因此放到流程最后验证。
    listed, attempts = None, []
    for attempt_no in range(4):
        listed = httpx.get(CFG["base_url"].rstrip("/") + "/models",
                           headers={"Authorization": "Bearer " + CFG["api_key"]}, timeout=60)
        attempts.append(listed.status_code)
        if listed.status_code == 200:
            break
        time.sleep(4)
    ids = [item.get("id") for item in (listed.json().get("data") or [])] if listed.status_code == 200 else []
    record(listed.status_code == 200 and bool(ids), "供应商模型列表", f"HTTP {listed.status_code} 尝试={attempts} 数量={len(ids)} 样例={ids[:6]}")

    chat = [i for i in ids if i and not SKIP.search(i)]
    chat.sort(key=lambda i: (0 if PREFER.search(i) else 1, len(i)))
    rates = {"capabilities": ["text"], "probe_max_cost_minor": 10,
             "supplier_rates": {"currency": "USD", "input_minor_per_million": 100000, "output_minor_per_million": 200000}}
    httpx.patch(f"{BASE}/api/v1/admin/ai/models/{MODEL_ID}", headers=admin, json=rates, timeout=30)
    chosen, probes = None, []
    for candidate in chat[:8]:
        seeded = httpx.post(f"{BASE}/__harness/seed-model", json={"connection_id": connection_id, "provider_model_id": candidate}, timeout=30)
        patched = httpx.patch(f"{BASE}/api/v1/admin/ai/models/{MODEL_ID}", headers=admin, json=rates, timeout=30)
        if seeded.status_code != 200 or patched.status_code != 200:
            record(False, "验收模型落库与费率配置", f"seed HTTP {seeded.status_code} patch HTTP {patched.status_code} {patched.text[:150]}")
            break
        started = time.time()
        r = httpx.post(f"{BASE}/api/v1/admin/ai/models/{MODEL_ID}/probe", headers=admin, json={"capability": "text"}, timeout=180)
        attempt = (r.json().get("data") or {}) if r.status_code == 200 else {"http": r.status_code, "code": code_of(r)}
        probes.append({"model": candidate, "status": attempt.get("status"), "error": attempt.get("error"),
                       "served_model": attempt.get("served_model"),
                       "ms": round((time.time() - started) * 1000),
                       "input_tokens": attempt.get("input_tokens"), "output_tokens": attempt.get("output_tokens")})
        print(f"       探测 {candidate} HTTP {r.status_code} {probes[-1]['ms']}ms status={attempt.get('status')} "
              f"error={attempt.get('error')} 上游返回的模型={attempt.get('served_model')} "
              f"tokens={attempt.get('input_tokens')}/{attempt.get('output_tokens')}", flush=True)
        if attempt.get("status") == "succeeded":
            chosen = candidate
            break
    record(chosen is not None, "#139 文本能力探测通过",
           f"通过={chosen} 共探测={len(probes)} 结果={[(p['model'], p['status'], p['served_model']) for p in probes]}")
    overview = httpx.get(f"{BASE}/api/v1/admin/ai/overview", headers=admin, timeout=30).json()["data"]
    metrics = overview.get("probe_metrics") or {}
    record(metrics.get("requests", 0) >= 1 and metrics.get("by_status", {}).get("succeeded", 0) >= 1,
           "#139 概览聚合真实探测指标", f"{json.dumps(metrics, ensure_ascii=False)[:300]}")
    if chosen is None:
        return

    httpx.patch(f"{BASE}/api/v1/admin/ai/models/{MODEL_ID}", headers=admin, json={"status": "published"}, timeout=30)
    httpx.put(f"{BASE}/api/v1/admin/ai/models/{MODEL_ID}/grants/{uid}", headers=admin, json={"allowed": True}, timeout=30)
    httpx.post(f"{BASE}/api/v1/admin/ai/wallet/grants", headers=admin, json={
        "user_id": uid, "grant_key": "real-fund-1", "units": 800, "scope": "general",
        "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=60)).isoformat()}, timeout=30)
    catalog = httpx.get(f"{BASE}/api/v1/ai/catalog", headers=member, timeout=30).json()["data"]
    record(catalog.get("chat_available") is True, "成员目录可见真实模型", f"chat_available={catalog.get('chat_available')}")

    print(f"       运行消息字节数={len(PROMPT.encode())}（研时报价输入上限=字节数+128）", flush=True)
    r = httpx.post(f"{BASE}/api/v1/ai/quotes", headers=member, timeout=30,
                   json={"model_id": MODEL_ID, "scene": "general", "content": PROMPT})
    record(r.status_code == 200, "报价", f"HTTP {r.status_code} {r.text[:150]}")
    started, events, first_at = time.time(), [], None
    with httpx.stream("POST", f"{BASE}/api/v1/ai/runs", headers={**member, "Idempotency-Key": "real-run-1"}, timeout=240,
                      json={"model_id": MODEL_ID, "scene": "general", "content": PROMPT,
                            "quote_id": r.json().get("data", {}).get("quote_id")}) as stream:
        status = stream.status_code
        if status == 200:
            for line in stream.iter_lines():
                if line.startswith("data:"):
                    first_at = first_at or round(time.time() - started, 3)
                    events.append(json.loads(line[5:].strip()))
        else:
            events.append({"raw": stream.read().decode("utf-8", "replace")[:300]})
    kinds = [e.get("type") for e in events]
    done = next((e for e in events if e.get("type") == "done"), None)
    total = round((time.time() - started) * 1000)
    record(status == 200 and kinds == ["status", "delta", "done"], "真实供应商钱包流运行",
           f"模型={chosen} HTTP {status} 首帧={first_at}s 总耗时={total}ms 事件={kinds} "
           f"尾帧={json.dumps(events[-1] if events else None, ensure_ascii=False)[:260]}")
    if done:
        reply = str(done.get("reply"))[:80]
        record(bool(reply), "真实回复内容非空", f"reply={reply!r}")
    run_id = events[0].get("run_id") if events else None
    if run_id:
        receipt = httpx.get(f"{BASE}/api/v1/ai/runs/{run_id}/receipt", headers=member, timeout=30).json()["data"]
        record(receipt.get("state") == "succeeded", "真实运行收据", f"{json.dumps(receipt, ensure_ascii=False)[:300]}")
        # 研时记录上游在回复中给出的模型名；它与请求的模型不同时也照常使用。
        record("served_model" in receipt, "收据记录上游返回的模型",
               f"请求={chosen} 上游返回={receipt.get('served_model')}")
        if receipt.get("state") != "succeeded":
            # 失败的运行必须不扣额度：收据扣减为 0，钱包保持发放的 800 单位且无预占。
            after = httpx.get(f"{BASE}/api/v1/ai/wallet", headers=member, timeout=30).json()["data"]
            record(receipt.get("debited_units") == 0 and after.get("available") == 800 and after.get("reserved") == 0,
                   "失败运行不扣额度", f"reason={receipt.get('reason')} debited={receipt.get('debited_units')} wallet={json.dumps(after, ensure_ascii=False)}")
    wallet = httpx.get(f"{BASE}/api/v1/ai/wallet", headers=member, timeout=30).json()["data"]
    record(wallet.get("available", 800) < 800 and wallet.get("reserved") == 0, "真实用量扣减钱包", f"wallet={json.dumps(wallet, ensure_ascii=False)}")

    # 最后验证"发现模型"：应复用已登记的验收模型，并登记其余模型，重复执行不产生重复记录。
    r = httpx.post(f"{BASE}/api/v1/admin/ai/connections/{connection_id}/discover", headers=admin, timeout=180)
    found = r.json().get("data", {}).get("items", []) if r.status_code == 200 else []
    found_ids = {item.get("id") for item in found}
    total = httpx.get(f"{BASE}/api/v1/admin/ai/models", headers=admin, timeout=30).json()["data"]
    model_rows = total.get("items") if isinstance(total, dict) else total
    record(r.status_code == 200 and MODEL_ID in found_ids and len(model_rows) == len(ids),
           "发现模型（复用验收模型、登记其余模型）",
           f"HTTP {r.status_code} 发现={len(found)} 登记总数={len(model_rows)} 供应商列表={len(ids)}")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # 记录异常但不输出任何密钥
        record(False, "执行异常", f"{type(error).__name__}: {str(error)[:200]}")
    passed = sum(1 for x in results if x["ok"])
    print(f"\n==== {CFG['label']} 汇总：{passed}/{len(results)} 通过 ====", flush=True)
    (OUT / f"real-gateway-{NAME}.json").write_text(
        json.dumps({"supplier": NAME, "label": CFG["label"], "base_url": CFG["base_url"],
                    "passed": passed, "total": len(results), "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    sys.exit(0 if passed == len(results) else 1)
