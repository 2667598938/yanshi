"""Narrow Owner account operations; never alter learning facts, passwords or sold rights."""
import hashlib
import hmac
import json
from sqlalchemy import select
from ..models import User
from ..errors import ApiError
from ..serializers import iso
from ..deps import audit
from .email_jobs import recipient_hint
from .session_security import revoke_all_user_sessions
from ..time import utcnow


def revision(user,secret):
    snapshot=(user.id,user.email,user.nickname,user.role,user.status,user.status_reason,user.token_version,iso(user.created_at))
    return hmac.new(secret.encode(),('member-operation:'+json.dumps(snapshot,ensure_ascii=False)).encode(),hashlib.sha256).hexdigest()


def payload(user,settings):
    editable=user.role=='member' and user.status in ('active','banned')
    return {'id':user.id,'nickname':user.nickname if user.status!='deleted' else '已注销账号',
        'email_hint':recipient_hint(user.email) if user.status!='deleted' else '邮箱已隐藏',
        'status':user.status,'status_reason':user.status_reason or '',
        'role_label':'旧后台身份（只读）' if user.role=='admin' else '学习账号',
        'can_manage':editable,'revision':revision(user,settings.owner_jwt_secret),
        'created_at':iso(user.created_at),'last_login_at':iso(user.last_login_at)}


def apply(db,request,uid,body):
    user=db.scalar(select(User).where(User.id==uid).with_for_update().execution_options(populate_existing=True))
    if not user:raise ApiError(404,40401,'账号不存在')
    if not hmac.compare_digest(revision(user,request.app.state.settings.owner_jwt_secret),body.expected_revision):
        raise ApiError(409,40902,'账号状态或身份信息已变化，请刷新并重新确认')
    if user.role!='member':raise ApiError(403,40301,'旧后台身份不能通过学习账号入口操作，请使用独立身份流程')
    if user.status not in ('active','banned'):raise ApiError(400,40001,'当前账号状态不可操作，不能通过此入口恢复已注销账号')
    before=user.status
    if body.action=='ban':
        if user.status!='active':raise ApiError(409,40902,'账号已不处于可封禁状态')
        user.status='banned';user.status_reason=body.reason
    elif body.action=='unban':
        if user.status!='banned':raise ApiError(409,40902,'账号已不处于可解封状态')
        user.status='active';user.status_reason=''
    revoke_all_user_sessions(db,user,utcnow())
    audit(db,request,'owner.member.'+body.action,user_id=user.id,
          detail=json.dumps({'before_status':before,'after_status':user.status,'reason':body.reason,'sessions_revoked':True},ensure_ascii=False))
    return {'member':payload(user,request.app.state.settings),'sessions_revoked':True}
