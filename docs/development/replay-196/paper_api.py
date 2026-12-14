"""Capture synthetic #196 API pages inside a fresh, disposable server export."""

import json
import os
from pathlib import Path

from sqlalchemy import select

from app.models import User
from app.models.v3 import PaperScore, StarEvent
from app.tests.conftest import login

PATH = "/api/v1/v3/paper-scores"


def test_pages_and_manual_scores(client):
    paged = os.environ["PAPER_REF"] == "129c66bd"
    sessions = client.app.state.session_factory
    assert client.app.state.engine.url.get_backend_name() == "sqlite"
    email = "admin@test.com"
    token = login(client, email, "Admin2028")["access_token"]
    headers = {"Authorization": "Bearer " + token}
    with sessions.begin() as db:
        uid = db.scalar(select(User.id).where(User.email == email))
        assert uid and db.scalar(select(PaperScore.id)) is None
        db.add(StarEvent(user_id=uid, source="paper", ref="historical", amount=5))

    def read(**params):
        reply = client.get(PATH, params=params, headers=headers)
        assert reply.status_code == 200
        return reply.json()["data"]

    # Stable ID order also matches the old sort order. No third attempts in the seed.
    snapshots = {}
    previous = 0
    for count in (199, 200, 401, 501):
        with sessions.begin() as db:
            for i in range(previous, count):
                db.add(PaperScore(
                    id=i + 1, user_id=uid, year=1940 + i // 6,
                    subject=f"S{i // 2 % 3}", attempt=1 + i % 2, score=90 + i % 2,
                ))
        previous = count
        legacy = read()
        assert [r["id"] for r in legacy] == list(range(1, min(count, 500) + 1))
        cursor = 0
        pages = {}
        for _ in range(4):
            page = read(after_id=cursor, limit=200)
            pages[cursor] = page
            if len(page) < 200 or page[-1]["id"] <= cursor:
                break
            cursor = page[-1]["id"]
        if paged:
            assert list(pages) == list(range(0, count + 1, 200))
            assert all(len(rows) <= 200 for rows in pages.values())
            assert [row["id"] for rows in pages.values() for row in rows] == list(range(1, count + 1))
        else:
            assert pages[0] == legacy
            if count >= 200:
                assert pages[legacy[-1]["id"]] == legacy
        snapshots[count] = pages
        print(f"{count}: no query={len(legacy)}, pages={[(k, len(v)) for k, v in pages.items()]}")

    results = []
    for attempt in (1, 2, 3):
        reply = client.post(PATH, headers=headers, json={
            "year": 2025, "subject": "数学", "attempt": attempt, "score": 95,
        })
        amount = reply.json()["data"]["stars_awarded"] if reply.status_code == 200 else None
        results.append((reply.status_code, amount))
    expected = [(200, 0)] * 3 if paged else [(200, 5), (200, 5), (400, None)]
    assert results == expected
    with sessions() as db:
        events = db.scalars(select(StarEvent).where(
            StarEvent.user_id == uid, StarEvent.source == "paper"
        ).order_by(StarEvent.id)).all()
        assert (events[0].ref, events[0].amount) == ("historical", 5)
        assert [e.amount for e in events[1:]] == [amount for _, amount in results if amount]
        print("POST (status, award)", results, "paper ledger", [e.amount for e in events])
    with Path("paper-pages.json").open("x", encoding="utf-8") as out:
        json.dump(snapshots, out)
