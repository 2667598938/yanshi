"""联调启动脚本（合成上游 + 真实门禁，仅用于前后端联调，不属于产品代码）。

用法：在仓库任意位置执行 `python docs/ai-sprint/20261207/codex4/integration/harness.py`，
      后端监听 127.0.0.1:8000；输出目录可用环境变量 YANSHI_INTEGRATION_OUT 指定（默认 <仓库>/evidence）。

证据标注：
- 本脚本只在最底层替换网络出口 `ai_providers.request_json`（合成上游），
  路由、授权、计量、钱包、门禁、SSE 传输等产品代码全部照常执行。
- 40920 门禁保持真实：未放开 `require_user_settlement`，旧版入口应被拦截。
- 公网地址校验按真实 DNS 执行；出站口已被替换，不会向任何供应商发起请求，
  因此本脚本的真实供应商出站为 0，不代表真实供应商验收。
"""
import json
import os
import sys
import time
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / "server" / "app" / "main.py").exists())
SERVER = REPO / "server"
OUT = Path(os.environ.get("YANSHI_INTEGRATION_OUT", REPO / "evidence"))
OUT.mkdir(parents=True, exist_ok=True)
# Every run starts from an empty ledger: a model left verified by an earlier run would
# let "publishing before a passed probe" succeed and silently invalidate that check.
(OUT / "integration.sqlite").unlink(missing_ok=True)
sys.path.insert(0, str(SERVER))
os.chdir(SERVER)

MODEL_ID = "00000000-0000-4000-8000-00000000c0de"
os.environ.update({
    "ENVIRONMENT": "test",
    "DATABASE_URL": "sqlite:///" + (OUT / "integration.sqlite").as_posix(),
    "ADMIN_EMAIL": "admin@integration.test",
    "ADMIN_PASSWORD": "Admin2028",
    "REGISTRATION_OPEN": "true",
    "AI_ISOLATED_WALLET_ENABLED": "true",
    "AI_ISOLATED_WALLET_MODEL_ID": MODEL_ID,
    "AI_ISOLATED_FREE_ENABLED": "false",
    "VOLC_API_KEY": "",
    "AI_FREE_DAILY_LIMIT": "5",
    "IMAGE_DIRECTORY": str(OUT / "uploads"),
    "MAIL_DIRECTORY": str(OUT / "mail"),
    "AUTH_EMAIL_DOMAINS": "",
    "AUTH_PASSWORD_ONLY": "false",
    "JWT_SECRET": "integration-only-signing-secret-32-bytes",
    "AI_KEY_ENC_SECRET": "integration-only-ai-encryption-secret-32-bytes",
})

from app import database  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.seed import seed  # noqa: E402

settings = Settings()
app = create_app(settings)
database.Base.metadata.create_all(bind=app.state.engine)
with app.state.session_factory() as db:
    seed(db, settings, echo=lambda *a: None)

print(f"[harness] environment={settings.environment} "
      f"isolated_wallet_ready={settings.ai_isolated_wallet_ready} "
      f"isolated_free={settings.ai_isolated_free_enabled} "
      f"wallet_model_id={settings.ai_isolated_wallet_model_id}", flush=True)

# ---- 合成上游（证据标注：非真实供应商） ----
import app.services.ai_providers as providers  # noqa: E402
from app.models.ai import AIPlatformModel  # noqa: E402

STATE = {"slow": 0.0, "outbound": []}


def synthetic_request_json(base_url, method, suffix, headers, payload=None, *, timeout=30,
                           proxy_url="", on_request_id=None):
    index = len(STATE["outbound"]) + 1
    request_id = f"synthetic-req-{index}"
    STATE["outbound"].append({"method": method, "path": suffix, "at": round(time.time(), 3)})
    if on_request_id is not None:
        on_request_id(request_id)
    if method == "GET" and suffix.startswith("/models"):
        return {"data": [{"id": "synthetic-chat"}, {"id": "synthetic-vision"}], "has_more": False}, request_id
    if method == "POST" and suffix == "/chat/completions":
        if STATE["slow"]:
            time.sleep(STATE["slow"])
        body = payload or {}
        if body.get("tools"):
            message = {"content": None, "tool_calls": [{"id": "call_1", "type": "function", "function": {
                "name": "record_probe", "arguments": json.dumps({"result": "verified"})}}]}
        else:
            text = "OK" if body.get("max_tokens") == 32 else "【合成上游】这是前后端联调的回复内容。"
            message = {"content": text}
        return {"choices": [{"message": message, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 6}}, request_id
    raise providers.ProviderError("upstream_http_error")


providers.request_json = synthetic_request_json


@app.post("/__harness/seed-model")
def seed_model(body: dict):
    """按配置的隔离验收模型 id 落库（与隔离钱包测试的夹具做法一致）。"""
    with app.state.session_factory() as db:
        if db.get(AIPlatformModel, MODEL_ID) is None:
            db.add(AIPlatformModel(
                id=MODEL_ID, connection_id=body["connection_id"], provider_model_id="synthetic-chat",
                name="Integration synthetic", capabilities=["text"], verified_capabilities=[],
                status="draft", access="restricted",
            ))
            db.commit()
    return {"model_id": MODEL_ID}


@app.post("/__harness/mode")
def set_mode(body: dict):
    """联调专用：切换免费额度模式 / 合成上游延迟。"""
    if "free" in body:
        app.state.settings.ai_isolated_free_enabled = bool(body["free"])
    if "slow" in body:
        STATE["slow"] = float(body["slow"])
    if "probe" in body:
        # 探测日限额是部署配置（默认全为 0 即关闭）；联调时显式开启以走通 #139。
        on = bool(body["probe"])
        app.state.settings.ai_probe_daily_limit = 20 if on else 0
        app.state.settings.ai_probe_daily_budget_minor = 1000 if on else 0
        app.state.settings.ai_probe_currency = "USD" if on else ""
    return {"free": app.state.settings.ai_isolated_free_enabled, "slow": STATE["slow"],
            "probe": {"daily_limit": app.state.settings.ai_probe_daily_limit,
                      "daily_budget_minor": app.state.settings.ai_probe_daily_budget_minor,
                      "currency": app.state.settings.ai_probe_currency}}


@app.get("/__harness/outbound")
def outbound():
    return {"count": len(STATE["outbound"]), "items": STATE["outbound"]}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
