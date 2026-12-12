"""图片处理与附件编排（私有学习图片：无审核，统一转 JPEG，按用户配额）。"""

import contextlib
import json
import secrets
import tempfile
import threading
import warnings
from datetime import timedelta
from pathlib import Path

from PIL import Image, ImageOps
from sqlalchemy import func, or_, select

from ..errors import ApiError
from ..models import (
    AIConversation,
    AIMessage,
    Attachment,
    Inspiration,
    LearningRecord,
    School,
    SupportMessage,
    SupportTicket,
    User,
)
from ..models.operations import CommerceManualOrder, OperationContact
from ..time import utcnow
from .schools import visible_schools

Image.MAX_IMAGE_PIXELS = 4096 * 4096
PROCESS_SLOTS = threading.BoundedSemaphore(2)
FORMATS = {
    "JPEG": ("image/jpeg", {".jpg", ".jpeg"}),
    "PNG": ("image/png", {".png"}),
    "WEBP": ("image/webp", {".webp"}),
}
AVATAR_SIZE = 512
MAX_EDGE = 2048


def transform(upload, *, avatar, max_bytes):
    """读取上传图片，校验后统一转为 JPEG；头像居中裁剪为方形。返回 (file,size,w,h)。"""
    if not PROCESS_SLOTS.acquire(timeout=1):
        raise ApiError(429, 42901, "图片正在处理中，请稍后重试")
    result = None
    try:
        upload.file.seek(0, 2)
        size = upload.file.tell()
        upload.file.seek(0)
        if size <= 0 or size > max_bytes:
            raise ApiError(400, 40001, "图片为空或超出大小限制")
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(upload.file) as probe:
                if probe.format not in FORMATS:
                    raise ValueError("bad format")
                mime, suffixes = FORMATS[probe.format]
                if (
                    upload.content_type != mime
                    or Path(upload.filename or "").suffix.lower() not in suffixes
                ):
                    raise ValueError("bad mime/ext")
                if min(probe.size) < 1 or max(probe.size) > 4096:
                    raise ValueError("bad dims")
                probe.verify()
            upload.file.seek(0)
            with Image.open(upload.file) as original:
                image = ImageOps.exif_transpose(original)
                image.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
                if avatar:
                    image = ImageOps.fit(
                        image, (AVATAR_SIZE, AVATAR_SIZE), Image.Resampling.LANCZOS
                    )
                if image.mode in ("RGBA", "LA") or (
                    image.mode == "P" and "transparency" in image.info
                ):
                    rgba = image.convert("RGBA")
                    flat = Image.new("RGB", rgba.size, "white")
                    flat.paste(rgba, mask=rgba.getchannel("A"))
                    image = flat
                else:
                    image = image.convert("RGB")
                result = tempfile.SpooledTemporaryFile(max_size=64 * 1024, mode="w+b")  # noqa: SIM115 - returned to caller
                image.save(result, format="JPEG", quality=88)
                size = result.tell()
                result.seek(0)
                return result, size, image.width, image.height
    except ApiError:
        raise
    except Exception:
        if result:
            result.close()
        raise ApiError(400, 40001, "图片无效；仅接受 JPG/PNG/WebP，边长不超过 4096") from None
    finally:
        PROCESS_SLOTS.release()


def used_bytes(db, user_id, *, lock=False):
    # Deleted metadata is charged until its physical object has been removed.
    if lock:
        return sum(
            db.scalars(
                select(Attachment.size_bytes)
                .where(Attachment.uploader_id == user_id)
                .with_for_update()
            ).all()
        )
    value = db.scalar(
        select(func.coalesce(func.sum(Attachment.size_bytes), 0)).where(
            Attachment.uploader_id == user_id
        )
    )
    return int(value or 0)


