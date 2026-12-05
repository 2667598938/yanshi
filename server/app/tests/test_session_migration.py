"""Additive migration, backup/restore and rollback retain authority and learning facts."""
import hashlib
import json
from pathlib import Path
import sqlite3

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.database import make_database
from app.main import create_app
from app.models import LearningRecord, LoginSession, User
from app.seed import seed
from app.services.backup import create_backup, verify_and_restore
from app.services.security import hash_password
from app.tests.conftest import login
from app.tests.test_account_sessions import h, own_id, revoke


def fingerprints(path):
    with sqlite3.connect(path) as connection:
        names=[r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        return {name:hashlib.sha256(repr(sorted(connection.execute('SELECT * FROM "'+name.replace('"','""')+'"').fetchall(),key=repr)).encode()).hexdigest() for name in names}


def test_session_migration_restore_and_downgrade_preserve_legacy_facts_and_revocation(tmp_path,monkeypatch):
    server=Path(__file__).resolve().parents[2]
    path=tmp_path/'legacy.sqlite';url='sqlite:///'+str(path)
    monkeypatch.setenv('DATABASE_URL',url)
    config=Config(str(server/'alembic.ini'));config.set_main_option('script_location',str(server/'alembic'))
    command.upgrade(config,'68fa3d9f4664')
    settings=Settings(_env_file=None,database_url=url,environment='test',jwt_secret='synthetic-session-migration-'+'x'*64,
        ai_key_enc_secret='synthetic-session-key-'+'y'*64,admin_email='operator@test.com',admin_password='SyntheticOperator2028',
        auth_password_only=True,auth_email_domains='',volc_api_key='',smtp_host='',mail_console=True,
        mail_directory=tmp_path/'mail',image_directory=tmp_path/'uploads')
    engine,sessions=make_database(url)
    with sessions() as db:
        seed(db,settings,echo=lambda *args:None)
        user=User(email='session-a@test.com',password_hash=hash_password('Session2028'),nickname='合成迁移账号',role='member')
        db.add(user);db.flush();uid=user.id
        db.add(LearningRecord(user_id=uid,id='legacy-focus',body=json.dumps({'id':'legacy-focus','type':'session','actualSec':300,'note':'保留旧学习记录'})))
        db.commit()
    original=fingerprints(path)
    command.upgrade(config,'head');command.check(config)
    upgraded=fingerprints(path)
    assert all(upgraded[name]==value for name,value in original.items() if name!='alembic_version')
    assert 'user_sessions' not in original and 'user_sessions' in upgraded
    app=create_app(settings);first=TestClient(app);second=TestClient(app)
    try:
        a=login(first,'session-a@test.com','Session2028');b=login(second,'session-a@test.com','Session2028')
        target=own_id(second,b)
        assert revoke(first,a,target).status_code==200
        assert second.get('/api/v1/auth/me',headers=h(b)).status_code==401
        backup=create_backup(settings,tmp_path/'backups');target_path=tmp_path/'restored'
        verify_and_restore(backup,target_path)
        restored_path=target_path/'database.sqlite'
        assert fingerprints(path)==fingerprints(restored_path)
        restored=create_app(settings.model_copy(update={'database_url':'sqlite:///'+str(restored_path)}))
        check=TestClient(restored)
        try:
            assert check.get('/api/v1/auth/me',headers=h(a)).status_code==200
            assert check.get('/api/v1/auth/me',headers=h(b)).status_code==401
            with restored.state.session_factory() as db:
                assert db.get(LoginSession,target).revoked_at is not None
                assert json.loads(db.get(LearningRecord,(uid,'legacy-focus')).body)['actualSec']==300
        finally:check.close();restored.state.engine.dispose()
        before_rollback=fingerprints(path)
        command.downgrade(config,'68fa3d9f4664')
        rolled_back=fingerprints(path)
        assert 'user_sessions' not in rolled_back
        assert set(before_rollback)-set(rolled_back)=={'user_sessions','admin_principals','admin_sessions','admin_security_events'}
        assert all(rolled_back[name]==before_rollback[name] for name in rolled_back if name!='alembic_version')
        command.upgrade(config,'head');command.check(config)
        assert first.get('/api/v1/auth/me',headers=h(a)).status_code==200
        assert second.get('/api/v1/auth/me',headers=h(b)).status_code==401
        assert first.post('/api/v1/auth/refresh',json={}).status_code==200
        with sessions() as db:
            assert db.scalar(select(LoginSession).where(LoginSession.user_id==uid)) is not None
            assert json.loads(db.get(LearningRecord,(uid,'legacy-focus')).body)['note']=='保留旧学习记录'
    finally:first.close();second.close();app.state.engine.dispose();engine.dispose()
