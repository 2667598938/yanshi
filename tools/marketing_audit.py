"""Check paired claim reviews independently of the format returned by the server."""

from uuid import UUID


def marketing_details(reviews, *, tracked=True):
    assert len(reviews) == 2
    seen = set()
    details = []
    for number, reply in reviews:
        assert reply["code"] == 0
        assert reply["data"]["claim_no"] == number
        assert reply["data"]["status"] == "rejected"
        prefix = ""
        if tracked:
            request_id = reply.get("request_id")
            assert isinstance(request_id, str)
            parsed = UUID(request_id)
            assert parsed.version == 4 and str(parsed) == request_id
            assert request_id not in seen
            seen.add(request_id)
            prefix = f"request_id={request_id} "
        else:
            assert "request_id" not in reply
        details.append(f"{prefix}{number}:reject:rejected")
    return details
