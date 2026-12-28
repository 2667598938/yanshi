from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.deps import get_db
from app.models import (
    User,
)
from app.serializers import iso
from app.time import utcnow

router = APIRouter()


@router.get("/export")
def export_data(db=Depends(get_db)):
    users = [
        {
            "id": u.id,
            "email": u.contact_email,
            "nickname": u.nickname,
            "role": u.role,
            "status": u.status,
            "vip_until": iso(u.vip_until),
            "created_at": iso(u.created_at),
        }
        for u in db.scalars(select(User).order_by(User.id)).all()
    ]
    records = []  # 账号运维导出永不导出成员学习明细，管理员也没有隐私绕过。
    payload = {"exported_at": iso(utcnow()), "users": users, "records": records}
    return JSONResponse({"code": 0, "message": "ok", "data": payload})
