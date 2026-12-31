"""图片对象存储：本地文件（开发）与七牛 Kodo S3（生产）。

对象 key 形如 avatar/3/ab12....jpg，目录即业务类型 + 用户；访问一律走带鉴权的
view 接口，七牛私有 bucket 由服务端生成短期 S3 签名 URL 后 302 跳转。
"""

import contextlib
import hashlib
import re
import shutil

from ..errors import ApiError

KEY_RE = re.compile(r"(avatar|mistake|school|inspiration|ai|ops|proof)/[0-9]+/[a-f0-9]{32}\.jpg")


LOCAL_ORIGIN = ".yanshi-attachment-origin"


def local_location(root):
    # A verified backup can move as a unit without rewriting its SQLite snapshot.
    root = root.resolve()
    marker = root / LOCAL_ORIGIN
    if marker.is_symlink():
        raise ApiError(503, 50301, "附件存储位置标记无效")
    try:
        with marker.open("rb") as stream:
            origin = stream.read(65)
    except FileNotFoundError:
        return hashlib.sha256(str(root).encode()).hexdigest()
    except OSError:
        raise ApiError(503, 50301, "附件存储位置不可用") from None
    if not re.fullmatch(rb"[a-f0-9]{64}", origin):
        raise ApiError(503, 50301, "附件存储位置标记无效")
    return origin.decode("ascii")


def storage_location(settings, backend):
    if backend == "qiniu":
        # Region selects the S3 endpoint. Older bucket-only write intents lack
        # this evidence and stay pending instead of targeting the current region.
        source = f"qiniu\0{settings.qiniu_s3_region}\0{settings.qiniu_bucket}"
        return hashlib.sha256(source.encode()).hexdigest()
    return local_location(settings.image_directory)


class ImageStorage:
    def __init__(self, settings):
        self.s = settings

    @classmethod
    def for_attachment(cls, settings, row, *, require_location=False):
        if row.storage_backend not in {"local", "qiniu"}:
            raise ApiError(503, 50301, "附件存储类型不可用")
        # Reads of legacy rows retain their historical behavior. Never infer a
        # location for deletion from whichever backend happens to be configured.
        if row.location_tag is not None and row.location_tag != storage_location(
            settings, row.storage_backend
        ):
            raise ApiError(503, 50301, "原附件存储位置不可用")
        if require_location and (
            not row.location_tag
            or (row.storage_backend == "qiniu" and not settings.qiniu_access_key)
        ):
            raise ApiError(503, 50301, "原附件存储位置待核对")
        return cls(settings.model_copy(update={"image_storage": row.storage_backend}))

    def path(self, key):
        if not KEY_RE.fullmatch(key):
            raise ApiError(400, 40001, "图片标识无效")
        root = self.s.image_directory.resolve()
        target = (root / key).resolve()
        if not target.is_relative_to(root):
            raise ApiError(400, 40001, "图片路径无效")
        return target

    def _s3_client(self):
        import boto3
        from botocore.config import Config

        region = self.s.qiniu_s3_region
        return boto3.session.Session().client(
            "s3",
            region_name=region,
            endpoint_url=f"https://s3.{region}.qiniucs.com",
            aws_access_key_id=self.s.qiniu_access_key,
            aws_secret_access_key=self.s.qiniu_secret_key,
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                retries={"max_attempts": 2},
            ),
        )

    @contextlib.contextmanager
    def _cloud_client(self, failure_message):
        # Setup, transfer and shutdown can all fail. In particular a failed
        # close after PUT must let the caller roll back and retain the intent.
        try:
            with contextlib.closing(self._s3_client()) as client:
                yield client
        except Exception:
            raise ApiError(502, 50201, failure_message) from None

    def save(self, key, src, size):
        if self.s.image_storage != "qiniu":
            path = self.path(key)
            path.parent.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(path.parent).free - size < self.s.storage_min_free_bytes:
                raise ApiError(507, 50701, "图片存储空间不足，请稍后重试或联系管理员")
            src.seek(0)
            try:
                with path.open("xb") as dest:
                    shutil.copyfileobj(src, dest, 64 * 1024)
                return
            except FileExistsError:
                raise ApiError(409, 40901, "图片标识冲突，请重试") from None
            except OSError:
                with contextlib.suppress(OSError):
                    path.unlink(missing_ok=True)
                raise ApiError(507, 50701, "图片保存失败，请稍后重试") from None
        if not self.s.qiniu_access_key:
            raise ApiError(503, 50301, "七牛存储未配置")
        with self._cloud_client("七牛图片上传失败，请稍后重试") as client:
            src.seek(0)
            client.put_object(
                Bucket=self.s.qiniu_bucket, Key=key, Body=src.read(), ContentType="image/jpeg"
            )

    def delete(self, key):
        self.path(key)  # 先校验对象标识，避免删除任意路径
        if self.s.image_storage != "qiniu":
            self.path(key).unlink(missing_ok=True)
            return
        with self._cloud_client("图片删除失败，请稍后重试") as client:
            client.delete_object(Bucket=self.s.qiniu_bucket, Key=key)

    def presigned_url(self, key):
        with self._cloud_client("图片存储暂时不可用") as client:
            return client.generate_presigned_url(
                "get_object", Params={"Bucket": self.s.qiniu_bucket, "Key": key}, ExpiresIn=300
            )

    def read_private(self, key):
        self.path(key)  # 校验对象标识，不接受任意对象路径。
        with self._cloud_client("图片读取失败") as client:
            body = client.get_object(Bucket=self.s.qiniu_bucket, Key=key)["Body"]
            with contextlib.closing(body):
                data = body.read(self.s.image_max_bytes + 1)
            if len(data) > self.s.image_max_bytes:
                raise ValueError("oversized")
            return data
