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


from ..deps import require_enabled_feature
from ..models import Inspiration
from ..services import inspiration_review
from ..schemas.community import InspirationReview,InspirationTakedown
from . import inspirations


class OwnerInspirationReview(InspirationReview):
    expected_revision:str=Field(pattern=r'^[a-f0-9]{64}$')


class OwnerInspirationTakedown(InspirationTakedown):
    expected_revision:str=Field(pattern=r'^[a-f0-9]{64}$')


def inspiration_owner(owner=Depends(operations_owner),feature=Depends(require_enabled_feature('inspiration'))):
    return owner


def inspiration_writer(request:Request,owner=Depends(inspiration_owner),db=Depends(get_db)):
    return current_writer(request,owner,db)


@router.get('/inspirations')
def inspiration_queue(request:Request,status:Literal['all','pending','approved','rejected','withdrawn','taken_down']='pending',
                      before_id:int|None=Query(default=None,ge=1),owner=Depends(inspiration_owner),db=Depends(get_db)):
    query=select(Inspiration,User).outerjoin(User,User.id==Inspiration.user_id)
    if status!='all':query=query.where(Inspiration.status==status)
    if before_id is not None:query=query.where(Inspiration.id<before_id)
    rows=db.execute(query.order_by(Inspiration.id.desc()).limit(51)).all()
    return ok({'items':[{'id':row.id,'user_id':row.user_id,'nickname':user.nickname if user else '账号不存在',
        'content':row.content,'has_image':bool(row.image_key),'status':row.status,
        'status_label':inspirations.STATUS_LABEL.get(row.status,'未知状态'),'review_note':row.review_note or '',
        'can_review':row.status=='pending' and bool(user),'can_publish':bool(user and user.status=='active'),'can_takedown':row.status=='approved' and bool(user),
        'revision':inspiration_review.revision(row,request.app.state.settings.owner_jwt_secret)} for row,user in rows[:50]],
        'next_before_id':rows[49][0].id if len(rows)>50 else None})


@router.post('/inspirations/{iid}/review')
def review_inspiration(iid:int,body:OwnerInspirationReview,request:Request,
                       actor=Depends(inspiration_writer),db=Depends(get_db)):
    row=inspiration_review.locked_item(db,request,iid,body.expected_revision)
    if not db.get(User,row.user_id):raise ApiError(400,40001,'投稿账号不存在，不能审核')
    if body.action=='approve' and row.image_key:inspiration_review.image_attachment(db,row)
    return with_receipt(request,inspirations.review_inspiration(iid,body,request,db=db,admin=actor))


@router.post('/inspirations/{iid}/takedown')
def take_down_inspiration(iid:int,body:OwnerInspirationTakedown,request:Request,
                         actor=Depends(inspiration_writer),db=Depends(get_db)):
    row=inspiration_review.locked_item(db,request,iid,body.expected_revision)
    if not db.get(User,row.user_id):raise ApiError(400,40001,'投稿账号不存在，不能处理')
    return with_receipt(request,inspirations.takedown_inspiration(iid,body,request,db=db,admin=actor))


@router.get('/inspirations/{iid}/image')
def inspiration_image(iid:int,request:Request,owner=Depends(inspiration_owner),db=Depends(get_db)):
    from fastapi.responses import FileResponse,Response
    from ..services.image_storage import ImageStorage
    row=db.get(Inspiration,iid)
    if not row:raise ApiError(404,40401,'投稿不存在')
    attachment=inspiration_review.image_attachment(db,row)
    storage=ImageStorage.for_attachment(request.app.state.settings,attachment)
    headers={'Cache-Control':'private, no-store','Referrer-Policy':'no-referrer'}
    if attachment.storage_backend=='local':
        path=storage.path(attachment.object_key)
        if not path.is_file():raise ApiError(404,40401,'投稿配图文件不存在')
        if path.stat().st_size>request.app.state.settings.image_max_bytes:raise ApiError(413,41301,'投稿配图超过读取限制')
        return FileResponse(path,media_type='image/jpeg',headers=headers)
    return Response(storage.read_private(attachment.object_key),media_type='image/jpeg',headers=headers)


from typing import Annotated
from fastapi import Path
from ..services import member_operations


class MemberOperationInput(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    expected_revision:str=Field(pattern=r'^[a-f0-9]{64}$')
    action:Literal['ban','unban','revoke_sessions']
    reason:str=Field(min_length=5,max_length=300)
    confirm_sessions:StrictBool


@router.get('/members')
def member_directory(request:Request,q:str=Query(default='',max_length=254),
                     status:Literal['all','active','banned','deleted']='all',
                     after_id:int=Query(default=0,ge=0,le=2**63-1),
                     owner=Depends(operations_owner),db=Depends(get_db)):
    from sqlalchemy import or_
    query=select(User).where(User.id>after_id)
    if status!='all':query=query.where(User.status==status)
    text=q.strip()
    if text:
        match=or_(User.nickname.icontains(text,autoescape=True),User.email.icontains(text,autoescape=True))
        if text.isascii() and text.isdigit() and len(text)<=19 and int(text)<=2**63-1:match=or_(match,User.id==int(text))
        query=query.where(match)
    rows=db.scalars(query.order_by(User.id).limit(51)).all()
    return ok({'items':[member_operations.payload(row,request.app.state.settings) for row in rows[:50]],
               'next_after_id':rows[49].id if len(rows)>50 else None})


@router.post('/members/{uid}/actions')
def member_operation(uid:Annotated[int,Path(ge=1,le=2**63-1)],body:MemberOperationInput,request:Request,
                     actor=Depends(current_writer),db=Depends(get_db)):
    if body.confirm_sessions is not True:raise ApiError(400,40001,'请明确确认此操作会撤销目标学习账号的全部登录会话')
    result=member_operations.apply(db,request,uid,body)
    db.commit()
    return with_receipt(request,ok(result))


# Announcements retain the existing table and public plain-text projection.
from ..services import announcement_operations


@router.get('/announcements')
def owner_announcements(before_id:int|None=Query(default=None,ge=1),owner=Depends(operations_owner),db=Depends(get_db)):
    return ok(announcement_operations.listing(db,before_id))


@router.post('/announcements')
def owner_create_announcement(body:announcement_operations.CreateAnnouncement,request:Request,
                              actor=Depends(current_writer),db=Depends(get_db)):
    result=announcement_operations.create(db,request,body)
    db.commit()
    return with_receipt(request,ok(result))


@router.post('/announcements/{announcement_id}/actions')
def owner_change_announcement(announcement_id:int,body:announcement_operations.ChangeAnnouncement,request:Request,
                              actor=Depends(current_writer),db=Depends(get_db)):
    result=announcement_operations.change(db,request,announcement_id,body)
    db.commit()
    return with_receipt(request,ok(result))
