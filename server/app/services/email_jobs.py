"""Safe notification queue metadata and shared, conditional manual requeue."""
import hashlib
import hmac
import json
import re
from sqlalchemy import select,update
from ..deps import audit
from ..errors import ApiError
from ..models import EmailJob,User,Message
from ..serializers import iso
from ..time import utcnow


def revision(row,secret):
    fields=(row.id,row.user_id,row.message_id,row.recipient,row.subject,row.content,row.status,
            row.attempts,iso(row.next_attempt_at),iso(row.locked_at),row.lease_token,
            row.last_error,iso(row.sent_at))
    return hmac.new(secret.encode(),('notification-retry:'+json.dumps(fields,ensure_ascii=False)).encode(),hashlib.sha256).hexdigest()


def recipient_hint(value):
    if not isinstance(value,str):return '收件地址已隐藏'
    domain=value.rsplit('@',1)[-1]
    return '***@'+domain.lower() if '@' in value and re.fullmatch(r'[A-Za-z0-9.-]+\.[A-Za-z]{2,63}',domain) else '收件地址已隐藏'


def error_summary(value):
    # Raw SMTP/API exception strings may contain private content or credentials.
    known={
        'mail:authentication':('authentication','邮件服务认证失败，请检查服务端发件配置'),
        'mail:recipient':('recipient','邮件服务拒绝收件地址'),
        'mail:sender':('sender','邮件服务拒绝发件地址，请检查服务端发件配置'),
        'mail:timeout':('timeout','邮件服务连接超时'),
        'mail:connection':('connection','邮件服务连接失败或中断'),
        'mail:transport':('transport','邮件服务暂时不可用，请检查服务端连接与配置'),
        'SMTPAuthenticationError':('authentication','邮件服务认证失败，请检查服务端发件配置'),
        'SMTPRecipientsRefused':('recipient','邮件服务拒绝收件地址'),
        'SMTPServerDisconnected':('connection','邮件服务连接中断'),
        'ConnectionRefusedError':('connection','邮件服务连接失败'),
        'TimeoutError':('timeout','邮件服务连接超时'),
        'TimeoutException':('timeout','邮件服务连接超时'),
        '邮件暂时无法发送，请稍后重试':('transport','邮件服务暂时不可用，请检查服务端连接与配置'),
        '邮件服务未配置':('unconfigured','邮件服务尚未配置'),
        '发送进程中断，已按重试规则恢复':('interrupted','发送进程中断，已进入恢复规则'),
    }
    code,message=known.get(value,('unknown','发送失败，详细错误已隐藏；请检查邮件服务配置与运行日志')) if value else ('none','未记录失败原因')
    return {'code':code,'message':message}


def requeue(db,request,job_id,expected_revision=None):
    row=db.scalar(select(EmailJob).where(EmailJob.id==job_id).with_for_update().execution_options(populate_existing=True))
    if not row:raise ApiError(404,40401,'邮件任务不存在')
    if expected_revision is not None and not hmac.compare_digest(revision(row,request.app.state.settings.owner_jwt_secret),expected_revision):
        raise ApiError(409,40902,'邮件任务已变化，请刷新后再确认')
    if row.status not in ('failed','retry'):raise ApiError(409,40901,'该任务不处于可重试状态')
    user=db.get(User,row.user_id)
    if not user or user.status=='deleted':raise ApiError(400,40001,'账号已注销或不存在，不能重发')
    if not db.get(Message,row.message_id):raise ApiError(400,40001,'原通知记录缺失，不能重发')
    changed=db.execute(update(EmailJob).where(EmailJob.id==row.id,EmailJob.status==row.status,
        EmailJob.attempts==row.attempts,EmailJob.lease_token==row.lease_token).values(
        status='pending',attempts=0,lease_token=None,locked_at=None,next_attempt_at=utcnow(),last_error='')).rowcount
    if changed!=1:raise ApiError(409,40902,'邮件任务已变化，请刷新后再确认')
    audit(db,request,'email.retry',user_id=row.user_id,detail=str(job_id))
    return {'queued':True,'job_id':job_id}
