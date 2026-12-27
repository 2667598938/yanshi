"""所有工作进程按同一高权限配置版本验证，旧进程和同版异配置均不可继续签发。"""

import hmac
import json

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.models.system import PrivilegedPolicy


def fingerprint(state):
    config = state.settings
    operators = config.workspace_operators
    # 仅取实际参与高权限认证的配置。不能将列表顺序视为授权变化。
    workspace = (
        [
            config.admin_email.casefold(),
            config.workspace_subject,
            config.workspace_password_hash,
            config.workspace_totp_secret,
        ]
        if operators is None
        else [row.model_dump() for row in sorted(operators, key=lambda x: x.admin_id)]
    )
    value = json.dumps(
        [workspace, config.owner_subject, config.owner_password_hash, config.owner_totp_secret],
        sort_keys=True,
    )
    return hmac.digest(state.secret.encode(), value.encode(), "sha256").hex()


def activate(state):
    revision = state.settings.privileged_policy_revision
    if revision == 0:
        return
    with state.session_factory.begin() as db:
        insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
        data = {"revision": revision, "fingerprint": fingerprint(state)}
        # 条件更新同时保护并行启动与旧容器重启。同版不同配置不得抢占。
        db.execute(
            insert(PrivilegedPolicy)
            .values(id=1, **data)
            .on_conflict_do_update(
                index_elements=[PrivilegedPolicy.id],
                set_=data,
                where=PrivilegedPolicy.revision < revision,
            )
        )


def current(state, db, *, lock=False):
    # 高权限写入与策略轮换串行，覆盖首次启用版本时尚无可锁行的情况。
    if lock and db.get_bind().dialect.name == "postgresql":
        db.connection().exec_driver_sql("LOCK TABLE privileged_policy IN SHARE MODE")
    revision = state.settings.privileged_policy_revision
    row = db.execute(
        select(PrivilegedPolicy.revision, PrivilegedPolicy.fingerprint).where(
            PrivilegedPolicy.id == 1
        )
    ).first()
    if row is None:
        return revision == 0
    return row.revision == revision and hmac.compare_digest(row.fingerprint, fingerprint(state))
