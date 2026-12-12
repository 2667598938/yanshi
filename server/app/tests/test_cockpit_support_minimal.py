from app.tests.conftest import login
from app.tests.test_admin import ADMIN, h


def test_summary_does_not_republish_free_text(client):
    headers=h(login(client,**ADMIN)["access_token"])
    body={"subject":"synthetic private subject", "description":"synthetic private case detail"}
    ticket=client.post("/api/v1/support/tickets",headers=headers,json=body).json()["data"]
    res=client.get("/api/v1/admin/cockpit",headers=headers).json()["data"]
    row=next(item for item in res["activity"] if item["kind"]=="support")
    assert row["detail"] == ticket["status"]
    assert all(v not in str(row) for v in body.values())
    assert ticket["ticket_no"] in row["title"]
    detail=client.get("/api/v1/admin/support/tickets/"+ticket["ticket_no"],headers=headers)
    assert detail.status_code==200 and detail.json()["data"]["subject"]==body["subject"]
