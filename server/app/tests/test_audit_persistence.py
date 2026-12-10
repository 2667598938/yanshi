"""审计同事务落库：服务层 commit 的路径，审计行必须随业务一起提交。

此前 help/marketing/notice/operations/segments/support 多处在服务
commit 后才 audit 且路由不 commit，审计随会话关闭回滚丢失。
"""

import pytest
from sqlalchemy import select

from app.models import Audit, HelpCategory
from app.tests.conftest import login
from app.tests.test_marketing import create_campaign, publish
from app.tests.test_notices import create_notice
from app.tests.test_operations import setup_contact


def h(token):
    return {"Authorization": "Bearer " + token}


def audit_actions(client):
    with client.app.state.session_factory() as db:
        return [row.action for row in db.scalars(select(Audit).order_by(Audit.id)).all()]


def test_service_committed_paths_persist_audit(client):
    ah = h(login(client, "admin@test.com", "Admin2028")["access_token"])

    category = client.post(
        "/api/v1/admin/help/categories",
        headers=ah,
        json={"name": "审计分类", "slug": "audit-cat", "description": "审计落库验证"},
    )
    assert category.status_code == 200, category.text

    notice = create_notice(client, ah)
    published = client.post(f"/api/v1/admin/notices/{notice['id']}/publish", headers=ah)
    assert published.status_code == 200, published.text

    segment = client.post(
        "/api/v1/admin/segments",
        headers=ah,
        json={"code": "audit_seg", "name": "审计分群", "rules": {}},
    )
    assert segment.status_code == 200, segment.text

    campaign = create_campaign(client, ah, code="audit_campaign")
    publish(client, ah, campaign["id"])

    contact = setup_contact(client, ah)
    disabled = client.delete(f"/api/v1/admin/operation/contacts/{contact['id']}", headers=ah)
    assert disabled.status_code == 200, disabled.text

    ticket = client.post(
        "/api/v1/support/tickets",
        headers=ah,
        json={"category": "account", "subject": "审计工单", "description": "审计落库验证工单"},
    )
    assert ticket.status_code == 200, ticket.text
    reply = client.post(
        f"/api/v1/admin/support/tickets/{ticket.json()['data']['ticket_no']}/messages",
        headers=ah,
        json={"body": "客服回复审计验证"},
    )
    assert reply.status_code == 200, reply.text

    actions = audit_actions(client)
    for expected in (
        "admin.help.category.create",
        "admin.notice.create",
        "admin.notice.publish",
        "admin.segment.create",
        "admin.marketing.create",
        "admin.marketing.status",
        "admin.operation.contact.create",
        "admin.operation.contact.disable",
        "support.ticket.create",
        "support.ticket.admin_reply",
    ):
        assert expected in actions, (expected, actions)


def test_audit_failure_rolls_back_business_write(client, monkeypatch):
    """审计与业务同事务：审计写入失败时业务写入一并回滚，不留无审计的变更。"""
    ah = h(login(client, "admin@test.com", "Admin2028")["access_token"])

    def boom(*args, **kwargs):
        raise RuntimeError("audit unavailable")

    monkeypatch.setattr("app.routers.help.audit", boom)
    with pytest.raises(RuntimeError):
        client.post(
            "/api/v1/admin/help/categories",
            headers=ah,
            json={"name": "应回滚", "slug": "audit-rollback", "description": "审计失败回滚"},
        )
    with client.app.state.session_factory() as db:
        assert (
            db.scalar(select(HelpCategory).where(HelpCategory.slug == "audit-rollback"))
            is None
        )
