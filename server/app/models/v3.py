"""原型 v3 新增模型（W1：后端基础）。

全部为当前登录用户本人的数据：每行都有 user_id，所有查询都按
user_id = 当前用户过滤；跨用户访问按不存在处理（404）。

日期口径：与专注会话 SessionFact.study_date 一致，取北京时间
（UTC+8）的 YYYY-MM-DD 字符串；库内时间戳仍用项目统一的 naive UTC。
"""

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)

from ..database import Base
from ..time import utcnow


class ClozeCard(Base):
    """挖空背诵卡：正面文本含挖空，答案单独存。"""

    __tablename__ = "v3_cloze_cards"
    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    front = Column(Text, nullable=False)
    answer = Column(String(500), nullable=False)
    subject = Column(String(100), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow)


class PaperScore(Base):
    """历年真题套卷得分：attempt 从 1 开始，区分同一套卷的各次练习。"""

    __tablename__ = "v3_paper_scores"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "year",
            "subject",
            "attempt",
            name="uq_v3_paper_scores_user_year_subject_attempt",
        ),
        Index("uq_v3_paper_mock_session", "user_id", "mock_session_id", unique=True),
    )
    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    year = Column(Integer, nullable=False)
    subject = Column(String(100), nullable=False)
    score = Column(Float, nullable=False)
    total_score = Column(Integer)
    mock_session_id = Column(String(500))
    elapsed_min = Column(Integer)
    weak_point = Column(String(100))
    error_reason = Column(String(16))
    attempt = Column(Integer, nullable=False, default=1, server_default="1")
    created_at = Column(DateTime, nullable=False, default=utcnow)


class StarEvent(Base):
    """星光流水：只增不改；余额 = 收入事件合计 − 兑换合计。

    (user_id, source, ref) 唯一：同一真实行为只发一次星光，
    同步重放 / 重复提交不会重复发。
    """

    __tablename__ = "v3_star_events"
    __table_args__ = (
        UniqueConstraint("user_id", "source", "ref", name="uq_v3_star_events_user_source_ref"),
    )
    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    source = Column(String(40), nullable=False)
    amount = Column(Integer, nullable=False)
    ref = Column(String(200), nullable=False, default="", server_default="")
    created_at = Column(DateTime, nullable=False, default=utcnow)


