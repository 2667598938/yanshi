"""真实供应商联调启动脚本：不替换任何网络出口，出站请求真实发往供应商。

密钥不写在本文件中：由联调脚本从仓库之外的私有文件读取后，经管理接口创建连接（服务端加密落库）。
仅监听 127.0.0.1；数据库、上传与邮件目录均为本地联调专用。
"""
import os
import sys
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / "server" / "app" / "main.py").exists())
SERVER = REPO / "server"
OUT = Path(os.environ.get("YANSHI_INTEGRATION_OUT", REPO / "evidence"))
TAG = os.environ.get("YANSHI_REAL_TAG", "real")
OUT.mkdir(parents=True, exist_ok=True)
# Every run starts from an empty ledger. The per-supplier database stores the connection
# credential and stays on the execution machine; it is never committed.
(OUT / f"{TAG}.sqlite").unlink(missing_ok=True)
sys.path.insert(0, str(SERVER))
os.chdir(SERVER)

MODEL_ID = os.environ.get("YANSHI_REAL_MODEL_ID", "00000000-0000-4000-8000-00000000c0de")
os.environ.update({
    "ENVIRONMENT": "test",
    "DATABASE_URL": "sqlite:///" + (OUT / f"{TAG}.sqlite").as_posix(),
    "ADMIN_EMAIL": "admin@integration.test",
    "ADMIN_PASSWORD": "Admin2028",
    "REGISTRATION_OPEN": "true",
    "AI_ISOLATED_WALLET_ENABLED": "true",
    "AI_ISOLATED_WALLET_MODEL_ID": MODEL_ID,
    "AI_ISOLATED_FREE_ENABLED": "false",
    "VOLC_API_KEY": "",
    "AI_FREE_DAILY_LIMIT": "5",
    "IMAGE_DIRECTORY": str(OUT / f"{TAG}-uploads"),
    "MAIL_DIRECTORY": str(OUT / f"{TAG}-mail"),
    "AUTH_EMAIL_DOMAINS": "",
    "AUTH_PASSWORD_ONLY": "false",
    "JWT_SECRET": "integration-only-signing-secret-32-bytes",
    "AI_KEY_ENC_SECRET": "integration-only-ai-encryption-secret-32-bytes",
    # 探测日限额：仅本地联调实例启用，量很小（每个候选模型一次 32 输出额度的探测）。
    "AI_PROBE_DAILY_LIMIT": "20",
    "AI_PROBE_DAILY_BUDGET_MINOR": "1000",
    "AI_PROBE_CURRENCY": "USD",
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

print(f"[real-harness] tag={TAG} model_id={MODEL_ID} outbound=real", flush=True)


@app.post("/__harness/seed-model")
def seed_model(body: dict):
    """按配置的隔离验收模型 id 落库，并可在候选模型之间切换 provider_model_id。"""
    from app.models.ai import AIPlatformModel

    with app.state.session_factory() as db:
        row = db.get(AIPlatformModel, MODEL_ID)
        if row is None:
            db.add(AIPlatformModel(
                id=MODEL_ID, connection_id=body["connection_id"], provider_model_id=body["provider_model_id"],
                name="Real supplier acceptance", capabilities=["text"], verified_capabilities=[],
                status="draft", access="restricted",
            ))
        else:
            row.provider_model_id = body["provider_model_id"]
            row.verified_capabilities = []
        db.commit()
    return {"model_id": MODEL_ID}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("YANSHI_REAL_PORT", "8000")), log_level="warning")
