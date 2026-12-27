"""授权校验后，由另一个进程切换策略。后台数据和附带通知必须一并回滚。"""

import pytest

from app.models import Audit, MarketingCampaign, Message
from app.modules.account.services import workspace
from app.tests.test_group_v1 import headers
from app.tests.test_marketing import create_campaign, member
from app.tests.test_workspace_security import rotate_in_another_process

CASES = {
    "segments": {"code": "support_users", "name": "回访", "rules": {"has_support": True}},
    "appearance": {"name": "合成主题", "config": {"brand_name": "研时"}},
    "help/categories": {"name": "反馈测试", "slug": "feedback-test"},
    "support/shifts/clock-in": {"note": "测试值班"},
    "marketing": {"status": "published"},
}


@pytest.mark.parametrize("path", CASES)
def test_admin_rotation_rolls_back(client, monkeypatch, path):
    admin = headers(client)
    state = client.app.state
    body = CASES[path]
    if path == "marketing":
        member(client, admin, "synthetic@test.invalid")
        campaign = create_campaign(client, admin)
        path = f"marketing/campaigns/{campaign['id']}/status"
    with state.session_factory() as db:
        counts = db.query(Audit).count(), db.query(Message).count()
    original = workspace.verify

    def verified(*args):
        result = original(*args)
        rotate_in_another_process(state)
        return result

    monkeypatch.setattr(workspace, "verify", verified)
    response = client.post("/api/v1/admin/" + path, headers=admin, json=body)
    assert response.status_code == 403
    with state.session_factory() as db:
        assert counts == (db.query(Audit).count(), db.query(Message).count())
        if path.startswith("marketing/"):
            assert db.get(MarketingCampaign, campaign["id"]).status == "draft"
