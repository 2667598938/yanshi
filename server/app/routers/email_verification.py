"""Explicit current-email proof for existing accounts, never identity merging."""
import secrets
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel,ConfigDict,Field,SecretStr
from ..database import begin_development_transaction
from ..deps import audit,clock,get_current_user,get_db
from ..errors import ApiError,ok
from ..models import UserVerifiedEmail
from ..serializers import iso
from ..services.auth_binding import binding_actor
from ..services.security import verify_password
from ..services.email_jobs import recipient_hint
from ..services.transient import deliver,digest

router=APIRouter(prefix='/api/v1/auth/email-verification',tags=['account-security'])
TTL=300


class SendInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    password:SecretStr=Field(min_length=1,max_length=72)


class ConfirmInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    code:str=Field(pattern=r'^[0-9]{6}$')


def context(user,claims):
    return {'purpose':'current-email-verification','version':1,'user_id':user.id,'email':user.email,
            'sid':claims['sid'],'token_version':user.token_version}


def key(proof):return 'verified-email-code:'+str(proof['user_id'])+':'+proof['sid']


def status(db,user):
    row=db.get(UserVerifiedEmail,user.id)
    verified=bool(row and row.email==user.email)
    return {'email_hint':recipient_hint(user.email),'verified':verified,'verified_at':iso(row.verified_at) if verified else None}


@router.get('')
def read(response:Response,user=Depends(get_current_user),db=Depends(get_db)):
    response.headers['Cache-Control']='no-store'
    return ok(status(db,user))


@router.post('/send-code')
def send(body:SendInput,request:Request,response:Response,db=Depends(get_db)):
    # No independent transient-store write while this connection holds a read snapshot.
    user,claims=binding_actor(request,db,require_access=True)
    proof=context(user,claims);password_hash=user.password_hash
    db.rollback()
    store=request.app.state.transient
    store.limit('email-proof-password:'+str(proof['user_id']),5,300)
    store.limit('email-proof-ip:'+request.client.host,20,3600)
    if not verify_password(body.password.get_secret_value(),password_hash):
        raise ApiError(400,40001,'当前密码验证失败，邮箱验证状态未改变')
    store.limit('email-proof-send:'+str(proof['user_id']),1,60)
    store.limit('email-proof-day:'+str(proof['user_id']),10,86400)
    code=f'{secrets.randbelow(1000000):06}'
    store.set_challenge(key(proof),digest(code),proof,TTL)
    deliver(request.app.state.settings,proof['email'],'研时 · 当前邮箱验证',
            f'你的邮箱验证验证码是 {code}，5 分钟内有效。请在发起验证的账号会话中填写；如非本人操作请忽略。')
    response.headers['Cache-Control']='no-store'
    return ok({'sent':True,'email_hint':recipient_hint(proof['email']),'expires_in':TTL})


@router.post('/confirm')
def confirm(body:ConfirmInput,request:Request,response:Response,db=Depends(get_db)):
    begin_development_transaction(db)
    user,claims=binding_actor(request,db,require_access=True)
    proof=context(user,claims)
    if not request.app.state.transient.verify_in_transaction(db,key(proof),digest(body.code),5,context=proof):
        db.commit()
        raise ApiError(400,40001,'验证码错误、过期或已失效，请重新申请')
    row=db.get(UserVerifiedEmail,user.id)
    if row is None:row=UserVerifiedEmail(user_id=user.id);db.add(row)
    row.email=user.email;row.verified_at=clock(request);row.token_version=user.token_version
    audit(db,request,'auth.verify_current_email',user_id=user.id,detail='current-email-code')
    db.commit()
    response.headers['Cache-Control']='no-store'
    return ok(status(db,user))
