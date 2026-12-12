import json
import secrets

from sqlalchemy import select

from .config import Settings
from .database import make_database
from .models import Config, OfficialEvent, School, User
from .reward_catalog_seed import ensure_default_rewards
from .services.commerce import seed_products
from .services.security import hash_password
from .time import utcnow


def seed(db, settings: Settings, echo=print):
    now = utcnow()

    defaults = {
        "site_name": "研时",
        "exam_date": "2027-12-25",
        "exam_year": 2028,
        "registration_open": settings.registration_open,
    }
    for key, value in defaults.items():
        if db.get(Config, key) is None:
            db.add(
                Config(
                    config_key=key,
                    config_value=json.dumps(value, ensure_ascii=False),
                    updated_at=now,
                )
            )

    seed_products(db, settings)
    ensure_default_rewards(db)

    if db.scalar(select(OfficialEvent.id).limit(1)) is None:
        events = [
            ("2028 考研初试", "2027-12-25", "2028", 0),
            ("2028 考研网上报名", "2027-10-08", "2028", 1),
            ("2028 考研成绩公布", "2028-02-20", "2028", 2),
            ("2028 考研复试", "2028-03-20", "2028", 3),
        ]
        for title, date, year, order in events:
            db.add(OfficialEvent(title=title, event_date=date, year=year, sort_order=order))

    # 内置十二校（集中配置表见 builtin_schools.py；只补缺失的全局行，
    # 已有行只同步 assets_pending 标记，不动名称/简称等已存数据）
    from .builtin_schools import BUILTIN_SCHOOLS

    for item in BUILTIN_SCHOOLS:
        row = db.scalar(select(School).where(School.key == item["key"], School.owner_id.is_(None)))
        if row is None:
            db.add(
                School(
                    key=item["key"],
                    name=item["name"],
                    short=item["short"],
                    is_builtin=True,
                    sort_order=item["sort_order"],
                    assets_pending=item["assets_pending"],
                )
            )
        elif bool(row.assets_pending) != bool(item["assets_pending"]):
            row.assets_pending = item["assets_pending"]

    admin = db.scalar(select(User).where(User.email == settings.admin_email))
    if not admin:
        generated = not settings.admin_password
        password = settings.admin_password or secrets.token_urlsafe(12)
        admin = User(
            email=settings.admin_email,
            password_hash=hash_password(password),
            nickname="管理员",
            role="admin",
            daily_goal_min=300,
            exam_year=2028,
            exam_date="2027-12-25",
        )
        db.add(admin)
        db.flush()
        db.commit()
        echo("========================================================")
        echo("初始管理员已创建。")
        if generated:
            echo(f"登录密码：{password}")
            echo("（密码为随机生成，仅显示一次，请立即登录并修改）")
        echo("========================================================")

    db.commit()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--quiet", action="store_true", help="不在自动发布日志打印初始密码")
    args = parser.parse_args()
    settings = Settings()
    _, sessions = make_database(settings.database_url)
    with sessions() as db:
        seed(db, settings, echo=(lambda *a: None) if args.quiet else print)
    print("系统配置 / 官方节点 / 管理员已就绪；未生成任何虚构学习数据。")
