from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import json
import pytest
from sqlalchemy import select,func
from app.models import User,Message,EmailJob,Audit,AdminSecurityEvent,AdminSession
from app.services.security import hash_password
from app.services import maintenance,email_jobs
from app.tests.test_owner_auth import owner,signed_in,header,member_login
from app.tests.conftest import login
from app.time import utcnow

BASE='/api/v1/owner/operations/email-jobs'


@pytest.fixture(autouse=True)
def enable_operations(client):client.app.state.settings.owner_operations_enabled=True


def job(client,status='failed',error='SMTPAuthenticationError'):
    with client.app.state.session_factory() as db:
        user=User(email='mail-target@example.invalid',nickname='合成收件人',password_hash=hash_password('Member2028'),role='member')
        db.add(user);db.flush()
        message=Message(user_id=user.id,kind='system',title='private-title-secret',content='private-body-secret')
        db.add(message);db.flush()
        row=EmailJob(user_id=user.id,message_id=message.id,recipient=user.email,subject=message.title,
            content=message.content,status=status,attempts=5,last_error=error,next_attempt_at=utcnow()+timedelta(hours=1))
        db.add(row);db.commit();return row.id,user.id


def listing(client,auth,status='all'):
    result=client.get(BASE,headers=header(auth),params={'status':status});assert result.status_code==200,result.text
    return result.json()['data']


def retry(client,auth,row,confirm=True):
    return client.post(BASE+f"/{row['id']}/retry",headers=header(auth),json={'expected_revision':row['revision'],'confirm_send':confirm})


def test_safe_queue_classifies_errors_and_never_exposes_body_or_raw_failure(client,owner):
    job(client,error='raw-password=do-not-return provider-token=hidden')
    auth=signed_in(client);response=client.get(BASE,headers=header(auth))
    assert response.status_code==200
    for secret in ('mail-target@','private-title-secret','private-body-secret','do-not-return','provider-token'):
        assert secret not in response.text
    row=response.json()['data']['items'][0]
    assert row['recipient_hint']=='***@example.invalid' and row['error']['code']=='unknown'
    assert len(row['revision'])==64 and row['can_retry']
    assert response.json()['data']['delivery_mode']=='local_test'


def test_manual_retry_reuses_original_job_and_creates_independent_receipt_then_real_local_delivery(client,owner):
    jid,uid=job(client);auth=signed_in(client);row=listing(client,auth)['items'][0]
    response=retry(client,auth,row);assert response.status_code==200,response.text
    assert response.json()['data']['result']=={'queued':True,'job_id':jid}
    with client.app.state.session_factory() as db:
        current=db.get(EmailJob,jid)
        assert current.status=='pending' and current.recipient=='mail-target@example.invalid'
        assert current.content=='private-body-secret' and current.attempts==0 and current.lease_token is None
        assert db.scalar(select(func.count()).select_from(EmailJob))==1
        assert db.scalar(select(func.count()).select_from(Message))==1
        event=db.get(AdminSecurityEvent,response.json()['data']['receipt_id']);assert event.principal_id==owner
        assert db.get(Audit,event.audit_log_id).action=='email.retry'
    settings=client.app.state.settings
    settings.smtp_host='';settings.mail_console=False
    maintenance.deliver_email_jobs(client.app.state.session_factory,settings)
    maintenance.deliver_email_jobs(client.app.state.session_factory,settings)
    with client.app.state.session_factory() as db:assert db.get(EmailJob,jid).status=='sent'
    assert len(list(settings.mail_directory.glob('*.txt')))==1
    assert retry(client,auth,row).status_code==409


@pytest.mark.parametrize('state',['sending','sent','pending','cancelled'])
def test_non_retryable_job_cannot_be_reset(client,owner,state):
    jid,_=job(client,status=state);auth=signed_in(client)
    row=listing(client,auth)['items'][0];assert not row['can_retry']
    assert retry(client,auth,row).status_code==409
    with client.app.state.session_factory() as db:assert db.get(EmailJob,jid).status==state


def test_stale_snapshot_cannot_overwrite_worker_lease(client,owner):
    jid,_=job(client,status='retry');auth=signed_in(client);row=listing(client,auth)['items'][0]
    with client.app.state.session_factory() as db:
        current=db.get(EmailJob,jid);current.status='sending';current.lease_token='synthetic-active-lease';current.attempts+=1;db.commit()
    assert retry(client,auth,row).status_code==409
    with client.app.state.session_factory() as db:assert db.get(EmailJob,jid).lease_token=='synthetic-active-lease'


def test_deleted_user_cannot_be_resent_or_have_recipient_overridden(client,owner):
    jid,uid=job(client);auth=signed_in(client)
    with client.app.state.session_factory() as db:db.get(User,uid).status='deleted';db.commit()
    row=listing(client,auth)['items'][0];assert not row['can_retry'] and row['retry_blocked_reason']
    assert retry(client,auth,row).status_code==400
    assert client.post(BASE+f'/{jid}/retry',headers=header(auth),json={'expected_revision':row['revision'],'confirm_send':True,'recipient':'other@example.invalid'}).status_code==400


