"""给短期验证码绑定用途、账号和邮箱来源，资料字段本身不能证明归属。"""

from sqlalchemy import select

from app.infra.services.transient import digest
from app.models import Audit, User
from app.models.account import RegistrationProof


def binding(db, settings, email, scene, *, lock=False):
    statement = select(User).where(User.email == email, User.status != "deleted")
    if lock:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    user = db.scalar(statement)
    if not user:
        return None, "new" if scene == "login" else None
    if user.status != "active" or not user.contact_email or user.password_hash == "!":
        return user, None

    proof_query = select(
        RegistrationProof.email_hash, RegistrationProof.intent_hash, RegistrationProof.confirmed_at
    ).where(RegistrationProof.user_id == user.id)
    proof = db.execute(proof_query.with_for_update(read=True) if lock else proof_query).first()
    if proof:
        if not proof.confirmed_at or proof.email_hash != digest(email):
            return user, None
        source = f"confirmed:{proof.intent_hash}:{proof.confirmed_at}"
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
