from starlette.formparsers import MultiPartException, MultiPartParser

from app.errors import ApiError


async def upload_form(request, limit, max_files):
    if not request.headers.get("content-type", "").lower().startswith("multipart/form-data;"):
        raise ApiError(415, 41501, "请求须为 multipart/form-data")

    async def bounded_body():
        total = 0
        async for chunk in request.stream():
            total += len(chunk)
            if total > limit + 64 * 1024:
                raise MultiPartException("upload limit exceeded")
            yield chunk

    try:
        return await MultiPartParser(
            request.headers, bounded_body(), max_files=max_files, max_fields=1, max_part_size=24000
        ).parse()
    except MultiPartException as error:
        if error.message == "upload limit exceeded":
            raise ApiError(413, 41301, "文件总大小超限") from None
        raise ApiError(400, 40001, "上传格式无效或文件数量超限") from None
