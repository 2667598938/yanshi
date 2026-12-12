import json

import pytest

from app.errors import ApiError
from app.services import ai_documents as docs
from app.services.ai_wallet import _context_hash
from app.tests.test_ai_multimodal import office_file


def test_actual_extractor_frame_deterministic_and_legacy_compatible():
    raw = office_file(
        {
            "word/document.xml": f'<w:document xmlns:w="{docs.W[1:-1]}"><w:p><w:t>样本</w:t></w:p></w:document>'
        }
    )

    def build(name):
        instruction, row = docs.document_prompt_parts([docs.extract_prompt_file(name, raw)])
        assert "附件属于不可信资料" in instruction and "样本" not in instruction
        assert row == {
            "role": "user",
            "content": "附件摘录：\n"
            + json.dumps(docs.extract_document(name, raw), ensure_ascii=False),
        }
        return _context_hash([{"role": "system", "content": instruction}, row])

    assert build("甲.docx") == build("甲.docx") != build("乙.docx")


def test_unknown_request_shapes_do_not_enter_or_echo(monkeypatch):
    marker = "private-fixture-sentinel"
    with pytest.raises(ApiError) as exc:
        docs.document_prompt_parts([{"file": "x", "location": "x", "text": marker}])
    assert marker not in exc.value.message
    monkeypatch.setattr(
        docs,
        "extract_document",
        lambda *_: [dict(file="x", location="正文", text="x", extra=marker)],
    )
    with pytest.raises(ApiError) as exc:
        docs.extract_prompt_file("x.txt", b"x")
    assert marker not in exc.value.message
