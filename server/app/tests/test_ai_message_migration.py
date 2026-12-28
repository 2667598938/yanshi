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
from app.models.ai import AIWalletRun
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
        # Seed the historical schema without referencing the new provider columns.
        db.execute(
            text("""INSERT INTO ai_platform_connections
            (id,name,protocol,base_url,key_cipher,enabled,revision)
            VALUES ('c','测试','openai_compatible','https://test.invalid','unused',0,1)""")
        )
        db.execute(
            text("""INSERT INTO ai_platform_models
            (id,connection_id,provider_model_id,name,capabilities,verified_capabilities,status,access,revision)
            VALUES ('m','c','test','测试','[]','[]','draft','restricted',1)""")
        )
        db.add(AIConversation(id=1, user_id=1))
        db.flush()
        db.add(AIMessage(id=7, conversation_id=1, role="assistant", content="保留回复"))
        db.flush()
        db.execute(
            text("""INSERT INTO ai_wallet_runs
            (id,user_id,model_id,message_id,request_key,request_hash,policy,allocation,
             quoted_max,debited,state,expires_at,created_at)
            VALUES ('r',1,'m',7,'test',:digest,'{}','[]',0,0,'reserved',:now,:now)"""),
            {"digest": "0" * 64, "now": utcnow().isoformat(" ")},
        )
        # 最高编号对应的会话已删除。旧版本只留下同步操作，新版另存撤销回执。
        if legacy:
            # ea2c9bd047d1 尚无 refs_indexed，不能让当前 ORM 读取后来增加的默认列。
            legacy_receipt = '{"changed":[{"id":"ai-task-42-0","revision":1}]}'
            db.execute(
                text(
                    """INSERT INTO learning_operations
                    (user_id, operation_id, signature, result, created_at)
                    VALUES (1, 'ai-task-import-42', :signature, :receipt, CURRENT_TIMESTAMP)"""
                ),
                {"signature": "0" * 64, "receipt": legacy_receipt},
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
                receipt = db.get(LearningOperation, (1, "ai-task-import-42"))
                assert receipt and receipt.result == legacy_receipt
                assert receipt.signature == "0" * 64 and receipt.refs_indexed == 1
                assert not db.scalar(
                    text(
                        """SELECT count(*) FROM learning_operation_refs
                        WHERE user_id=1 AND operation_id='ai-task-import-42'"""
                    )
                )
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


def test_branch_restore_preserves_references_and_blocks_lossy_downgrade(tmp_path, monkeypatch):
    from app.models.ai import AIConversationBranch, AIInheritedMessage
    from app.modules.ai.services.ai_history import conversation_messages

    server = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + (tmp_path / "branches.sqlite").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(server / "alembic.ini"))
    config.set_main_option("script_location", str(server / "alembic"))
    command.upgrade(config, "51db6b2c73a8")
    command.downgrade(config, "ab56cf0a8d23")
    command.upgrade(config, "head")
    engine, sessions = make_database(url)
    with sessions.begin() as db:
        db.add(User(id=1, email="fixture@test.invalid", password_hash="unused", nickname="验收"))
        db.flush()
        db.add_all([AIConversation(id=i, user_id=1) for i in (1, 2)])
        db.flush()
        db.add(AIMessage(id=7, conversation_id=1, role="assistant", content="来源"))
        db.add(AIMessage(id=8, conversation_id=2, role="user", content="独立草稿"))
        db.flush()
        db.add(
            AIConversationBranch(
                conversation_id=2,
                parent_id=1,
                message_id=7,
                request_id="00000000-0000-4000-8000-000000000001",
            )
        )
        db.add(AIInheritedMessage(conversation_id=2, message_id=7))
    engine.dispose()
    with pytest.raises(RuntimeError, match="已有对话分支"):
        command.downgrade(config, "ab56cf0a8d23")
    # SQLite 跨版本降级在旧分支保护处被拒绝，后加的空表也不得提前消失。
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM registration_proofs")) == 0
        assert connection.scalar(text("SELECT count(*) FROM recovery_requests")) == 0
    command.check(config)
    settings = Settings(_env_file=None, database_url=url, image_directory=tmp_path / "uploads")
    archive = create_backup(settings, tmp_path / "backups")
    target = tmp_path / "restored"
    verify_and_restore(archive, target)
    restored, sessions = make_database("sqlite:///" + (target / "database.sqlite").as_posix())
    try:
        with sessions.begin() as db:
            query = conversation_messages(2).order_by(AIMessage.id)
            assert [m.id for m in db.scalars(query)] == [7, 8]
            # Follow the delete route: messages are removed before the conversation.
            db.delete(db.get(AIMessage, 7))
            db.flush()
            db.delete(db.get(AIConversation, 1))
        with sessions() as db:
            assert [m.id for m in db.scalars(query)] == [8]
            assert db.get(AIConversationBranch, 2).parent_id is None
            assert db.execute(text("PRAGMA foreign_key_check")).all() == []
    finally:
        restored.dispose()
