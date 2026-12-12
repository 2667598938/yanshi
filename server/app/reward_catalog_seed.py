"""Explicit reward catalog provisioning, serialized with migrations while app is stopped."""
from sqlalchemy import select

from .models import Reward

DEFAULT_REWARDS = [
    ("看一集喜欢的剧", 50),
    ("喝一杯奶茶", 80),
    ("休息半天不学习", 150),
    ("买一本想要的书", 200),
    ("吃一顿大餐", 300),
]


def ensure_default_rewards(db):
    if db.scalar(select(Reward.id).where(Reward.user_id.is_(None)).limit(1)) is None:
        for title, cost in DEFAULT_REWARDS:
            db.add(Reward(user_id=None, title=title, cost=cost))
        db.flush()


if __name__ == "__main__":
    import argparse
    from .config import Settings
    from .database import make_database

    parser = argparse.ArgumentParser(description="初始化官方星光奖励目录，不发星光或兑换奖励")
    parser.add_argument("--apply", action="store_true", required=True)
    parser.parse_args()
    _, sessions = make_database(Settings().database_url)
    with sessions() as db:
        ensure_default_rewards(db)
        db.commit()
