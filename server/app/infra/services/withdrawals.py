"""快照后已物理删除的私有实体与失效绑定。只导出固定表对应的必要定位字段。"""

# 表名和列名来自本地白名单。时间戳防止把同号新记录当成原始记录。
ID = (("user_id", int), ("id", int), ("created_at", str))
VERSION = (("user_id", int), ("key", str), ("version", int))
PRIVATE = {
    "study_passage_marks": (*VERSION, ("id", str)),
    "study_passages": VERSION,
    "v3_cloze_cards": ID,
    "v3_paper_scores": ID,
    "v3_highlights": ID,
    "v3_quick_task_slots": ID,
}


def _policy(db, schema):
    if not db.execute(
        f"SELECT 1 FROM {schema}.sqlite_master WHERE type='table' AND name='privileged_policy'"
    ).fetchone():
        return None
    return db.execute(
        f"SELECT revision,fingerprint FROM {schema}.privileged_policy WHERE id=1"
    ).fetchone()


def collect(db):
    if _policy(db, "main") != _policy(db, "ref"):
        raise ValueError("高权限配置已变化，请先取得新的完整可信参照")
    missing = {}
    tables = {r[0] for r in db.execute("SELECT name FROM ref.sqlite_master WHERE type='table'")}
    for table, fields in PRIVATE.items():
        if table not in tables:
            continue
        columns = ",".join(f"a.{col}" for col, _ in fields)
        same = " AND ".join(f"a.{col}=b.{col}" for col, _ in fields)
        missing[table] = db.execute(
            f"""SELECT {columns} FROM ref.{table} a WHERE NOT EXISTS
            (SELECT 1 FROM main.{table} b WHERE {same}) ORDER BY {columns}"""
        ).fetchall()
    # 仅传递需停用的用户或已失效的绑定行号，禁止输出手机号、凭据、外部标识或摘要。
    disabled = db.execute("""
        SELECT a.id FROM ref.users a JOIN main.users b ON a.id=b.id
        WHERE a.status='active' AND (b.status<>'active' OR a.password_hash IS NOT b.password_hash
          OR a.token_version IS NOT b.token_version OR a.role IS NOT b.role
          OR a.email IS NOT b.email OR a.phone IS NOT b.phone
          OR EXISTS (SELECT 1 FROM ref.registration_proofs p
             WHERE p.user_id=a.id AND p.confirmed_at IS NOT NULL AND NOT EXISTS
             (SELECT 1 FROM main.registration_proofs q WHERE q.user_id=p.user_id
              AND p.intent_hash=q.intent_hash AND p.email_hash=q.email_hash
              AND p.confirmed_at=q.confirmed_at AND p.expires_at=q.expires_at
              AND p.legal_version=q.legal_version)))
        ORDER BY a.id
    """).fetchall()
    detached = db.execute("""
        SELECT a.user_id,a.id FROM ref.user_auth a WHERE NOT EXISTS (
            SELECT 1 FROM main.user_auth b WHERE a.user_id=b.user_id AND a.id=b.id
            AND a.created_at=b.created_at AND a.provider=b.provider AND a.provider_uid=b.provider_uid)
        ORDER BY a.user_id,a.id
    """).fetchall()
    return dict(missing=missing, disabled=disabled, detached=detached)


def _apply_rows(db, rows, query, types):
    if not isinstance(rows, list):
        raise ValueError("删除清单条目不是列表")
    for row in rows:
        if (
            not isinstance(row, list)
            or len(row) != len(types)
            or any(type(value) is not kind for value, kind in zip(row, types, strict=True))
            or db.execute(query, row).rowcount != 1
        ):
            raise ValueError("删除清单条目与参照不符或重复")


def apply(db, data):
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not isinstance(data, dict) or data.keys() != {"missing", "disabled", "detached"}:
        raise ValueError("删除清单缺少撤销依据")
    missing = data["missing"]
    if not isinstance(missing, dict) or missing.keys() != tables.intersection(PRIVATE):
        raise ValueError("删除清单实体类型与参照不一致")
    for table, fields in PRIVATE.items():
        if table in missing:
            where = " AND ".join(f"{col}=?" for col, _ in fields)
            _apply_rows(
                db,
                missing[table],
                f"DELETE FROM {table} WHERE {where}",
                [kind for _, kind in fields],
            )
    _apply_rows(
        db,
        data["disabled"],
        "UPDATE users SET status='banned' WHERE id=? AND status='active'",
        [int],
    )
    _apply_rows(db, data["detached"], "DELETE FROM user_auth WHERE user_id=? AND id=?", [int, int])
