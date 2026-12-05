"""Synthetic additive migration/backup restore retains old users and explicit proof."""
import json,sqlite3,secrets
from pathlib import Path
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select
from app.config import Settings
from app.database import make_database
from app.models import User,LearningRecord,UserVerifiedEmail
from app.seed import seed
from app.services.backup import create_backup,verify_and_restore
from app.tests.test_session_migration import fingerprints
from app.time import utcnow


def test_email_proof_additive_migration_backup_restore_and_downgrade_guard(tmp_path,monkeypatch):
    root=Path(__file__).resolve().parents[2];path=tmp_path/'synthetic.sqlite';url='sqlite:///'+str(path)
    monkeypatch.setenv('DATABASE_URL',url)
    config=Config(str(root/'alembic.ini'));config.set_main_option('script_location',str(root/'alembic'))
    command.upgrade(config,'c8e0a2b4d6f8')
    settings=Settings(_env_file=None,environment='test',database_url=url,jwt_secret='synthetic-'+secrets.token_hex(32),ai_key_enc_secret='synthetic-ai-'+secrets.token_hex(32),admin_email='operator@example.invalid',admin_password='SyntheticOperator2028',mail_console=False,smtp_host='',image_directory=tmp_path/'uploads')
    engine,factory=make_database(url)
    with factory() as db:
        seed(db,settings,echo=lambda *a:None);user=db.scalar(select(User));uid=user.id
        db.add(LearningRecord(user_id=uid,id='original-task',body=json.dumps({'id':'original-task','type':'task','title':'原任务'})));db.commit()
    before=fingerprints(path);command.upgrade(config,'head');command.check(config);after=fingerprints(path)
    assert set(after)-set(before)=={'user_verified_emails'}
    assert all(after[name]==value for name,value in before.items() if name!='alembic_version')
    with factory() as db:assert db.get(UserVerifiedEmail,uid) is None
    command.downgrade(config,'c8e0a2b4d6f8');assert fingerprints(path)==before
    command.upgrade(config,'head')
    with factory() as db:
        user=db.get(User,uid);db.add(UserVerifiedEmail(user_id=uid,email=user.email,verified_at=utcnow(),token_version=user.token_version));db.commit()
    protected=fingerprints(path)
    with pytest.raises(RuntimeError,match='已有邮箱验证事实'):command.downgrade(config,'c8e0a2b4d6f8')
    assert fingerprints(path)==protected
    backup=create_backup(settings,tmp_path/'backups');verify_and_restore(backup,tmp_path/'restored')
    assert fingerprints(tmp_path/'restored/database.sqlite')==protected
    engine.dispose()