class Reward(Base):
    """奖励商店目录：user_id 为空是官方默认目录，否则为用户自定义。"""

    __tablename__ = "v3_rewards"
    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=True, index=True)
    title = Column(String(200), nullable=False)
    cost = Column(Integer, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class Redemption(Base):
    """兑换记录：cost / reward_title 为兑换时快照，奖励删除后仍可查。"""

    __tablename__ = "v3_redemptions"
    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    reward_id = Column(ForeignKey("v3_rewards.id"), nullable=False)
    reward_title = Column(String(200), nullable=False, default="", server_default="")
    cost = Column(Integer, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class FocusReview(Base):
    """10 秒专注复盘：评分 1–5 + 一句话卡点或高光。"""

    __tablename__ = "v3_focus_reviews"
    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    session_id = Column(String(500), nullable=True)
    rating = Column(Integer, nullable=False)
    note = Column(String(500), nullable=False, default="", server_default="")
    created_at = Column(DateTime, nullable=False, default=utcnow)


class LeavePass(Base):
    """请假条：每月限额 2 张（接口内强制），同一天只能用一张。"""

    __tablename__ = "v3_leave_passes"
    __table_args__ = (UniqueConstraint("user_id", "date", name="uq_v3_leave_passes_user_date"),)
    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    date = Column(String(10), nullable=False)
    reason = Column(String(300), nullable=False, default="", server_default="")
    created_at = Column(DateTime, nullable=False, default=utcnow)


class Checkin(Base):
    """每日打卡：每天一条，幂等。"""

    __tablename__ = "v3_checkins"
    __table_args__ = (UniqueConstraint("user_id", "date", name="uq_v3_checkins_user_date"),)
    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    date = Column(String(10), nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class Highlight(Base):
    """今日高光：一天可记多条。"""

    __tablename__ = "v3_highlights"
    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    date = Column(String(10), nullable=False, index=True)
    text = Column(String(500), nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class QuickTaskSlot(Base):
    """快捷任务槽：点“开始”即按槽内容创建一个真实任务。"""

    __tablename__ = "v3_quick_task_slots"
    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    subject = Column(String(100), nullable=True)
    minutes = Column(Integer, nullable=False, default=0, server_default="0")
    sort = Column(Integer, nullable=False, default=0, server_default="0")
    created_at = Column(DateTime, nullable=False, default=utcnow)


class BioClockCheck(Base):
    """考场生物钟勾选：行存在 = 当天该项已勾选，取消即删行。"""

    __tablename__ = "v3_bio_clock_checks"
    user_id = Column(ForeignKey("users.id"), primary_key=True)
    date = Column(String(10), primary_key=True)
    item_key = Column(String(40), primary_key=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class AdmissionProfile(Base):
    """复试调剂档案：每用户单条；权重为初试占比（0–1）。"""

    __tablename__ = "v3_admission_profiles"
    user_id = Column(ForeignKey("users.id"), primary_key=True)
    initial_total = Column(Integer, nullable=True)
    initial_full = Column(Integer, nullable=False, default=500, server_default="500")
    retest_total = Column(Integer, nullable=True)
    retest_full = Column(Integer, nullable=False, default=100, server_default="100")
    initial_weight = Column(Float, nullable=False, default=0.6, server_default="0.6")
    target_total = Column(Integer, nullable=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow)


class AdmissionChoice(Base):
    """调剂志愿：locked_at 非空 = 锁定期内，解锁即置空。"""

    __tablename__ = "v3_admission_choices"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "school",
            "major",
            name="uq_v3_admission_choices_user_school_major",
        ),
    )
    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    school = Column(String(100), nullable=False)
    major = Column(String(200), nullable=False)
    locked_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class Passage(Base):
    __tablename__ = "study_passages"
    user_id = Column(ForeignKey("users.id"), primary_key=True)
    key = Column(String(32), primary_key=True)
    version = Column(Integer, primary_key=True)
    title = Column(String(120), nullable=False)
    content = Column(Text, nullable=False)


class PassageMark(Base):
    __tablename__ = "study_passage_marks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "key", "version"],
            ["study_passages.user_id", "study_passages.key", "study_passages.version"],
            ondelete="CASCADE",
        ),
    )
    user_id = Column(Integer, primary_key=True)
    id = Column(String(32), primary_key=True)
    key = Column(String(32), nullable=False)
    version = Column(Integer, nullable=False)
    payload = Column(Text, nullable=False)


class ClozeVersion(Base):
    __tablename__ = "v3_cloze_versions"
    card_id = Column(ForeignKey("v3_cloze_cards.id", ondelete="CASCADE"), primary_key=True)
    version = Column(Integer, primary_key=True)
    payload = Column(Text, nullable=False)


class ClozeCycle(Base):
    """当前卡片版本的复习策略快照和待结算实例。"""

    __tablename__ = "v3_cloze_cycles"
    __table_args__ = (
        ForeignKeyConstraint(
            ["card_id", "version"],
            ["v3_cloze_versions.card_id", "v3_cloze_versions.version"],
            ondelete="CASCADE",
        ),
    )
    card_id = Column(Integer, primary_key=True)
    version = Column(Integer, primary_key=True)
    occurrence = Column(String(32), nullable=True)
    state = Column(Text, nullable=False)


class ClozeAttempt(Base):
    """逐空自评和结算回执不拆分提交。自由练习永不占用正式实例。"""

    __tablename__ = "v3_cloze_attempts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["card_id", "version"],
            ["v3_cloze_versions.card_id", "v3_cloze_versions.version"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("user_id", "command_id", name="uq_cloze_command"),
        UniqueConstraint("occurrence", name="uq_cloze_settlement"),
        Index("ix_cloze_attempt_history", "card_id", "version", "id"),
    )
    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False)
    card_id = Column(Integer, nullable=False)
    version = Column(Integer, nullable=False)
    command_id = Column(String(64), nullable=False)
    occurrence = Column(String(32), nullable=True)
    signature = Column(String(64), nullable=False)
    receipt = Column(Text, nullable=False)


class PassagePDF(Base):
    __tablename__ = "study_passage_pdfs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "key", "version"],
            ["study_passages.user_id", "study_passages.key", "study_passages.version"],
            ondelete="CASCADE",
        ),
    )
    user_id = Column(Integer, primary_key=True)
    key = Column(String(32), primary_key=True)
    version = Column(Integer, primary_key=True)
    source_hash = Column(String(64), nullable=False)
    pages = Column(Text, nullable=False)
