from test_challenges import service,issue
import pytest
from psycopg.types.json import Jsonb
from backend.database import transaction
from backend.registration import Registration
from backend.challenges import Rejected
from datetime import timedelta

def policy():
    with transaction() as c:
        c.execute('DELETE FROM auth_registration_policy_guard')
        doc=c.execute("INSERT INTO legal_documents(document_key,version,content_ref,content_hash,published_at,status) VALUES('terms',1,'/legal/synthetic-terms-v1',decode('01','hex'),now(),'published') RETURNING id").fetchone()['id']
        c.execute("INSERT INTO auth_registration_policy_guard(id,current_policy_version,active_legal_set_version,active_legal_ids,registration_open) VALUES('00000000-0000-0000-0000-000000000001',1,1,%s,true)",(Jsonb([str(doc)]),))
    return doc

def test_intent_once_and_legal(service):
    app,now,inbox=service;doc=policy();r=issue(app);verified=app.verify(r['challenge_id'],inbox[r['challenge_id']]);reg=Registration(app)
    intent=reg.intent(verified['verification_ticket']);assert intent['state']=='challenge_verified'
    assert intent['expires_at']==r['expires_at']
    assert reg.legal()['items'][0]['id']==str(doc)
    with pytest.raises(Rejected):reg.intent(verified['verification_ticket'])
    with transaction() as c:assert c.execute('SELECT count(*) n FROM registration_intents').fetchone()['n']==1

def test_replaced_lineage_blocks_intent(service):
    app,now,inbox=service;policy();r=issue(app);v=app.verify(r['challenge_id'],inbox[r['challenge_id']]);now[0]+=timedelta(seconds=60);issue(app,'replacement')
    with pytest.raises(Rejected):Registration(app).intent(v['verification_ticket'])

def test_atomic_confirmation_and_retry(service):
    from backend.security import PasswordKDF
    app,now,inbox=service;doc=policy();r=issue(app);v=app.verify(r['challenge_id'],inbox[r['challenge_id']]);reg=Registration(app);intent=reg.intent(v['verification_ticket'])
    payload={'intent_ticket':intent['intent_ticket'],'accepted_document_ids':[str(doc)],'new_password':'a strong synthetic password'}
    kdf=PasswordKDF();result=reg.confirm(intent['intent_id'],payload,'confirm-key',kdf)
    assert result['login_required'] is True
    assert reg.confirm(intent['intent_id'],payload,'confirm-key',kdf)==result
    with transaction() as c:
        assert c.execute("SELECT count(*) n FROM domain_outbox WHERE event_type='AccountCreated'").fetchone()['n']==1
        assert c.execute('SELECT count(*) n FROM accounts').fetchone()['n']==1
        assert c.execute('SELECT count(*) n FROM auth_sessions').fetchone()['n']==0
