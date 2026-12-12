import hashlib

import pytest
from sqlalchemy import event, select
from sqlalchemy.exc import SQLAlchemyError

from app.models import RegistrationConsent, User
from app.services.transient import digest


def submit(client, path, email, **body):
    scene = "login" if path == "email-login" else "register"
    client.app.state.transient.set(scene + "-code:" + digest(email), digest("982712"), 300)
    if scene == "register":
        body.update(nickname="合成会员", password="Synthetic2026")
    result = client.post("/api/v1/auth/" + path, json={"email": email, "code": "982712", **body})
    if result.status_code == 409 and result.json()["code"] == 40973:
        return client.post(
            "/api/v1/auth/email-registration/confirm",
            json={
                "email": email,
                "intent_ticket": result.json()["data"]["intent_ticket"],
                "confirm_registration": True,
                **body,
            },
        )
    return result


@pytest.mark.parametrize("path", ["register", "email-login"])
def test_observed_edition_required_and_atomic(client, path):
    policy = client.get("/api/v1/legal").json()["data"]
    email = "491888@qq.com"
    for body, expected in [
        ({}, 400),
        ({"accepted_terms": True}, 409),
        ({"accepted_terms": True, "document_set_id": "0" * 64}, 409),
    ]:
        assert submit(client, path, email, **body).status_code == expected
        with client.app.state.session_factory() as db:
            assert not db.scalar(select(User.id).where(User.email == email))
            assert not db.scalar(select(RegistrationConsent.user_id))
    body = {"accepted_terms": True, "document_set_id": policy["document_set_id"]}

    def reject(*_):
        raise SQLAlchemyError("synthetic receipt failure")

    event.listen(RegistrationConsent, "before_insert", reject)
    try:
        with pytest.raises(SQLAlchemyError):
            submit(client, path, email, **body)
    finally:
        event.remove(RegistrationConsent, "before_insert", reject)
    with client.app.state.session_factory() as db:
        assert not db.scalar(select(User.id).where(User.email == email))
        assert not db.scalar(select(RegistrationConsent.user_id))
    response = submit(client, path, email, **body)
    assert response.status_code == 200, response.text
    uid = response.json()["data"]["user"]["id"]
    # Existing accounts can log in; no synthetic historical assent is generated.
    assert submit(client, "email-login", "admin@test.com").status_code == 200
    assert submit(client, "email-login", email).status_code == 200
    with client.app.state.session_factory() as db:
        rows = db.scalars(select(RegistrationConsent)).all()
        assert {r.document_key for r in rows} == {"terms", "privacy", "disclaimer"}
        assert len(rows) == 3
        for r in rows:
            assert r.user_id == uid and r.document_set_id == policy["document_set_id"]
            assert r.document_version == policy["version"] and r.accepted_at
            assert r.content_sha256 == hashlib.sha256(policy[r.document_key].encode()).hexdigest()


def test_archived_20261029_edition_never_changes():
    import json

    from app import legal_text_20261029 as archived

    docs = {
        key: {
            "version": archived.LEGAL_VERSION,
            "sha256": hashlib.sha256(getattr(archived, key.upper()).encode()).hexdigest(),
        }
        for key in ("terms", "privacy", "disclaimer")
    }
    assert (
        hashlib.sha256(json.dumps(docs, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        == "1e7264579bf99ce24c18ae477acb81d4c9a057f618a1b66155a8f153d602a553"
    )
