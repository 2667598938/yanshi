from app.models.ai import AIPlatformConnection, AIPlatformModel
from app.tests.test_operations import h, member


def test_member_catalog_only_projects_verified_capabilities(client, monkeypatch):
    account = member(client, None, "capabilities@example.invalid")
    with client.app.state.session_factory() as db:
        db.add(AIPlatformConnection(id="fixture", name="Fixture", protocol="openai",
                                    base_url="https://fixture.invalid", key_cipher="unused", enabled=True))
        db.flush()
        for code, verified in (("text-only", ["text"]), ("with-vision", ["text","vision","tools"])):
            db.add(AIPlatformModel(id=code, name=code, provider_model_id=code, connection_id="fixture",
                                   capabilities=["text","vision","tools"], verified_capabilities=verified,
                                   status="published", access="all"))
        db.commit()
    def get():
        r = client.get("/api/v1/ai/catalog", headers=h(account["access_token"]))
        assert r.status_code == 200
        data = r.json()["data"]
        return data, {item["id"]: item["capabilities"] for item in data["models"]}
    data, caps = get()
    assert not data["chat_available"]
    assert caps == {"text-only":["text"], "with-vision":["text","vision","tools"]}
    assert all("verified_capabilities" not in item for item in data["models"])
    monkeypatch.setattr(type(client.app.state.settings), "ai_isolated_wallet_ready", property(lambda _: True))
    data, caps = get()
    assert data["chat_available"] and caps == {"text-only":["text"], "with-vision":["text"]}
