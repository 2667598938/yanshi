"""Owner publication commands: existing records, version checks, durable replay receipts."""
import hashlib
import json
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import select, update
from ..deps import audit
from ..errors import ApiError
from ..models import Announcement, AdminSecurityEvent, Audit
from ..serializers import iso


class Publication(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    reason:str=Field(min_length=5,max_length=300)
    confirm_exposure:StrictBool


class CreateAnnouncement(Publication):
    content:str=Field(min_length=1,max_length=1000)
    client_request_id:str=Field(pattern=r'^[a-f0-9]{32}$')


class ChangeAnnouncement(Publication):
    expected_revision:int=Field(ge=1)
    action:Literal['edit','enable','disable']
    content:str|None=Field(default=None,min_length=1,max_length=1000)


def projection(row):
    return dict(id=row.id,content=row.content,is_active=row.is_active,revision=row.revision,created_at=iso(row.created_at))


def listing(db,before_id=None):
    query=select(Announcement)
    if before_id is not None:query=query.where(Announcement.id<before_id)
    rows=db.scalars(query.order_by(Announcement.id.desc()).limit(51)).all()
    return dict(items=[projection(row) for row in rows[:50]],next_before_id=rows[49].id if len(rows)>50 else None)


def confirm(body):
    if body.confirm_exposure is not True:
        raise ApiError(400,40001,'请确认公告会直接影响所有访问者的公开展示')


def create(db,request,body):
    confirm(body)
    principal=request.state.owner_principal_id
    receipt_id=hashlib.sha256(('owner:announcement:create\0'+principal+'\0'+body.client_request_id).encode()).hexdigest()[:32]
    payload_hash=hashlib.sha256(json.dumps({'content':body.content,'reason':body.reason},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    previous=db.get(AdminSecurityEvent,receipt_id)
    if previous:
        record=db.get(Audit,previous.audit_log_id)
        if previous.principal_id!=principal or previous.action!='owner.announcement.create' or not record:
            raise ApiError(409,40902,'发布请求回执不可用，请人工核查')
        detail=json.loads(record.detail)
        if detail.get('payload_hash')!=payload_hash:
            raise ApiError(409,40902,'这次发布请求内容已变化，请先核查原发布结果')
        row=db.get(Announcement,detail['announcement_id'])
        if not row:raise ApiError(409,40902,'原公告已删除，不能重放发布')
        request.state.owner_receipt_id=receipt_id
        return {'announcement_id':row.id,'replayed':True}
    row=Announcement(content=body.content,created_by=None,is_active=True)
    db.add(row);db.flush()
    audit(db,request,'owner.announcement.create',detail=json.dumps({'announcement_id':row.id,'payload_hash':payload_hash,
        'client_request_id':body.client_request_id,'reason':body.reason},ensure_ascii=False),owner_receipt_id=receipt_id)
    return {'announcement_id':row.id,'replayed':False}


def change(db,request,announcement_id,body):
    confirm(body)
    row=db.scalar(select(Announcement).where(Announcement.id==announcement_id).with_for_update())
    if not row:raise ApiError(404,40401,'公告不存在')
    if row.revision!=body.expected_revision:raise ApiError(409,40902,'公告已变化，请刷新并对比最新内容后重试')
    before=projection(row)
    if body.action=='edit':
        if body.content is None:raise ApiError(400,40001,'修改公告必须提交正文')
        if body.content==row.content:raise ApiError(400,40001,'公告正文没有变化')
        values={'content':body.content}
    else:
        if body.content is not None:raise ApiError(400,40001,'上下架不能同时修改正文')
        active=body.action=='enable'
        if row.is_active==active:raise ApiError(409,40902,'公告展示状态已变化，请刷新核查')
        values={'is_active':active}
    values['revision']=row.revision+1
    changed=db.execute(update(Announcement).where(Announcement.id==row.id,Announcement.revision==body.expected_revision).values(**values)).rowcount
    if changed!=1:raise ApiError(409,40902,'公告已被其他操作修改')
    audit(db,request,'owner.announcement.'+body.action,detail=json.dumps({'announcement_id':row.id,'before':before,'after':values,'reason':body.reason},ensure_ascii=False))
    return {'announcement_id':row.id,'revision':values['revision']}
