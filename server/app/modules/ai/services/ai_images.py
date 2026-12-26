"""Vision inputs use existing owner-only image objects."""

import base64
from io import BytesIO

from PIL import Image
from sqlalchemy import select

from app.errors import ApiError
from app.models import Attachment
from app.infra.services.image_storage import ImageStorage

MIME = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}


def user_content(db, settings, user_id, text, image_keys, *, strict=True):
    if not image_keys:
        return text
    if len(image_keys) > 4:
        raise ApiError(400, 40001, "每次最多4张图片")
    parts = [{"type": "text", "text": text}]
    limit = min(settings.image_max_bytes, 5 * 1024 * 1024)
    for key in dict.fromkeys(image_keys):
        row = db.scalar(
            select(Attachment).where(
                Attachment.object_key == key,
                Attachment.uploader_id == user_id,
                Attachment.deleted_at.is_(None),
                Attachment.biz_type.in_(["mistake", "ai"]),
            )
        )
        if not row:
            if strict:
                raise ApiError(400, 40001, "图片不存在、已删除或不属于本人")
            continue
        if row.size_bytes > limit:
            if strict:
                raise ApiError(400, 40001, "图片过大")
            continue
        storage = ImageStorage.for_attachment(settings, row)
        try:
            if row.storage_backend == "qiniu":
                data = storage.read_private(key)
            else:
                with storage.path(key).open("rb") as file:
                    data = file.read(limit + 1)
            if not data or len(data) > limit:
                raise ValueError()
            with Image.open(BytesIO(data)) as image:
                mime = MIME[image.format]
                if max(image.size) > 4096:
                    raise ValueError()
                image.verify()
        except (ApiError, OSError, ValueError, KeyError, Image.DecompressionBombError):
            if strict:
                raise ApiError(400, 40001, "图片文件不可用或超出大小限制，请重新上传") from None
            continue
        url = f"data:{mime};base64," + base64.b64encode(data).decode("ascii")
        parts.append({"type": "image_url", "image_url": {"url": url}})
    return parts if len(parts) > 1 else text + "\n[历史附件已不可用]"
