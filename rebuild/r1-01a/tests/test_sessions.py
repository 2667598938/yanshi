from test_challenges import service,issue
from test_registration import policy
from backend.registration import Registration
from backend.security import PasswordKDF
from backend.sessions import Sessions
from backend.challenges import Rejected
from backend.database import transaction
import pytest

def test_login_refresh_revoke_two_devices(service):
    app,now,inbox=service;doc=policy();r=issue(app);v=app.verify(r['challenge_id'],inbox[r['challenge_id']]);reg=Registration(app);intent=reg.intent(v['verification_ticket']);kdf=PasswordKDF()
    reg.confirm(intent['intent_id'],{'intent_ticket':intent['intent_ticket'],'accepted_document_ids':[str(doc)],'new_password':'a strong synthetic password'},'confirm-key',kdf)
    sessions=Sessions(app.secrets,kdf,app.clock)
    first,refresh,csrf=sessions.login('Student@example.invalid','a strong synthetic password')
    second,_,_=sessions.login('Student@example.invalid','a strong synthetic password')
    assert len(sessions.list(first['access_token'])['items'])==2
    rotated,new_refresh,new_csrf=sessions.refresh(refresh,csrf,csrf)
    assert rotated['session_id']==first['session_id'] and new_refresh!=refresh and new_csrf!=csrf
    sessions.revoke(rotated['access_token'],first['session_id'],'0','logout-key')
    with pytest.raises(Rejected):sessions.list(first['access_token'])
    assert len(sessions.list(second['access_token'])['items'])==2
    with transaction() as c:
        assert c.execute("SELECT count(*) n FROM domain_outbox WHERE event_type='SessionRevoked'").fetchone()['n']==1
        assert c.execute('SELECT max(auth_epoch) n FROM principals').fetchone()['n']==0
