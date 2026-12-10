"""邀请码 hint 存量脱敏与审计明文清理。

兼容策略：code_hash 不变，存量未核销邀请码仍可正常核销；hint 由明文
改为只保留末 2 位的脱敏值，管理员此后无法从列表找回明文（生成时
一次性返回）。vip.redeem 历史审计 detail 中的明文码一并抹除。
downgrade 不恢复明文（不可逆，属安全修复）。
"""

import re

import sqlalchemy as sa
from alembic import op

revision = "f7a1c9e2b3d4"
down_revision = "e3f4a5b6c7d8"
branch_labels = None
depends_on = None


def _mask(code):
    code = code or ""
    if "*" in code:
        return code
    return "*" * max(0, len(code) - 2) + code[-2:] if len(code) > 2 else "**"


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "invite_codes" in tables:
        rows = bind.execute(sa.text("SELECT id, hint FROM invite_codes")).fetchall()
        for row_id, hint in rows:
            masked = _mask(hint)
            if masked != hint:
                bind.execute(
                    sa.text("UPDATE invite_codes SET hint = :hint WHERE id = :id"),
                    {"hint": masked, "id": row_id},
                )
    if "audit_logs" in tables:
        rows = bind.execute(
            sa.text("SELECT id, detail FROM audit_logs WHERE action = 'vip.redeem'")
        ).fetchall()
        for row_id, detail in rows:
            # 旧格式 "<明文码> +30d"；新格式 "invite#<id> +30d" 不匹配此正则。
            cleaned = re.sub(r"^\S+(\s\+\d+d)$", r"invite#legacy\1", detail or "")
            if cleaned != detail:
                bind.execute(
                    sa.text("UPDATE audit_logs SET detail = :detail WHERE id = :id"),
                    {"detail": cleaned, "id": row_id},
                )


def downgrade():
    # 明文已销毁，无法也不应恢复；仅保留 revision 链可回退。
    pass
