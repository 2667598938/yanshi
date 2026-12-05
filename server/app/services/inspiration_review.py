"""Version proof and narrow image authority for submitted inspiration content."""
import hashlib
import hmac
import json
from sqlalchemy import select
from ..models import Inspiration,Attachment
from ..errors import ApiError
from ..serializers import iso


def revision(row,secret):
    fields=(row.id,row.user_id,row.content,row.image_key,row.status,row.review_note,row.reviewed_by,
            iso(row.created_at),iso(row.reviewed_at))
    return hmac.new(secret.encode(),('inspiration-review:'+json.dumps(fields,ensure_ascii=False)).encode(),hashlib.sha256).hexdigest()


def locked_item(db,request,iid,expected):
    row=db.scalar(select(Inspiration).where(Inspiration.id==iid).with_for_update().execution_options(populate_existing=True))
    if not row:raise ApiError(404,40401,'投稿不存在')
    if not hmac.compare_digest(revision(row,request.app.state.settings.owner_jwt_secret),expected):
        raise ApiError(409,40902,'投稿已变化，请刷新并重新确认')
    return row


def image_attachment(db,row):
    attachment=db.scalar(select(Attachment).where(Attachment.object_key==row.image_key,
        Attachment.uploader_id==row.user_id,Attachment.biz_type=='inspiration',Attachment.deleted_at.is_(None))) if row.image_key else None
    if not attachment:raise ApiError(404,40401,'投稿配图不存在或无权查看')
    return attachment
