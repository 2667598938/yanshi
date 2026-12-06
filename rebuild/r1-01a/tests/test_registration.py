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

def test_intent_expiry_and_wrong_purpose(service):
    app,now,inbox=service;policy();r=issue(app);v=app.verify(r['challenge_id'],inbox[r['challenge_id']]);reg=Registration(app)
    converted=reg.intent(v['verification_ticket'])
    with pytest.raises(Rejected) as wrong:reg.intent(converted['intent_ticket'])
    assert wrong.value.status == 409
    now[0]+=timedelta(seconds=300)
    with pytest.raises(Rejected) as error:reg.intent(v['verification_ticket'])
    assert error.value.status==410

def test_existing_identity_blocks_intent(service):
    app,now,inbox=service;policy();r=issue(app);v=app.verify(r['challenge_id'],inbox[r['challenge_id']])
    with transaction() as c:
        p=c.execute("INSERT INTO principals(kind,status,auth_epoch,permission_epoch) VALUES('user','active',0,0) RETURNING id").fetchone()['id']
        target=c.execute('SELECT target_digest FROM verification_challenges WHERE id=%s',(r['challenge_id'],)).fetchone()['target_digest']
        c.execute("INSERT INTO auth_identities(principal_id,provider_key,issuer,app_namespace,subject_digest,status,verified_at,normalization_version) VALUES(%s,'email_password','email','synthetic',%s,'active',now(),'email-v1')",(p,target))
    with pytest.raises(Rejected):Registration(app).intent(v['verification_ticket'])
    with transaction() as c:assert c.execute('SELECT count(*) n FROM registration_intents').fetchone()['n']==0

def test_legal_exact_published_set(service):
    app,now,inbox=service;doc=policy()
    with transaction() as c:c.execute("INSERT INTO legal_documents(document_key,version,content_ref,content_hash,status) VALUES('draft',1,'/legal/synthetic-draft',decode('02','hex'),'draft')")
    data=Registration(app).legal();assert len(data['items'])==1 and data['items'][0]['id']==str(doc) and data['next_cursor'] is None
    assert data['items'][0]['content_ref'].startswith('/legal/')

def confirmation_fixture(service):
    from backend.security import PasswordKDF
    app,now,inbox=service;doc=policy();r=issue(app);v=app.verify(r['challenge_id'],inbox[r['challenge_id']]);reg=Registration(app);intent=reg.intent(v['verification_ticket'])
    payload={'intent_ticket':intent['intent_ticket'],'accepted_document_ids':[str(doc)],'new_password':'a strong synthetic password'}
    return reg,intent,payload,PasswordKDF()

@pytest.mark.parametrize('change', [
    {'new_password': 'a different strong synthetic password'},
    {'accepted_document_ids': ['00000000-0000-4000-8000-000000000007']},
])
def test_t26_confirmation_changed_payload_preserves_original_records(service, change):
    reg, intent, payload, kdf = confirmation_fixture(service)
    original = reg.confirm(intent['intent_id'], payload, 'same-key', kdf)

    def snapshot():
        with transaction() as conn:
            password_row = conn.execute("SELECT id, revision, secret_digest FROM auth_credentials WHERE kind='password'").fetchone()
            acceptances = conn.execute('SELECT id, document_id, accepted_at FROM legal_acceptances ORDER BY id').fetchall()
            return password_row, acceptances

    before = snapshot()
    with pytest.raises(Rejected) as denied:
        reg.confirm(intent['intent_id'], {**payload, **change}, 'same-key', kdf)
    assert (denied.value.status, denied.value.code) == (409, 'IDEMPOTENCY_MISMATCH')
    assert snapshot() == before
    assert reg.confirm(intent['intent_id'], payload, 'same-key', kdf) == original

def test_confirmation_policy_changed_rejected(service):
    reg,intent,payload,kdf=confirmation_fixture(service)
    with transaction() as c:c.execute('UPDATE auth_registration_policy_guard SET current_policy_version=2')
    with pytest.raises(Rejected):reg.confirm(intent['intent_id'],payload,'policy-key',kdf)
    with transaction() as c:assert c.execute('SELECT count(*) n FROM principals').fetchone()['n']==0

def test_confirmation_exact_legal_and_closed_gate(service):
    reg,intent,payload,kdf=confirmation_fixture(service)
    bad={**payload,'accepted_document_ids':payload['accepted_document_ids']*2}
    with pytest.raises(Rejected):reg.confirm(intent['intent_id'],bad,'duplicate-key',kdf)
    with pytest.raises(Rejected):reg.confirm(intent['intent_id'],{**payload,'invite_code':'synthetic'},'invite-key',kdf)
    with transaction() as c:c.execute('UPDATE auth_registration_policy_guard SET registration_open=false')
    with pytest.raises(Rejected):reg.confirm(intent['intent_id'],payload,'closed-key',kdf)
    with transaction() as c:assert c.execute('SELECT count(*) n FROM accounts').fetchone()['n']==0

def test_confirmation_transaction_failure_rolls_back(service):
    import psycopg
    reg,intent,payload,kdf=confirmation_fixture(service)
    with transaction() as c:
        c.execute("CREATE FUNCTION fail_outbox_fixture() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'synthetic fault'; END $$")
        c.execute('CREATE TRIGGER fail_outbox_fixture BEFORE INSERT ON domain_outbox FOR EACH ROW EXECUTE FUNCTION fail_outbox_fixture()')
    try:
        with pytest.raises(psycopg.Error):reg.confirm(intent['intent_id'],payload,'fault-key',kdf)
        with transaction() as c:
            for table in ['principals','accounts','auth_identities','auth_credentials','legal_acceptances','command_receipts','domain_outbox']:
                assert c.execute('SELECT count(*) n FROM '+table).fetchone()['n']==0
            assert c.execute('SELECT status FROM registration_intents').fetchone()['status']=='challenge_verified'
    finally:
        with transaction() as c:
            c.execute('DROP TRIGGER fail_outbox_fixture ON domain_outbox');c.execute('DROP FUNCTION fail_outbox_fixture()')
    assert reg.confirm(intent['intent_id'],payload,'fault-key',kdf)['login_required']

def test_current_policy_and_ticket_binding(service):
    app, clock, inbox = service
    policy()
    with transaction() as conn:
        conn.execute('UPDATE auth_registration_policy_guard SET current_policy_version=3')
    r = issue(app)
    verified = app.verify(r['challenge_id'], inbox[r['challenge_id']])
    with transaction() as conn:
        version = conn.execute('SELECT policy_version FROM purpose_tickets').fetchone()
        assert version['policy_version'] == 3
        conn.execute("UPDATE purpose_tickets SET binding_hash=decode('ff','hex')")
    with pytest.raises(Rejected) as denied:
        Registration(app).intent(verified['verification_ticket'])
    assert denied.value.status == 401
    with transaction() as conn:
        assert conn.execute('SELECT count(*) AS n FROM registration_intents').fetchone()['n'] == 0
