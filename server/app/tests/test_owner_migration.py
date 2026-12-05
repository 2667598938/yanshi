"""Same-version synthetic migration, backup restore and safe schema rollback tests."""
import json
import secrets
import time
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.database import make_database
from app.main import create_app
from app.models import AdminPrincipal, LearningRecord, User
from app.seed import seed
from app.services import owner_security as security
from app.services.backup import create_backup, verify_and_restore
from app.tests.test_session_migration import fingerprints
from app.tests.test_owner_auth import SECRET,PASSWORD,PATH,start,finish,header


def test_owner_additive_migration_restore_and_rollback_guard(tmp_path,monkeypatch):
    root=Path(__file__).resolve().parents[2]
    path=tmp_path/'synthetic.sqlite';url='sqlite:///'+str(path)
    monkeypatch.setenv('DATABASE_URL',url)
    config=Config(str(root/'alembic.ini'));config.set_main_option('script_location',str(root/'alembic'))
    command.upgrade(config,'a6c8e0f2b4d6')
    settings=Settings(_env_file=None,environment='test',database_url=url,
        jwt_secret='user-only-'+secrets.token_hex(32),ai_key_enc_secret='fake-ai-'+secrets.token_hex(32),
        owner_auth_enabled=True,owner_jwt_secret='owner-only-'+secrets.token_hex(32),
        owner_mfa_secret='owner-encryption-'+secrets.token_hex(32),admin_email='operator@example.invalid',
        admin_password='SyntheticOperator2028',mail_console=True,mail_directory=tmp_path/'mail',
        image_directory=tmp_path/'uploads',volc_api_key='',smtp_host='')
    engine,factory=make_database(url)
    with factory() as db:
        seed(db,settings,echo=lambda *args:None)
        user=db.scalar(select(User))
        db.add(LearningRecord(user_id=user.id,id='original-study',body=json.dumps({'id':'original-study','type':'session','actualSec':300})))
        db.commit()
    baseline=fingerprints(path)
    command.upgrade(config,'head');command.check(config)
    upgraded=fingerprints(path)
    assert set(upgraded)-set(baseline)=={'admin_principals','admin_sessions','admin_security_events','user_verified_emails'}
    assert all(upgraded[name]==value for name,value in baseline.items() if name!='alembic_version')
    # Empty-table downgrade/re-upgrade is isolated DDL testing, not a production rollback.
    command.downgrade(config,'a6c8e0f2b4d6')
    assert fingerprints(path)==baseline
    command.upgrade(config,'head');command.check(config)
    with factory() as db:
        principal=security.provision(db,settings,'operator',PASSWORD,SECRET,security.totp_code(SECRET,int(time.time()//30)))
        # Simulate the next valid time step without blocking/sleeping in test.
        principal.last_totp_counter-=1;pid=principal.id
        db.commit()
    app=create_app(settings)
    with TestClient(app) as client:
        assert start(client).status_code==200
        result=finish(client).json()['data']
        sid=client.get(PATH+'/me',headers=header(result)).json()['data']['session_id']
        assert client.post(PATH+'/sessions/'+sid+'/revoke',headers=header(result)).status_code==200
    app.state.engine.dispose()
    before=fingerprints(path)
    with pytest.raises(RuntimeError,match='已有 Owner 身份'):
        command.downgrade(config,'a6c8e0f2b4d6')
    assert fingerprints(path)==before
    backup=create_backup(settings,tmp_path/'backups');target=tmp_path/'restore'
    verify_and_restore(backup,target)
    restored_path=target/'database.sqlite'
    assert fingerprints(path)==fingerprints(restored_path)
    restored=create_app(settings.model_copy(update={'database_url':'sqlite:///'+str(restored_path)}))
    with TestClient(restored) as check:
        assert check.get('/health/ready').status_code==200
        assert check.get(PATH+'/me',headers=header(result)).status_code==401
        with restored.state.session_factory() as db:
            row=db.get(AdminPrincipal,pid)
            from app.services import ai_key
            assert ai_key.decrypt(settings.owner_mfa_secret,row.totp_cipher,'owner-mfa:'+pid)==SECRET
            assert json.loads(db.get(LearningRecord,(user.id,'original-study')).body)['actualSec']==300
    restored.state.engine.dispose();engine.dispose()
