"""Actual local parsers, owner checks, and unavailable-provider responses."""

import json
import struct
import wave
from io import BytesIO
from zipfile import ZipFile

import pytest
from test_ai_stream_reliability import owner_headers

from app.errors import ApiError
from app.infra.services.image_storage import ImageStorage
from app.infra.services.images import solid_image
from app.models import Attachment
from app.modules.ai.services import ai_audio, ai_documents, ai_images, ai_search


def office_file(entries):
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for path, xml in entries.items():
            archive.writestr(path, xml)
    return buffer.getvalue()


def relations(target):
    return (
        f'<Relationships xmlns="{ai_documents.REL[1:-1]}">'
        f'<Relationship Id="rId1" Target="{target}"/></Relationships>'
    )


def test_docx_extracts_actual_paragraphs():
    w = ai_documents.W[1:-1]
    data = office_file(
        {
            "word/document.xml": (
                f'<w:document xmlns:w="{w}"><w:body>'
                "<w:p><w:r><w:t>Synthetic paragraph</w:t></w:r></w:p>"
                "<w:p><w:r><w:t>Read this text</w:t></w:r></w:p></w:body></w:document>"
            )
        }
    )
    assert ai_documents.extract_document("sample.docx", data) == [
        {"file": "sample.docx", "location": "段落 1", "text": "Synthetic paragraph"},
        {"file": "sample.docx", "location": "段落 2", "text": "Read this text"},
    ]


def test_pdf_extracts_text_and_original_page_number():
    pdf = pytest.importorskip("pymupdf", reason="PDF runtime dependency is not installed")
    with pdf.open() as doc:
        doc.new_page()
        second_page = doc.new_page()
        second_page.insert_text((72, 72), "Yanshi synthetic PDF on page two.")
        content = doc.tobytes()
    assert ai_documents.extract_document("sample.pdf", content) == [
        {"file": "sample.pdf", "location": "第 2 页", "text": "Yanshi synthetic PDF on page two."},
    ]


def test_slide_order_and_sheet_labels():
    p, a, r, s = (
        namespace[1:-1]
        for namespace in (ai_documents.P, ai_documents.A, ai_documents.R, ai_documents.S)
    )
    presentation = office_file(
        {
            "ppt/presentation.xml": (
                f'<p:presentation xmlns:p="{p}" xmlns:r="{r}">'
                '<p:sldIdLst><p:sldId r:id="rId1"/></p:sldIdLst></p:presentation>'
            ),
            "ppt/_rels/presentation.xml.rels": relations("slides/slide8.xml"),
            "ppt/slides/slide8.xml": f'<p:sld xmlns:p="{p}" xmlns:a="{a}"><a:p><a:t>Deck text</a:t></a:p></p:sld>',
        }
    )
    assert ai_documents.extract_document("sample.pptx", presentation)[0] == {
        "file": "sample.pptx",
        "location": "幻灯片 1",
        "text": "Deck text",
    }
    workbook = office_file(
        {
            "xl/workbook.xml": (
                f'<workbook xmlns="{s}" xmlns:r="{r}">'
                '<sheets><sheet name="Practice" r:id="rId1"/></sheets></workbook>'
            ),
            "xl/_rels/workbook.xml.rels": relations("worksheets/sheet3.xml"),
            "xl/worksheets/sheet3.xml": (
                f'<worksheet xmlns="{s}"><sheetData><row>'
                '<c r="A1" t="s"><v>0</v></c><c r="B1"><f>1+2</f><v>3</v></c>'
                "</row></sheetData></worksheet>"
            ),
            "xl/sharedStrings.xml": f'<sst xmlns="{s}"><si><t>Sample value</t></si></sst>',
        }
    )
    assert ai_documents.extract_document("sample.xlsx", workbook)[0] == {
        "file": "sample.xlsx",
        "location": "工作表 Practice",
        "text": "A1 Sample value | B1 3",
    }


@pytest.mark.parametrize("extension", ["txt", "md"])
def test_utf8_text_and_markdown(extension):
    assert (
        ai_documents.extract_document(f"notes.{extension}", "练习文本".encode())[0]["text"]
        == "练习文本"
    )


def test_document_rejects_xml_entities_and_oversize_input():
    data = office_file({"word/document.xml": '<!DOCTYPE doc [<!ENTITY example "value">]><doc/>'})
    with pytest.raises(ApiError) as invalid:
        ai_documents.extract_document("invalid.docx", data)
    assert invalid.value.status == 422
    with pytest.raises(ApiError) as oversize:
        ai_documents.extract_document("oversize.txt", b"x" * (ai_documents.MAX_DOCUMENT_BYTES + 1))
    assert oversize.value.status == 413


@pytest.mark.parametrize("format_", ["JPEG", "PNG", "WEBP"])
def test_generated_image_only_owner_can_send_to_vision(client, format_):
    settings = client.app.state.settings
    key = "ai/1/" + "ab" * 16 + ".jpg"
    image = BytesIO()
    image.write(solid_image((24, 24), (12, 90, 154), format_))
    data = image.getvalue()
    path = ImageStorage(settings).path(key)
    path.parent.mkdir(parents=True)
    path.write_bytes(data)
    with client.app.state.session_factory() as db:
        db.add(
            Attachment(
                object_key=key,
                uploader_id=1,
                biz_type="ai",
                storage_backend="local",
                height=24,
                width=24,
                size_bytes=len(data),
            )
        )
        db.commit()
        parts = ai_images.user_content(db, settings, 1, "What is the color?", [key])
        assert parts[1]["image_url"]["url"].startswith(f"data:{ai_images.MIME[format_]};base64,")
        with pytest.raises(ApiError, match="不属于本人"):
            ai_images.user_content(db, settings, 2, "What is the color?", [key])


def test_synthetic_audio_and_document_api_fail_closed(client):
    buffer = BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        audio.writeframes(
            b"".join(struct.pack("<h", 400 if index % 20 < 10 else -400) for index in range(800))
        )
    data = buffer.getvalue()
    assert ai_audio.validate_audio("sample.wav", data) == ("recording.wav", "audio/wav")
    headers = owner_headers(client)
    responses = [
        client.post(
            "/api/v1/ai/audio/transcriptions",
            headers=headers,
            files={"file": ("sample.wav", data, "audio/wav")},
        ),
        client.post(
            "/api/v1/ai/audio/speech", headers=headers, json={"text": "Synthetic sentence"}
        ),
        client.post(
            "/api/v1/ai/chat/documents",
            headers=headers,
            files={"file": ("sample.txt", b"Synthetic document", "text/plain")},
            data={"chat": json.dumps({"content": "Summarize this."})},
        ),
    ]
    assert [(r.status_code, r.json()["code"]) for r in responses] == [(409, 40920)] * 3


def test_search_does_not_fabricate_results_without_config(client):
    import asyncio

    with pytest.raises(ApiError, match="尚未配置"):
        asyncio.run(ai_search.search_web(client.app.state.settings, "Synthetic query"))


def test_public_page_address_selection_matches_gateway():
    from ipaddress import ip_address

    blocked = (
        "fec0::1",
        "::ffff:8.8.8.8",
        "::ffff:127.0.0.1",
        "64:ff9b::808:808",
        "2002::1",
        "2001::1",
        "fe80::1",
        "::1",
        "0.0.0.0",
        "127.0.0.1",
        "169.254.1.1",
    )
    allowed = ("8.8.8.8", "2001:4860:4860::8888")
    assert all(ai_search.blocked_address(ip_address(value)) for value in blocked)
    assert not any(ai_search.blocked_address(ip_address(value)) for value in allowed)
