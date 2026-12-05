"""Explicit terminal enrollment: python -m app.owner_enroll OWNER_USERNAME.

Requires migrated schema and dedicated Owner encryption key. Never imports an
existing learner/admin password or silently creates an identity during startup.
"""
import argparse
import getpass
from sqlalchemy.exc import SQLAlchemyError
from .config import Settings
from .database import make_database, begin_development_transaction
from .services.owner_security import provision


def main():
    parser = argparse.ArgumentParser(description='登记独立 Owner 身份，不修改任何旧用户')
    parser.add_argument('username')
    args = parser.parse_args()
    settings = Settings()
    password = getpass.getpass('新 Owner 密码（12–72 字节，不使用旧用户密码）：')
    if password != getpass.getpass('再次输入新 Owner 密码：'):
        parser.error('两次密码不同')
    secret = getpass.getpass('验证器中预先登记的 32 位 Base32 TOTP 密钥（不回显）：')
    code = getpass.getpass('验证器当前 6 位验证码（不回显）：')
    engine, factory = make_database(settings.database_url)
    try:
        with factory() as db:
            begin_development_transaction(db)
            principal = provision(db,settings,args.username,password,secret,code)
            db.commit()
            print('Owner 已登记：'+principal.id+'；请等下一枚验证码再登录。')
    except ValueError as exc:
        parser.error(str(exc))
    except SQLAlchemyError:
        parser.error('登记失败，请检查迁移和数据库状态；未覆盖任何原身份')
    finally:
        engine.dispose()


if __name__ == '__main__':
    main()
