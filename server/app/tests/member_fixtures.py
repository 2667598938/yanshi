"""Seed a synthetic pre-existing member for unrelated domain tests, never an HTTP route."""

import httpx

from app.models import User
from app.routers.admin import member_dict
from app.routers.public import config_get
from app.services.security import hash_password


def synthetic_member(client, fields):
    with client.app.state.session_factory() as db:
        user = User(
            email=fields["email"],
            nickname=fields["nickname"],
            password_hash=hash_password(fields["password"]),
            role="member",
            exam_year=config_get(db, "exam_year", 2028),
            exam_date=config_get(db, "exam_date", "2027-12-25"),
        )
        db.add(user)
        db.commit()
        return httpx.Response(200, json={"data": member_dict(user)})
