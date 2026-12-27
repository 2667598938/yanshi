"""本人 PDF 文本层与物理页码。全部使用本机生成的合成文件。"""

import json

from app.tests.test_room_grants import pair

API = "/api/v1/v3/passages"


def pdf_bytes(*pages):
    import pymupdf

    with pymupdf.open() as doc:
        for text in pages:
            page = doc.new_page()
            if text:
                page.insert_text((72, 72), text)
        return doc.tobytes()


def test_pdf_pages_marks_and_versions(client):
    from hashlib import sha256

    me, other, _ = pair(client)
    source = pdf_bytes("Same", "", "Same", "End")

    def upload(data, **params):
        return client.post(
            API + "/pdf/import",
            data={"selection": json.dumps({"title": "分章笔记", **params})},
            files={"file": ("notes.pdf", data, "application/pdf")},
            headers=me,
        )

    assert upload(b"bad").status_code == 422
    assert upload(pdf_bytes("")).status_code == 422
    assert client.get(API, headers=me).json()["data"] == []
    reply = upload(source)
    assert reply.status_code == 200, reply.text
    key = reply.json()["data"]["key"]
    path = f"{API}/{key}"
    assert client.get(path + "/1", headers=other).status_code == 404
    response = client.get(path + "/1", headers=me)
    assert response.headers["cache-control"] == "no-store"
    first = response.json()["data"]
    assert first["text"] == "Same\n\nSame\nEnd"
    assert first["pdf"]["sha256"] == sha256(source).hexdigest()
    assert first["pdf"]["pages"] == [
        {"page": 1, "start": 0, "end": 4},
        {"page": 2, "start": 5, "end": 5},
        {"page": 3, "start": 6, "end": 10},
        {"page": 4, "start": 11, "end": 14},
    ]
    mark = dict(kind="bookmark", quote="Same\nEnd", start=6, end=14)
    url = path + "/1/marks"
    assert client.post(url, headers=other, json=mark).status_code == 404
    assert client.post(url, headers=me, json=mark | {"page": 1}).status_code == 400
    assert client.post(url, headers=me, json=mark).is_success
    assert upload(pdf_bytes("End"), key=key, expected=1).is_success
    assert upload(source, key=key, expected=1).status_code == 409
    old = client.get(path + "/1", headers=me).json()["data"]
    assert old["pdf"] == first["pdf"] and old["marks"][0]["pages"] == [3, 4]
    latest = client.get(path + "/2", headers=me).json()["data"]
    assert latest["marks"] == [] and len(latest["pdf"]["pages"]) == 1
    assert client.delete(path + "?expected=2", headers=other).status_code != 200
    assert client.delete(path + "?expected=2", headers=me).is_success
    assert client.get(path + "/1", headers=me).status_code == 404
    from app.models.v3 import PassagePDF

    with client.app.state.session_factory() as db:
        assert db.query(PassagePDF).filter_by(key=key).count() == 0


def test_pdf_import_rechecks_current_login_after_extraction(client, monkeypatch):
    from app.models import User
    from app.models.v3 import Passage, PassagePDF
    from app.modules.study.services import pdf_text

    me, _, _ = pair(client)
    factory = client.app.state.session_factory
    extract = pdf_text.extract

    def revoked(data):
        result = extract(data)
        with factory.begin() as db:
            db.query(User).update({User.token_version: User.token_version + 1})
        return result

    monkeypatch.setattr(pdf_text, "extract", revoked)
    response = client.post(
        API + "/pdf/import",
        data={"selection": json.dumps({"title": "处理中撤权"})},
        files={"file": ("notes.pdf", pdf_bytes("Original"), "application/pdf")},
        headers=me,
    )
    assert response.status_code == 401
    with factory() as db:
        assert db.query(Passage).count() == 0
        assert db.query(PassagePDF).count() == 0