def can_view(row, user, db=None):
    if row.deleted_at:
        return False
    if row.biz_type == "ops":
        return True  # 运营二维码/客服图片是公开素材，仅允许查看，不允许改写。
    if row.biz_type == "proof":
        if row.uploader_id == user.id or user.role == "admin":
            return True
        if db is None:
            return False
        # 客服在工单中的回复图片，需要让该工单的提交者查看。
        for ids in db.scalars(
            select(SupportMessage.attachment_ids)
            .join(SupportTicket, SupportTicket.id == SupportMessage.ticket_id)
            .where(SupportTicket.user_id == user.id, SupportMessage.internal == 0)
        ).all():
            for item in ids or []:
                with contextlib.suppress(TypeError, ValueError):
                    if int(item) == row.id:
                        return True
        return False
    if row.uploader_id == user.id:
        return True
    if row.biz_type in {"mistake", "ai"}:
        if row.biz_type == "ai" or db is None:
            return False
        from ..models import LearningRecord, User
        from .group import can_read

        if not can_read(db, user, db.get(User, row.uploader_id)):
            return False
        for record in db.scalars(
            select(LearningRecord).where(
                LearningRecord.user_id == row.uploader_id, LearningRecord.deleted == 0
            )
        ).all():
            value = json.loads(record.body)
            if value.get("type") == "mistake" and row.object_key in [
                *value.get("images", []),
                *value.get("answerImages", []),
            ]:
                return True
        return False
    if row.biz_type == "inspiration" and db is not None:
        if user.role == "admin":
            return True  # 管理员必须能查看待审配图；不扩大学习图片权限。
        return (
            db.scalar(
                select(Inspiration.id)
                .where(
                    Inspiration.image_key == row.object_key,
                    Inspiration.status == "approved",
                )
                .limit(1)
            )
            is not None
        )
    if row.biz_type == "school" and db is not None:
        return any(
            school.logo_key == row.object_key
            or row.object_key in json.loads(school.album_keys or "[]")
            for school in db.scalars(visible_schools(user.id))
        )
    if user.role == "admin" and row.biz_type == "inspiration":
        return True
    return row.biz_type == "avatar"  # 头像在自习室互相可见，其余仅本人


def create_attachment(db, settings, user, biz_type, processed, size, width, height):
    from ..database import begin_development_transaction

    if (
        db.get_bind().dialect.name == "sqlite"
        and not db.connection().connection.driver_connection.in_transaction
    ):
        begin_development_transaction(db)
    db.scalar(select(User).where(User.id == user.id).with_for_update())
    if used_bytes(db, user.id, lock=True) + size > settings.storage_quota_bytes:
        raise ApiError(403, 40301, "图片存储配额不足（每人 200MB）")
    key = f"{biz_type}/{user.id}/{secrets.token_hex(16)}.jpg"
    row = Attachment(
        object_key=key,
        storage_backend=settings.image_storage,
        uploader_id=user.id,
        biz_type=biz_type,
        content_type="image/jpeg",
        size_bytes=size,
        width=width,
        height=height,
        created_at=utcnow(),
    )
    db.add(row)
    db.flush()
    return row


def mark_deleted(row):
    if not row.deleted_at:
        row.deleted_at = utcnow()


def purge_deleted_attachments(session_factory, settings, limit=100):
    """Retry physical deletion before releasing quota; active attachments are excluded."""
    from .image_storage import ImageStorage

    with session_factory() as db:
        rows = db.scalars(
            select(Attachment)
            .where(Attachment.deleted_at.is_not(None))
            .order_by(Attachment.id)
            .limit(limit)
        ).all()
        purged = 0
        for row in rows:
            try:
                ImageStorage.for_attachment(settings, row).delete(row.object_key)
            except (ApiError, OSError):
                continue
            db.delete(row)
            purged += 1
        db.commit()
        return purged


ORPHAN_GRACE_HOURS = 24


