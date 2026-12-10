"""星光规则（原型 v3 W1）。

星光只来自真实行为，不设任何直接发星光的接口，也不写死演示余额。
每条规则对应一个真实行为事件，(user_id, source, ref) 唯一保证同一
行为只发一次；重复同步 / 重复提交不会重复发。

规则（金额为本批定稿，改动须同步更新回报与前端文案）：
- focus：一次有效专注会话（实际时长 >= 25 分钟、非冲突）+10，
  ref=专注会话记录 id；由 services/session_records.refresh_facts 在
  会话事实落库时发放。历史会话在下一次同步时一次性补发（每会话一次）。
- task：任务由未完成变为已完成 +5，ref=任务记录 id（同一任务只发一次，
  取消完成再完成不重复发）；
  由 services/sync.execute_commands 在 done 0→1 跃迁时发放。
- checkin：每日打卡 +5，ref=打卡日期；由 v3 打卡端点发放，重复打卡不发。
- paper：记录一次套卷得分 +5，ref=年份:科目:刷次自然键（删后重建不重复发）；
  由 v3 套卷端点发放。
- review：提交一次专注复盘 +2，ref=专注会话 id（同一会话只发一次，且须有
  真实专注会话事实）；由 v3 复盘端点发放，会话后到时由 refresh_facts 补发。

兑换不走事件表：余额 = star_events 合计 − redemptions 合计。
"""

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from ..models.v3 import Redemption, StarEvent

# source -> 单次星光
STAR_RULES = {
    "focus": 10,
    "task": 5,
    "checkin": 5,
    "paper": 5,
    "review": 2,
}

# 专注会话计入星光的最短实际时长（秒）：25 分钟。
FOCUS_MIN_SECONDS = 25 * 60


def award_stars(db, user_id: int, source: str, ref: str) -> bool:
    """按规则发一次星光；已发过返回 False，未发过写入并返回 True。

    先查后插：调用方都在写锁内（sync_write_lock / account_write），
    并发重复提交的窗口可忽略；唯一约束是最后一道防线。
    """
    amount = STAR_RULES[source]
    exists = db.scalar(
        select(StarEvent.id).where(
            StarEvent.user_id == user_id,
            StarEvent.source == source,
            StarEvent.ref == ref,
        )
    )
    if exists is not None:
        return False
    try:
        with db.begin_nested():  # SAVEPOINT：冲突只回滚本次插入，不动外层事务
            db.add(StarEvent(user_id=user_id, source=source, amount=amount, ref=ref))
            db.flush()
    except IntegrityError:
        return False
    return True


def award_task_stars(db, user_id: int, task_id: str) -> bool:
    """任务完成星光：同一任务只发一次。

    历史 ref 形如 ``任务id#revision``（取消再完成可重复发），新 ref 只用
    任务 id；发放前同时查两种形态，避免上线后老任务再发一次。
    """
    legacy = task_id.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    exists = db.scalar(
        select(StarEvent.id).where(
            StarEvent.user_id == user_id,
            StarEvent.source == "task",
            or_(
                StarEvent.ref == task_id,
                StarEvent.ref.like(f"{legacy}#%", escape="\\"),
            ),
        )
    )
    if exists is not None:
        return False
    return award_stars(db, user_id, "task", task_id)


def star_balance(db, user_id: int) -> int:
    """当前可用星光 = 收入事件合计 − 兑换合计。"""
    earned = db.scalar(
        select(func.coalesce(func.sum(StarEvent.amount), 0)).where(StarEvent.user_id == user_id)
    )
    spent = db.scalar(
        select(func.coalesce(func.sum(Redemption.cost), 0)).where(Redemption.user_id == user_id)
    )
    return int(earned or 0) - int(spent or 0)
