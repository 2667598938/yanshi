"""仅提取 PDF 文字层和物理页号。子进程不接触登录凭据、文件存储或 AI 服务。"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

MAX_BYTES = 8 * 1024 * 1024
MAX_PAGES = 80
MAX_CHARS = 50000


def extract(data):
    from app.errors import ApiError

    if len(data) > MAX_BYTES:
        raise ApiError(413, 41301, "PDF 不能超过 8 MiB")
    if not data.startswith(b"%PDF-"):
        raise ApiError(422, 42201, "请选择有效的 PDF")
    with tempfile.TemporaryDirectory(prefix="yanshi-pages-") as tmp:
        try:
            process = subprocess.run(
                [sys.executable, "-I", str(Path(__file__).resolve())],
                input=data,
                capture_output=True,
                cwd=tmp,
                env={key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ},
                timeout=25,
                check=True,
            )
            result = json.loads(process.stdout)
        except (subprocess.SubprocessError, ValueError):
            raise ApiError(422, 42201, "无法完整读取 PDF，请核对文件或拆分后重试") from None
    if "error" in result:
        raise ApiError(422, 42201, result["error"])
    return result


def _read_pages():
    if os.name == "posix":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (384 * 1024**2, 384 * 1024**2))
        resource.setrlimit(resource.RLIMIT_CPU, (20, 22))
    import pymupdf

    data = sys.stdin.buffer.read(MAX_BYTES + 1)
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        if doc.needs_pass or doc.is_repaired or not doc.is_pdf:
            return {"error": "请使用未加密且结构完整的 PDF"}
        if not 1 <= doc.page_count <= MAX_PAGES:
            return {"error": "请使用 1 至 80 页的 PDF"}
        pages, texts, start = [], [], 0
        for number, page in enumerate(doc, 1):
            text = page.get_text().replace("\r\n", "\n").replace("\r", "\n").strip()
            end = start + len(text)
            if end > MAX_CHARS or "\x00" in text:
                return {"error": "文字层含异常字符或超过 50000 字，请拆分文件"}
            texts.append(text)
            pages.append(dict(page=number, start=start, end=end))
            start = end + 1
        if not any(texts):
            return {"error": "未找到文字层，暂不支持纯扫描件"}
        return {"pages": pages, "text": "\n".join(texts)}


if __name__ == "__main__":
    print(json.dumps(_read_pages()))
