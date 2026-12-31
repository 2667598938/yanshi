"""图片处理与附件编排（私有学习图片：无审核，统一转 JPEG，按用户配额）。"""

import contextlib
import hashlib
import html
import json
import re
import secrets
import tempfile
import threading
from datetime import timedelta
from urllib.parse import parse_qs

from sqlalchemy import func, or_, select, update

from ..errors import ApiError
from ..models import (
    AIConversation,
    AIMessage,
    Attachment,
    AttachmentWrite,
    CommerceManualOrder,
    HelpArticle,
    HelpArticleRevision,
    Inspiration,
    LearningRecord,
    MarketingCampaign,
    Notice,
    OperationContact,
    School,
    SiteThemeVersion,
    SupportMessage,
    SupportTicket,
    User,
)
from ..time import utcnow
from .image_codecs import attachment_jpeg
from .image_storage import KEY_RE, ImageStorage
from .image_storage import storage_location as _location
from .schools import visible_schools

PROCESS_SLOTS = threading.BoundedSemaphore(2)


def transform(upload, *, avatar, max_bytes, mistake_slot=None):
    """读取上传图片，校验后统一转为 JPEG；头像居中裁剪为方形。可选计算错题图片的重试标识。"""
    if not PROCESS_SLOTS.acquire(timeout=1):
        raise ApiError(429, 42901, "图片正在处理中，请稍后重试")
    result = None
    try:
        upload.file.seek(0, 2)
        size = upload.file.tell()
        upload.file.seek(0)
        if size <= 0 or size > max_bytes:
            raise ApiError(400, 40001, "图片为空或超出大小限制")
        data = upload.file.read(max_bytes + 1)
        if len(data) != size:
            raise ValueError("incomplete upload")
        fingerprint = None
        if mistake_slot:
            # Hash the original bounded input, not a re-encoded JPEG. Identical
            # dimensions or lossy output need not imply identical submissions.
            slot = mistake_slot.encode("utf-8")
            digest = hashlib.sha256(len(slot).to_bytes(4, "big") + slot)
            digest.update(data)
            fingerprint = digest.hexdigest()
        jpeg, width, height = attachment_jpeg(
            data, upload.filename, upload.content_type, avatar=avatar
        )
        result = tempfile.SpooledTemporaryFile(max_size=64 * 1024, mode="w+b")  # noqa: SIM115 - returned to caller
        result.write(jpeg)
        result.seek(0)
        return result, len(jpeg), width, height, fingerprint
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
                .order_by(Attachment.id)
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
        # Room consent never grants access to the original private attachment.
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


def _write_transaction(db):
    from ..database import begin_development_transaction

    if (
        db.get_bind().dialect.name == "sqlite"
        and not db.connection().connection.driver_connection.in_transaction
    ):
        begin_development_transaction(db)


def _check_upload(db, settings, user, size, fingerprint):
    _write_transaction(db)
    # Serialize quota checks while allowing a writer holding an image lock to
    # finish a foreign key check on the uploader (e.g. a help revision).
    owner = db.scalar(
        select(User.id)
        .where(
            User.id == user.id, User.status == "active", User.token_version == user.token_version
        )
        .with_for_update(key_share=True)
    )
    if owner is None:
        raise ApiError(403, 40301, "当前账号状态不能上传")
    if fingerprint is not None:
        prior = db.scalar(
            select(Attachment)
            .where(
                Attachment.uploader_id == user.id,
                Attachment.biz_type == "mistake",
                Attachment.mistake_fingerprint == fingerprint,
            )
            .with_for_update()
        )
        if prior is not None:
            if prior.deleted_at:
                raise ApiError(409, 40901, "旧图片正在清理，请稍后重试")
            ImageStorage.for_attachment(settings, prior)
            # A previously detached slot may be used again after a long absence.
            if not prior.mistake_pending and prior.object_key not in referenced_keys(db, user.id):
                prior.mistake_pending = True
            return prior
    if used_bytes(db, user.id, lock=True) + size > settings.storage_quota_bytes:
        raise ApiError(403, 40301, "图片存储配额不足（每人 200MB）")
    return None


