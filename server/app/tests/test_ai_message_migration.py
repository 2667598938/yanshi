"""升级保留旧回执、钱包引用和删除后的消息编号上界。"""

from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import text

from alembic import command
from app.config import Settings
from app.database import make_database
from app.infra.services.backup import create_backup, verify_and_restore
from app.models import AIConversation, AIMessage, AITaskImport, LearningOperation, User
from app.models.ai import AIPlatformConnection, AIPlatformModel, AIWalletRun
from app.time import utcnow


@pytest.mark.parametrize("legacy", [False, True])
def test_upgrade_retains_message_ids_and_receipts(tmp_path, monkeypatch, legacy):
    server = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + (tmp_path / "before.sqlite").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(server / "alembic.ini"))
    config.set_main_option("script_location", str(server / "alembic"))
    command.upgrade(config, "ea2c9bd047d1")
    engine, sessions = make_database(url)
    with sessions.begin() as db:
        db.add(User(id=1, email="fixture@test.invalid", password_hash="unused", nickname="验收"))
        db.add(
            AIPlatformConnection(
                id="c",
                name="测试",
                protocol="openai_compatible",
                base_url="https://test.invalid",
                key_cipher="unused",
                enabled=False,
            )
        )
        db.flush()
        db.add(AIConversation(id=1, user_id=1))
        db.add(AIPlatformModel(id="m", connection_id="c", provider_model_id="test", name="测试"))
        db.flush()
        db.add(AIMessage(id=7, conversation_id=1, role="assistant", content="保留回复"))
        db.flush()
        db.add(
            AIWalletRun(
                id="r",
                user_id=1,
                model_id="m",
                message_id=7,
                request_key="test",
                request_hash="0" * 64,
                policy={},
                allocation=[],
                quoted_max=0,
                expires_at=utcnow(),
            )
        )
        # 最高编号对应的会话已删除。旧版本只留下同步操作，新版另存撤销回执。
        if legacy:
            db.add(
                LearningOperation(
                    user_id=1,
                    operation_id="ai-task-import-42",
                    signature="0" * 64,
                    result='{"changed":[{"id":"ai-task-42-0","revision":1}]}',
                )
            )
        else:
            db.add(
                AITaskImport(
                    user_id=1,
                    message_id=42,
                    selection="[0]",
                    tasks='[{"id":"ai-task-42-0","revision":1}]',
                )
            )
    if legacy:
        # 最后一条消息也可在迁移前删除，不能依赖表中还有可复制的数据。
        with sessions.begin() as db:
            db.delete(db.get(AIMessage, 7))
    engine.dispose()
    command.upgrade(config, "head")
    command.check(config)
    settings = Settings(_env_file=None, database_url=url, image_directory=tmp_path / "uploads")
    archive = create_backup(settings, tmp_path / "backups")
    target = tmp_path / "restored"
    verify_and_restore(archive, target)
    restored, sessions = make_database("sqlite:///" + (target / "database.sqlite").as_posix())
    try:
        with sessions.begin() as db:
            assert db.execute(text("PRAGMA foreign_key_check")).all() == []
            if legacy:
                assert db.get(LearningOperation, (1, "ai-task-import-42"))
            else:
                assert db.get(AIMessage, 7).content == "保留回复"
                assert db.get(AIWalletRun, "r").message_id == 7
                assert db.get(AITaskImport, (1, 42)).selection == "[0]"
            msg = AIMessage(conversation_id=1, role="assistant", content="新回复")
            db.add(msg)
            db.flush()
            assert msg.id == 43
    finally:
        restored.dispose()
    with pytest.raises(RuntimeError, match="AI task receipts"):
        command.downgrade(config, "ea2c9bd047d1")