@pytest.mark.parametrize('confirmation',[False,'true',1])
def test_retry_requires_strict_confirmation(client,owner,confirmation):
    jid,_=job(client);auth=signed_in(client);row=listing(client,auth)['items'][0]
    assert retry(client,auth,row,confirmation).status_code==400
    with client.app.state.session_factory() as db:assert db.get(EmailJob,jid).status=='failed'


def test_concurrent_retry_queues_once_and_records_one_receipt(client,owner):
    jid,_=job(client);auth=signed_in(client);row=listing(client,auth)['items'][0]
    with ThreadPoolExecutor(2) as pool:results=list(pool.map(lambda _:retry(client,auth,row).status_code,[0,1]))
    assert sorted(results)==[200,409]
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Audit).where(Audit.action=='email.retry'))==1
        assert db.scalar(select(func.count()).select_from(AdminSecurityEvent).where(AdminSecurityEvent.action=='email.retry'))==1


def test_recent_mfa_and_ordinary_identity_boundaries(client,owner):
    job(client);auth=signed_in(client);row=listing(client,auth)['items'][0]
    member=member_login(client);assert client.get(BASE,headers=header(member)).status_code==401
    with client.app.state.session_factory() as db:
        session=db.scalar(select(AdminSession));session.created_at=utcnow()-timedelta(seconds=400);session.mfa_at=utcnow()-timedelta(seconds=301);db.commit()
    assert retry(client,auth,row).status_code==403


def test_pagination_preserves_each_failed_job_and_limits_rows(client,owner):
    jid,uid=job(client);auth=signed_in(client)
    with client.app.state.session_factory() as db:
        for index in range(51):
            msg=Message(user_id=uid,kind='system',title='通知',content='synthetic');db.add(msg);db.flush()
            db.add(EmailJob(user_id=uid,message_id=msg.id,recipient='mail-target@example.invalid',subject='合成',content='合成',status='failed'))
        db.commit()
    first=listing(client,auth,'failed');assert len(first['items'])==50 and first['next_before_id']
    second=client.get(BASE,headers=header(auth),params={'status':'failed','before_id':first['next_before_id']}).json()['data']
    assert len(second['items'])==2
    assert len({r['id'] for r in first['items']+second['items']})==52


def test_real_smtp_failure_is_classified_without_raw_reply_or_credentials(client,owner,monkeypatch):
    import smtplib
    from app.services import transient
    from app.errors import ApiError
    jid,_=job(client);auth=signed_in(client);row=listing(client,auth)['items'][0]
    assert retry(client,auth,row).status_code==200
    class SyntheticSMTP:
        def __init__(self,*args,**kwargs):pass
        def __enter__(self):raise smtplib.SMTPAuthenticationError(535,b'raw-smtp-password=never-expose')
        def __exit__(self,*args):pass
    monkeypatch.setattr(transient.smtplib,'SMTP_SSL',SyntheticSMTP)
    settings=client.app.state.settings;settings.smtp_host='smtp.synthetic.invalid';settings.smtp_user='synthetic-sender@example.invalid';settings.smtp_password='synthetic-smtp-secret'
    with pytest.raises(ApiError) as captured:transient.deliver(settings,'mail-target@example.invalid','synthetic','synthetic')
    assert captured.value.message=='邮件暂时无法发送，请稍后重试' and captured.value.data is None
    maintenance.deliver_email_jobs(client.app.state.session_factory,settings)
    response=client.get(BASE,headers=header(auth),params={'status':'retry'})
    assert response.status_code==200 and response.json()['data']['items'][0]['error']['code']=='authentication'
    assert 'never-expose' not in response.text and 'synthetic-smtp-secret' not in response.text
    with client.app.state.session_factory() as db:assert db.get(EmailJob,jid).last_error=='mail:authentication'


@pytest.mark.parametrize('kind,expected',[('data','transport'),('timeout','timeout'),('socket','connection'),('recipient','recipient')])
def test_transport_error_categories_do_not_confuse_smtp_protocol_rejections_with_socket_failures(client,monkeypatch,kind,expected):
    import smtplib
    from app.services import transient
    from app.errors import ApiError
    failures={'data':smtplib.SMTPDataError(554,b'private-reply'), 'timeout':TimeoutError('private-reply'),
        'socket':OSError('private-reply'),'recipient':smtplib.SMTPRecipientsRefused({'hidden@example.invalid':(550,b'private-reply')})}
    class SyntheticSMTP:
        def __init__(self,*args,**kwargs):pass
        def __enter__(self):raise failures[kind]
        def __exit__(self,*args):pass
    monkeypatch.setattr(transient.smtplib,'SMTP_SSL',SyntheticSMTP)
    settings=client.app.state.settings;settings.smtp_host='smtp.synthetic.invalid';settings.smtp_user='sender@example.invalid'
    with pytest.raises(ApiError) as captured:transient.deliver(settings,'target@example.invalid','synthetic','synthetic')
    assert captured.value.delivery_failure=='mail:'+expected
    assert captured.value.message=='邮件暂时无法发送，请稍后重试' and captured.value.data is None
