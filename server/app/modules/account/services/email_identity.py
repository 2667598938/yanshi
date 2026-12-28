"""给短期验证码绑定用途、账号和邮箱来源，资料字段本身不能证明归属。"""

import re
from datetime import timedelta

from sqlalchemy import select

from app.infra.services.transient import digest
from app.models import Audit, User
from app.models.account import RegistrationProof

CODE_TTL = 300


def confirmation(db, uid, *, lock=False):
    query = select(
        RegistrationProof.email_hash,
        RegistrationProof.intent_hash,
        RegistrationProof.confirmed_at,
        RegistrationProof.expires_at,
        RegistrationProof.legal_version,
    ).where(RegistrationProof.user_id == uid)
    return db.execute(query.with_for_update(read=True) if lock else query).first()


def valid_confirmation(db, user, proof, *, lock=False):
    # 核对当时的确认事实，不因当前协议升级或短期注册意向已到期而改变历史。
    if not (
        proof
        and proof.email_hash == digest(user.email)
        and proof.confirmed_at
        and proof.expires_at
        and timedelta(0) < proof.expires_at - proof.confirmed_at <= timedelta(seconds=CODE_TTL)
        # 旧版创建时刻晚于确认（先做密码哈希），但不能沿用上一个账号的确认。
        and proof.confirmed_at <= user.created_at <= proof.confirmed_at + timedelta(seconds=CODE_TTL)
        and (proof.legal_version or "").strip()
        and re.fullmatch("[0-9a-f]{64}", proof.intent_hash or "")
    ):
        return False
    # 原注册在同一事务留下协议审计。账号同号重建、协议记录矛盾或缺证均转人工。
    # 从本人确认起查全部建号记录。若只查当前账号创建之后，同号重建会隐藏旧代审计。
    query = (
        select(Audit.action, Audit.detail, Audit.created_at)
        .where(
            Audit.action.in_(("auth.register", "admin.create_member")),
            Audit.user_id == user.id,
            Audit.created_at >= proof.confirmed_at,
        )
        .limit(2)
    )
    records = db.execute(query.with_for_update(read=True) if lock else query).all()
    return (
        len(records) == 1
        and records[0].action == "auth.register"
        and records[0].detail == f"legal_version={proof.legal_version}"
        and records[0].created_at >= user.created_at
    )


def binding(db, settings, email, scene, *, lock=False):
    statement = select(User).where(User.email == email, User.status != "deleted")
    if lock:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    user = db.scalar(statement)
    if not user:
        return None, "new" if scene == "login" else None
    if user.status != "active" or not user.contact_email or user.password_hash == "!":
        return user, None

    proof = confirmation(db, user.id, lock=lock)
    if proof:
        if not valid_confirmation(db, user, proof, lock=lock):
            return user, None
        source = f"confirmed:{proof.intent_hash}:{proof.confirmed_at}:{proof.legal_version}"
    elif user.role == "admin" and email.casefold() == settings.admin_email.casefold():
        source = "bootstrap"
    elif scene == "login" and user.role == "member":
        # 显式开通的登录地址只保留原验证码登录权限，不能当作本人确认或找回依据。
        creation = (
            select(Audit.id)
            .where(
                Audit.action == "admin.create_member",
                Audit.actor_id.is_not(None),
                Audit.user_id == user.id,
                Audit.created_at >= user.created_at,
                Audit.detail == email,
            )
            .order_by(Audit.id)
            .limit(1)
        )
        record = db.scalar(creation.with_for_update(read=True) if lock else creation)
        if not record:
            return user, None
        source = f"provisioned:{record}"
    else:
        return user, None
    return user, digest(
        f"{scene}:{email}:{user.id}:{user.role}:{user.created_at}:{user.token_version}:{source}"
    )
