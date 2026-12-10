from contextlib import contextmanager

from sqlalchemy import select

from ..database import begin_write_transaction
from ..models import User


@contextmanager
def account_write(db, uid):
    from .sync import sync_write_lock

    with sync_write_lock:
        begin_write_transaction(db)
        db.scalar(select(User).where(User.id == uid).with_for_update())
        try:
            yield
        except Exception:
            db.rollback()
            raise
