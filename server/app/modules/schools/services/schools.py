from sqlalchemy import and_, or_, select

from app.models import DeletedBuiltinSchool, School


def visible_schools(user_id):
    """Read shared examples through the user's overrides and deletions."""
    private_keys = select(School.key).where(School.owner_id == user_id)
    deleted_keys = select(DeletedBuiltinSchool.key).where(DeletedBuiltinSchool.user_id == user_id)
    return select(School).where(
        or_(
            School.owner_id == user_id,
            and_(
                School.owner_id.is_(None),
                School.key.not_in(private_keys),
                School.key.not_in(deleted_keys),
            ),
        )
    )