def _check_local_root(db, location):
    # A single archive can represent only one verified local root. Serialize
    # first-writer selection across accounts, until the intent commit (no I/O).
    # SQLite already holds BEGIN IMMEDIATE from _check_upload.
    if db.get_bind().dialect.name == "postgresql":
        db.execute(select(func.pg_advisory_xact_lock(0x5953, 0x4154)))  # YS / AT

    # One snapshot must cover both sides of an intent -> receipt commit.
    # Use bounded index ranges, excluding historical NULL locations.
    conflicts = [
        select(1).where(model.storage_backend == "local", bound).exists()
        for model in (Attachment, AttachmentWrite)
        for bound in (model.location_tag < location, model.location_tag > location)
    ]
    if db.scalar(select(or_(*conflicts))):
        raise ApiError(503, 50301, "本地附件位置已变化，请核对原目录或恢复经校验的备份")


def create_attachment(db, settings, user, biz_type, size, width, height, fingerprint):
    """Commit a write intent first. Only the route can commit a visible receipt."""
    prior = _check_upload(db, settings, user, size, fingerprint)
    if prior is not None:
        return prior, False
    key = f"{biz_type}/{user.id}/{secrets.token_hex(16)}.jpg"
    backend = settings.image_storage
    location = _location(settings, backend)
    if backend == "local":
        _check_local_root(db, location)
    db.add(
        AttachmentWrite(
            object_key=key,
            storage_backend=backend,
            location_tag=location,
            retry_at=utcnow() + timedelta(hours=24),
        )
    )
    db.commit()

    # The first commit released the account lock. Check again before charging or
    # writing. Hold the journal lock through storage.save and the final commit.
    prior = _check_upload(db, settings, user, size, fingerprint)
    intent = db.get(AttachmentWrite, key, with_for_update=True, populate_existing=True)
    if (
        intent is None
        or settings.image_storage != backend
        or intent.location_tag != _location(settings, backend)
    ):
        raise ApiError(409, 40901, "上传环境已变化，请重试")
    db.delete(intent)
    if prior is not None:
        return prior, False
    row = Attachment(
        object_key=key,
        mistake_fingerprint=fingerprint,
        mistake_pending=fingerprint is not None,
        storage_backend=backend,
        location_tag=intent.location_tag,
        uploader_id=user.id,
        biz_type=biz_type,
        content_type="image/jpeg",
        size_bytes=size,
        width=width,
        height=height,
        created_at=utcnow(),
    )
    db.add(row)
    # This transaction includes deleting the intent. A failed PUT, rollback or
    # hard exit leaves the committed intent visible and the receipt invisible.
    db.flush()
    return row, True


