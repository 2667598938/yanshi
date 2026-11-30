"""原型 v3 后端基础（W1）：挖空背诵 / 套卷得分 / 星光与奖励 / 专注复盘 /
请假与签到 / 高光 / 快捷任务槽 / 生物钟 / 复试调剂。"""
from alembic import op
import sqlalchemy as sa
revision = '68fa3d9f4664'
down_revision = 'd4e5f6a7b8c9'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'v3_cloze_cards',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('front', sa.Text(), nullable=False),
        sa.Column('answer', sa.String(500), nullable=False),
        sa.Column('subject', sa.String(100), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_v3_cloze_cards_user_id', 'v3_cloze_cards', ['user_id'])
    op.create_table(
        'v3_paper_scores',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('year', sa.Integer(), nullable=False),
        sa.Column('subject', sa.String(100), nullable=False),
        sa.Column('score', sa.Float(), nullable=False),
        sa.Column('attempt', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint(
            'user_id', 'year', 'subject', 'attempt',
            name='uq_v3_paper_scores_user_year_subject_attempt',
        ),
    )
    op.create_index('ix_v3_paper_scores_user_id', 'v3_paper_scores', ['user_id'])
    op.create_table(
        'v3_star_events',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('source', sa.String(40), nullable=False),
        sa.Column('amount', sa.Integer(), nullable=False),
        sa.Column('ref', sa.String(200), nullable=False, server_default=''),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint(
            'user_id', 'source', 'ref', name='uq_v3_star_events_user_source_ref'
        ),
    )
    op.create_index('ix_v3_star_events_user_id', 'v3_star_events', ['user_id'])
    op.create_table(
        'v3_rewards',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('cost', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_v3_rewards_user_id', 'v3_rewards', ['user_id'])
    op.create_table(
        'v3_redemptions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('reward_id', sa.Integer(), sa.ForeignKey('v3_rewards.id'), nullable=False),
        sa.Column('reward_title', sa.String(200), nullable=False, server_default=''),
        sa.Column('cost', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_v3_redemptions_user_id', 'v3_redemptions', ['user_id'])
    op.create_table(
        'v3_focus_reviews',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('session_id', sa.String(500), nullable=True),
        sa.Column('rating', sa.Integer(), nullable=False),
        sa.Column('note', sa.String(500), nullable=False, server_default=''),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_v3_focus_reviews_user_id', 'v3_focus_reviews', ['user_id'])
    op.create_table(
        'v3_leave_passes',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('date', sa.String(10), nullable=False),
        sa.Column('reason', sa.String(300), nullable=False, server_default=''),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('user_id', 'date', name='uq_v3_leave_passes_user_date'),
    )
    op.create_index('ix_v3_leave_passes_user_id', 'v3_leave_passes', ['user_id'])
    op.create_table(
        'v3_checkins',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('date', sa.String(10), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('user_id', 'date', name='uq_v3_checkins_user_date'),
    )
    op.create_index('ix_v3_checkins_user_id', 'v3_checkins', ['user_id'])
    op.create_table(
        'v3_highlights',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('date', sa.String(10), nullable=False),
        sa.Column('text', sa.String(500), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_v3_highlights_user_id', 'v3_highlights', ['user_id'])
    op.create_index('ix_v3_highlights_date', 'v3_highlights', ['date'])
    op.create_table(
        'v3_quick_task_slots',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('subject', sa.String(100), nullable=True),
        sa.Column('minutes', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('sort', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_index('ix_v3_quick_task_slots_user_id', 'v3_quick_task_slots', ['user_id'])
    op.create_table(
        'v3_bio_clock_checks',
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), primary_key=True),
        sa.Column('date', sa.String(10), primary_key=True),
        sa.Column('item_key', sa.String(40), primary_key=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
    )
    op.create_table(
        'v3_admission_profiles',
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), primary_key=True),
        sa.Column('initial_total', sa.Integer(), nullable=True),
        sa.Column('initial_full', sa.Integer(), nullable=False, server_default='500'),
        sa.Column('retest_total', sa.Integer(), nullable=True),
        sa.Column('retest_full', sa.Integer(), nullable=False, server_default='100'),
        sa.Column('initial_weight', sa.Float(), nullable=False, server_default='0.6'),
        sa.Column('target_total', sa.Integer(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
    )
    op.create_table(
        'v3_admission_choices',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('school', sa.String(100), nullable=False),
        sa.Column('major', sa.String(200), nullable=False),
        sa.Column('locked_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint(
            'user_id', 'school', 'major',
            name='uq_v3_admission_choices_user_school_major',
        ),
    )
    op.create_index('ix_v3_admission_choices_user_id', 'v3_admission_choices', ['user_id'])


def downgrade():
    for table in (
        'v3_admission_choices',
        'v3_admission_profiles',
        'v3_bio_clock_checks',
        'v3_quick_task_slots',
        'v3_highlights',
        'v3_checkins',
        'v3_leave_passes',
        'v3_focus_reviews',
        'v3_redemptions',
        'v3_rewards',
        'v3_star_events',
        'v3_paper_scores',
        'v3_cloze_cards',
    ):
        op.drop_table(table)