def referenced_keys(db, user_id):
    """仍在题目、相册、聊天、头像、励志投稿中被引用的本人附件 key。"""
    keys = set()
    user = db.get(User, user_id)
    if user and user.avatar_key:
        keys.add(user.avatar_key)
    for record in db.scalars(
        select(LearningRecord).where(LearningRecord.user_id == user_id, LearningRecord.deleted == 0)
    ).all():
        try:
            body = json.loads(record.body or "{}")
        except (TypeError, ValueError):
            continue
        if body.get("type") == "mistake":
            keys.update(key for key in body.get("images", []) if key)
            keys.update(key for key in body.get("answerImages", []) if key)
    schools_with_references = select(School).where(
        or_(School.owner_id == user_id, School.owner_id.is_(None))
    )
    for school in db.scalars(schools_with_references):
        if school.logo_key:
            keys.add(school.logo_key)
        with contextlib.suppress(TypeError, ValueError):
            keys.update(key for key in json.loads(school.album_keys or "[]") if key)
    for row in db.scalars(select(Inspiration).where(Inspiration.user_id == user_id)).all():
        if row.image_key:
            keys.add(row.image_key)
    ticket_ids = [
        int(item)
        for ids in db.scalars(
            select(SupportTicket.attachment_ids).where(SupportTicket.user_id == user_id)
        ).all()
        for item in (ids or [])
    ]
    if ticket_ids:
        keys.update(
            db.scalars(select(Attachment.object_key).where(Attachment.id.in_(ticket_ids))).all()
        )
    message_ids = [
        int(item)
        for ids in db.scalars(
            select(SupportMessage.attachment_ids).where(SupportMessage.author_id == user_id)
        ).all()
        for item in (ids or [])
    ]
    if message_ids:
        keys.update(
            db.scalars(select(Attachment.object_key).where(Attachment.id.in_(message_ids))).all()
        )
    for image_keys in db.scalars(
        select(AIMessage.image_keys)
        .join(AIConversation, AIConversation.id == AIMessage.conversation_id)
        .where(AIConversation.user_id == user_id)
    ).all():
        with contextlib.suppress(TypeError, ValueError):
            keys.update(key for key in json.loads(image_keys or "[]") if key)
    # A submitted proof stays referenced in every order state, including closed
    # history. Contact snapshots belong to buyers, not to the QR uploader.
    candidates = set(
        db.scalars(
            select(Attachment.object_key).where(
                Attachment.uploader_id == user_id, Attachment.deleted_at.is_(None)
            )
        )
    ) - keys
    if candidates:
        # Disabled contacts may be enabled again. Do not infer their retention
        # from visibility or assume the QR uploader was the purchaser.
        keys.update(key for key in db.scalars(select(OperationContact.qr_key)) if key in candidates)
        candidates.difference_update(keys)
    if candidates:
        # Cross-account snapshots can outlive the contact or its current image.
        # Stream reference columns only, never notes, receipt bytes or identities.
        refs = select(
            CommerceManualOrder.proof_keys, CommerceManualOrder.contact_snapshot
        ).execution_options(yield_per=256)
        for proofs, contacts in db.execute(refs):
            matched = {key for key in proofs or [] if isinstance(key, str) and key in candidates}
            for contact in contacts or []:
                key = contact.get("qr_key") if isinstance(contact, dict) else None
                if isinstance(key, str) and key in candidates:
                    matched.add(key)
            keys.update(matched)
            candidates.difference_update(matched)
            if not candidates:
                break
    return keys


def orphan_attachments(db, user_id, *, grace_hours=ORPHAN_GRACE_HOURS):
    cutoff = utcnow() - timedelta(hours=grace_hours)
    used = referenced_keys(db, user_id)
    rows = db.scalars(
        select(Attachment).where(Attachment.uploader_id == user_id, Attachment.deleted_at.is_(None))
    ).all()
    return [row for row in rows if row.object_key not in used and row.created_at <= cutoff]


def storage_summary(db, user_id, quota_bytes, *, grace_hours=ORPHAN_GRACE_HOURS):
    used = used_bytes(db, user_id)
    orphans = orphan_attachments(db, user_id, grace_hours=grace_hours)
    return {
        "used_bytes": used,
        "quota_bytes": int(quota_bytes),
        "orphan_count": len(orphans),
        "orphan_bytes": sum(int(row.size_bytes or 0) for row in orphans),
        "grace_hours": grace_hours,
    }