def recover_interrupted_writes(session_factory, settings, limit=100):
    """Reap only expired write intents. Never scan or delete other storage keys."""
    recovered = 0
    cutoff = utcnow()
    for _ in range(limit):
        with session_factory() as db:
            _write_transaction(db)
            intent = db.scalar(
                select(AttachmentWrite)
                .where(AttachmentWrite.retry_at <= cutoff)
                .order_by(AttachmentWrite.retry_at, AttachmentWrite.object_key)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if intent is None:
                break
            key = intent.object_key
            if db.scalar(select(Attachment.id).where(Attachment.object_key == key)) is not None:
                # Even a stale duplicate intent must never remove a committed attachment.
                db.delete(intent)
            else:
                try:
                    ImageStorage.for_attachment(settings, intent, require_location=True).delete(key)
                except (ApiError, OSError):
                    # Keep the recovery entry and let other pending keys proceed.
                    intent.retry_at = utcnow() + timedelta(hours=1)
                else:
                    db.delete(intent)
                    recovered += 1
            db.commit()
    return recovered


def mark_deleted(row):
    if not row.deleted_at:
        row.deleted_at = utcnow()
        row.mistake_fingerprint = None
        row.mistake_pending = False


def purge_marked(db, settings, *, keys=None, limit=100):
    """Only process committed tombstones. A crash leaves a retryable, charged row."""
    purged, freed, _ = _purge_page(db, settings, keys, limit, None)
    return purged, freed


def _purge_page(db, settings, keys, limit, after_id):
    _write_transaction(db)
    query = select(Attachment).where(
        Attachment.deleted_at.is_not(None), Attachment.biz_type != "ops"
    )
    if after_id is not None:
        query = query.where(Attachment.id > after_id)
    if keys is not None:
        query = query.where(Attachment.object_key.in_(keys))
    rows = db.scalars(
        query.order_by(Attachment.id)
        .limit(limit)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    # Pre-upgrade tombstones may still have references. Do not destroy their bytes.
    shared = shared_reference_keys(db) if rows else set()
    used = {
        uid: referenced_keys(db, uid, shared=shared) for uid in {row.uploader_id for row in rows}
    }
    purged = freed = 0
    for row in rows:
        if row.object_key in used[row.uploader_id]:
            continue
        try:
            ImageStorage.for_attachment(settings, row, require_location=True).delete(row.object_key)
        except (ApiError, OSError):
            continue
        db.delete(row)
        freed += int(row.size_bytes or 0)
        purged += 1
    last_id = rows[-1].id if rows and len(rows) == limit else None
    db.commit()
    return purged, freed, last_id


def purge_deleted_attachments(session_factory, settings, limit=100):
    with session_factory() as db:
        # Advance past retained or failed rows, releasing locks between pages.
        after_id = None
        total = 0
        while limit is None or total < limit:
            remaining = None if limit is None else limit - total
            count, _, after_id = _purge_page(db, settings, None, remaining, after_id)
            total += count
            if after_id is None:
                break
        return total


ORPHAN_GRACE_HOURS = 24


def lock_cleanup_actor(db, user_id):
    # PostgreSQL FOR NO KEY UPDATE serializes cleanup with uploads and sync,
    # but lets a ticket already holding an image lock validate its user FK.
    if db.get_bind().dialect.name == "postgresql":
        db.scalar(select(User.id).where(User.id == user_id).with_for_update(key_share=True))


def lock_attachments(db, *, keys=(), ids=(), owner_id=None):
    """Serialize business submissions with deletion, in the same order as reclaim."""
    _write_transaction(db)
    query = select(Attachment).where(or_(Attachment.object_key.in_(keys), Attachment.id.in_(ids)))
    if owner_id is not None:
        query = query.where(Attachment.uploader_id == owner_id, Attachment.deleted_at.is_(None))
    return db.scalars(
        query.order_by(Attachment.id).with_for_update().execution_options(populate_existing=True)
    ).all()


def invalid_image_keys(db, keys, kinds, *, owner_id=None):
    """Lock once in attachment order. Never expose individual invalid keys to clients."""
    if not keys:
        return set()
    rows = lock_attachments(db, keys=keys, owner_id=owner_id)
    valid = {row.object_key for row in rows if not row.deleted_at and row.biz_type in kinds}
    return set(keys) - valid


def require_images(db, keys, kinds, *, owner_id=None):
    if invalid_image_keys(db, keys, kinds, owner_id=owner_id):
        raise ApiError(400, 40001, "图片不存在、已删除或不属于指定用途")


def business_keys_in_use(db, user_id):
    # Keep every retained order's evidence, including cancelled and settled ones.
    keys = {
        key
        for items in db.scalars(
            select(CommerceManualOrder.proof_keys).where(CommerceManualOrder.user_id == user_id)
        )
        for key in items or []
    }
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
    return keys


def embedded_keys(content):
    """Recognize attachment viewer URLs in retained HTML, Markdown and theme URLs."""
    if not isinstance(content, str) or "/attachments/view?" not in content:
        return set()
    return {
        key
        for query in re.findall(r"""/attachments/view\?([^\s<>"')#]+)""", html.unescape(content))
        for key in parse_qs(query).get("key", [])
        if KEY_RE.fullmatch(key)
    }


def shared_reference_keys(db):
    """These links can outlive the uploader, content editor or current version."""
    keys = set()
    for article in (HelpArticle, HelpArticleRevision):
        for images, content in db.execute(select(article.image_keys, article.content)):
            keys.update(key for key in images or [] if isinstance(key, str))
            keys.update(embedded_keys(content))
    for image, content in db.execute(select(Notice.image_key, Notice.content)):
        if image:
            keys.add(image)
        keys.update(embedded_keys(content))
    for config in db.scalars(select(SiteThemeVersion.config)):
        if isinstance(config, dict):
            keys.update(embedded_keys(config.get("hero_image_url")))
    keys.update(db.scalars(select(OperationContact.qr_key).where(OperationContact.qr_key != "")))
    for contacts in db.scalars(select(CommerceManualOrder.contact_snapshot)):
        keys.update(
            item["qr_key"]
            for item in contacts or []
            if isinstance(item, dict) and isinstance(item.get("qr_key"), str) and item["qr_key"]
        )
    # Personal overrides can inherit catalog images uploaded by a different owner.
    for school in db.execute(select(School.logo_key, School.album_keys)):
        if school.logo_key:
            keys.add(school.logo_key)
        with contextlib.suppress(TypeError, ValueError):
            keys.update(key for key in json.loads(school.album_keys or "[]") if key)
    # Older campaigns could reference another uploader's non-ops images.
    # Protect these objects through cleanup and backup until the links are removed.
    for cover, banner in db.execute(
        select(MarketingCampaign.cover_key, MarketingCampaign.banner_key).where(
            or_(MarketingCampaign.cover_key != "", MarketingCampaign.banner_key != "")
        )
    ):
        keys.update(key for key in (cover, banner) if key)
    return keys


def referenced_keys(db, user_id, *, withdraw=None, shared=None):
    """Include every retained business reference, irrespective of upload category.

    Only the author may explicitly withdraw an avatar or inspiration image.
    Other references to that object still take precedence.
    """
    keys = shared_reference_keys(db) if shared is None else shared.copy()
    if withdraw != "avatar":
        avatar = db.scalar(select(User.avatar_key).where(User.id == user_id))
        if avatar:
            keys.add(avatar)
    for record in db.scalars(
        select(LearningRecord).where(LearningRecord.user_id == user_id, LearningRecord.deleted == 0)
    ).all():
        try:
            body = json.loads(record.body or "{}")
        except (TypeError, ValueError):
            continue
        if isinstance(body, dict) and body.get("type") == "mistake":
            for field in ("images", "answerImages"):
                images = body.get(field)
                if isinstance(images, list):
                    keys.update(key for key in images if isinstance(key, str))
    if withdraw != "inspiration":
        keys.update(db.scalars(select(Inspiration.image_key).where(Inspiration.user_id == user_id)))
    keys.update(business_keys_in_use(db, user_id))
    for image_keys in db.scalars(
        select(AIMessage.image_keys)
        .join(AIConversation, AIConversation.id == AIMessage.conversation_id)
        .where(AIConversation.user_id == user_id)
    ).all():
        with contextlib.suppress(TypeError, ValueError):
            keys.update(key for key in json.loads(image_keys or "[]") if key)
    return keys


def mark_personal_delete(db, row, user):
    # Shared assets can also live in rich text, revisions and order snapshots.
    withdraw = row.biz_type if row.uploader_id == user.id else None
    if row.biz_type == "ops" or row.object_key in referenced_keys(
        db, row.uploader_id, withdraw=withdraw
    ):
        raise ApiError(409, 40901, "图片仍在使用或属于共享运营素材，不能通过个人附件接口删除")
    if withdraw == "avatar":
        # A replacement may have committed while this request waited.
        db.execute(
            update(User)
            .where(User.id == user.id, User.avatar_key == row.object_key)
            .values(avatar_key="")
        )
    elif withdraw == "inspiration":
        for item in db.scalars(
            select(Inspiration).where(
                Inspiration.user_id == user.id, Inspiration.image_key == row.object_key
            )
        ):
            item.image_key = ""
    mark_deleted(row)


def orphan_attachments(db, user_id, settings, *, grace_hours=ORPHAN_GRACE_HOURS, lock=False):
    cutoff = utcnow() - timedelta(hours=grace_hours)
    # Use the same eligibility for previews and for the locked reclaim pass.
    stores = ["local"]
    if settings.qiniu_access_key:
        stores.append("qiniu")
    locations = [
        (Attachment.storage_backend == backend)
        & (Attachment.location_tag == _location(settings, backend))
        for backend in stores
    ]
    query = select(Attachment).where(
        Attachment.uploader_id == user_id,
        Attachment.deleted_at.is_(None),
        Attachment.biz_type != "ops",
        Attachment.created_at <= cutoff,
        Attachment.mistake_pending.is_(False),
        or_(*locations),
    )
    if lock:
        _write_transaction(db)
        lock_cleanup_actor(db, user_id)
        query = (
            query.order_by(Attachment.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    rows = db.scalars(query).all()
    if not rows:
        return []
    # A submitter that committed while we waited for the lock must be visible.
    used = referenced_keys(db, user_id)
    return [row for row in rows if row.object_key not in used]


def storage_summary(
    db, user_id, settings, *, grace_hours=ORPHAN_GRACE_HOURS, include_candidates=False
):
    used = used_bytes(db, user_id)
    orphans = orphan_attachments(db, user_id, settings, grace_hours=grace_hours)
    summary = {
        "used_bytes": used,
        "quota_bytes": int(settings.storage_quota_bytes),
        "orphan_count": len(orphans),
        "orphan_bytes": sum(int(row.size_bytes or 0) for row in orphans),
        "grace_hours": grace_hours,
    }
    if include_candidates:
        summary["candidates"] = [
            {"key": row.object_key, "size": int(row.size_bytes or 0)} for row in orphans
        ]
    return summary
