from sqlalchemy import insert

from app.models import SupportTicket
from app.tests.conftest import login
from app.tests.test_admin import ADMIN, h


def test_unresponded_includes_all_pending_tickets(client):
    headers = h(login(client, **ADMIN)["access_token"])
    with client.app.state.session_factory.begin() as db:
        db.execute(insert(SupportTicket), [
            {"ticket_no": f"synthetic-{n}", "subject": "本地测试", "description": "待回复", "user_id": 1,
             "status": "closed" if n == 5001 else "open"} for n in range(5002)
        ])
    result = client.get("/api/v1/admin/cockpit", headers=headers).json()["data"]["queues"]["support"]
    assert result["open"] == result["unresponded"] == 5001
