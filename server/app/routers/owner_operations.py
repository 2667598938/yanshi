"""Real Owner workflows reusing existing review transactions without learner impersonation."""
from dataclasses import dataclass
from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Query
from sqlalchemy import select
from pydantic import BaseModel,ConfigDict,Field,StrictBool
from typing import Literal

from ..database import begin_development_transaction
from ..deps import get_db
from ..errors import ApiError, ok
from ..models import AdminPrincipal, AdminSession, AdminSecurityEvent, Audit, EmailJob, Message, User
from ..schemas.account import FeatureRequestReview
from ..serializers import iso
from ..services.owner_security import require_owner
from ..time import utcnow
from ..services import email_jobs
from . import admin, resource_review
from .owner_auth import enabled

router=APIRouter(prefix='/api/v1/owner/operations',tags=['owner-operations'])


@dataclass(frozen=True)
class IndependentActor:
    # Old nullable user-actor columns stay empty; the Owner receipt is authoritative.
    id: None = None


def operations_owner(request: Request, owner=Depends(require_owner)):
    if not request.app.state.settings.owner_operations_enabled:
        raise ApiError(404,40401,'Owner 运营入口未开放')
    return owner


def current_writer(request: Request, owner=Depends(operations_owner),db=Depends(get_db)):
    enabled(request)
    principal,session=owner
    principal_id,session_id,version=principal.id,session.id,session.credential_version
    db.rollback()
    begin_development_transaction(db)
    principal=db.scalar(select(AdminPrincipal).where(AdminPrincipal.id==principal_id).with_for_update())
    session=db.get(AdminSession,session_id,populate_existing=True)
    now=utcnow()
    if (not principal or principal.status!='active' or principal.credential_version!=version
            or not session or session.principal_id!=principal_id or session.revoked_at
            or session.expires_at<=now or session.credential_version!=version):
        raise ApiError(401,40101,'Owner 会话已失效，请重新登录')
    if now-session.mfa_at>timedelta(seconds=300):
        raise ApiError(403,40301,'处理待办需要近期二次验证，请在当前页面重新验证')
    return IndependentActor()


def with_receipt(request,result):
    # Shared handlers commit audit + Owner receipt in their business transaction.
    receipt=getattr(request.state,'owner_receipt_id',None)
    if not receipt: raise RuntimeError('Owner workflow missing security receipt')
    return ok({'result':result['data'],'receipt_id':receipt})


@router.get('/work-queue')
def queue(owner=Depends(operations_owner),db=Depends(get_db)):
    return admin.work_queue(db=db)


@router.get('/requests')
def requests(owner=Depends(operations_owner),db=Depends(get_db)):
    return admin.list_requests(status='pending',db=db)


@router.post('/requests/{request_id}/review')
def review_request(request_id:int,body:FeatureRequestReview,request:Request,
                   actor=Depends(current_writer),db=Depends(get_db)):
    return with_receipt(request,admin.review_request(request_id,body,request,db=db,admin=actor))


@router.get('/resources')
def resources(after_id:int=Query(default=0,ge=0),owner=Depends(operations_owner),db=Depends(get_db)):
    return resource_review.queue(status='pending',after_id=after_id,db=db)


@router.post('/resources/{resource_id}/review')
def review_resource(resource_id:int,body:resource_review.ReviewInput,request:Request,
                    actor=Depends(current_writer),db=Depends(get_db)):
    return with_receipt(request,resource_review.review(resource_id,body,request,user=actor,db=db))


@router.get('/receipts')
def receipts(before:str|None=None,owner=Depends(operations_owner),db=Depends(get_db)):
    principal,_=owner
    query=select(AdminSecurityEvent,Audit).join(Audit,Audit.id==AdminSecurityEvent.audit_log_id).where(AdminSecurityEvent.principal_id==principal.id)
    # Business audit IDs give stable ordering without exposing other Owners' details.
    if before:
        anchor=db.get(AdminSecurityEvent,before)
        if not anchor or anchor.principal_id!=principal.id or anchor.audit_log_id is None:
            raise ApiError(400,40001,'回执游标无效')
        query=query.where(Audit.id<anchor.audit_log_id)
    rows=db.execute(query.order_by(Audit.id.desc()).limit(21)).all()
    return ok({'items':[{'id':event.id,'action':event.action,'target_user_id':audit.user_id,
                        'created_at':iso(event.created_at)} for event,audit in rows[:20]],
               'next':rows[19][0].id if len(rows)>20 else None})


class EmailRetryInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    expected_revision:str=Field(pattern=r'^[a-f0-9]{64}$')
    confirm_send:StrictBool


@router.get('/email-jobs')
def email_queue(request:Request,status:Literal['all','failed','retry','pending','sending','sent','cancelled']='failed',
                before_id:int|None=Query(default=None,ge=1),owner=Depends(operations_owner),db=Depends(get_db)):
    query=select(EmailJob,User,Message).outerjoin(User,User.id==EmailJob.user_id).outerjoin(Message,Message.id==EmailJob.message_id)
    if status!='all':query=query.where(EmailJob.status==status)
    if before_id is not None:query=query.where(EmailJob.id<before_id)
    rows=db.execute(query.order_by(EmailJob.id.desc()).limit(51)).all()
    settings=request.app.state.settings
    mode='smtp' if settings.smtp_host else 'local_test' if settings.environment in ('test','development') else 'unconfigured'
    return ok({'delivery_mode':mode,'items':[{'id':row.id,'user_id':row.user_id,
        'recipient_hint':email_jobs.recipient_hint(row.recipient),
        'category':message.kind if message and message.kind in ('system','apply','vip','content') else 'system',
        'status':row.status,'attempts':row.attempts,'error':email_jobs.error_summary(row.last_error),
        'next_attempt_at':iso(row.next_attempt_at),'sent_at':iso(row.sent_at),
        'revision':email_jobs.revision(row,settings.owner_jwt_secret),
        'can_retry':bool(row.status in ('failed','retry') and user and user.status!='deleted' and message),
        'retry_blocked_reason':'账号已注销或不存在' if not user or user.status=='deleted' else '原通知记录缺失' if not message else '',
        } for row,user,message in rows[:50]],'next_before_id':rows[49][0].id if len(rows)>50 else None})


def email_writer(job_id:int,request:Request,owner=Depends(operations_owner),db=Depends(get_db)):
    principal_id=owner[0].id
    db.rollback()
    # Limit before taking the business write lock: the store uses its own DB transaction.
    store=request.app.state.transient
    store.limit('owner-email-retry-principal:'+principal_id,5,300)
    store.limit('owner-email-retry-job:'+str(job_id),3,3600)
    return current_writer(request,owner,db)


@router.post('/email-jobs/{job_id}/retry')
def retry_email(job_id:int,body:EmailRetryInput,request:Request,actor=Depends(email_writer),db=Depends(get_db)):
    if body.confirm_send is not True:raise ApiError(400,40001,'请明确确认重新排队；这可能触发通知邮件发送')
    result=email_jobs.requeue(db,request,job_id,body.expected_revision)
    db.commit()
    return with_receipt(request,ok(result))
