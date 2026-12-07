"""Isolated free AI limits. Supplier budgets remain reserved until billing is known."""

import json

from sqlalchemy import case, func, select

from ..errors import ApiError
from ..models import Config
from ..models.ai import AIFreeReservation
from .ai_model_governance import lock_configuration


def read_policy(db, key):
    row = db.get(Config, key, populate_existing=True)
    return json.loads(row.config_value) if row else None


def _policies(db, user_id, connection_id, model_id):
    user = read_policy(db, f'ai_free_limits:user:{user_id}')
    budgets = (
        read_policy(db, 'ai_free_limits:platform'),
        read_policy(db, f'ai_free_limits:connection:{connection_id}'),
        read_policy(db, f'ai_free_limits:model:{model_id}'),
    )
    if not user or any(not policy or policy.get('paused') for policy in (user, *budgets)):
        raise ApiError(409, 40925, '免费 AI 未配置完整或已暂停')
    return user, budgets


def reserve(db, run, connection_id, at):
    # Shared configuration lock serializes the platform budget even across users and workers.
    lock_configuration(db)
    user, budgets = _policies(db, run.user_id, connection_id, run.model_id)
    currency = budgets[0]['currency']
    ceiling = budgets[-1].get('max_request_minor')
    if not ceiling or any(row['currency'] != currency for row in budgets):
        raise ApiError(409, 40925, '免费 AI 需要同币种预算和已核对的单次成本上限')

    day = at.date().isoformat()
    entry = AIFreeReservation
    active = (entry.day == day, entry.state != 'released')
    tokens = run.policy['input_max'] + run.policy['max_output']
    consumed = db.scalar(select(func.coalesce(func.sum(func.coalesce(entry.actual_tokens, entry.token_ceiling)), 0))
                         .where(*active, entry.user_id == run.user_id))
    if consumed + tokens > user['daily_tokens']:
        raise ApiError(429, 42925, '免费 AI 今日 Token 额度不足')

    total, connection_total, model_total, mismatches = db.execute(select(
        func.coalesce(func.sum(entry.cost_ceiling_minor), 0),
        func.coalesce(func.sum(case((entry.connection_id == connection_id, entry.cost_ceiling_minor), else_=0)), 0),
        func.coalesce(func.sum(case((entry.model_id == run.model_id, entry.cost_ceiling_minor), else_=0)), 0),
        func.count().filter(entry.currency != currency),
    ).where(*active)).one()
    if mismatches or any(used + ceiling > policy['daily_minor']
                         for used, policy in zip((total, connection_total, model_total), budgets)):
        raise ApiError(429, 42926, '免费 AI 今日供应商预算不足')
    db.add(entry(run_id=run.id, day=day, user_id=run.user_id, connection_id=connection_id,
                 model_id=run.model_id, currency=currency, token_ceiling=tokens,
                 cost_ceiling_minor=ceiling, state='reserved'))


def can_dispatch(db, run, at):
    lock_configuration(db)
    entry = db.get(AIFreeReservation, run.id)
    if entry is None or entry.day != at.date().isoformat():
        return False
    try:
        _policies(db, run.user_id, entry.connection_id, run.model_id)
    except ApiError:
        return False
    return True


def finish(db, run):
    lock_configuration(db)
    entry = db.get(AIFreeReservation, run.id)
    if run.dispatched_at is None:
        entry.actual_tokens = 0
        entry.state = 'released'
    else:
        inputs, outputs = run.input_tokens, run.output_tokens
        if (type(inputs) is int and type(outputs) is int and 0 <= inputs <= run.policy['input_max']
                and 0 <= outputs <= run.policy['max_output']):
            entry.actual_tokens = inputs + outputs
        entry.state = 'awaiting_statement'


def summary(db, scope, target, policy, at):
    day = at.date().isoformat()
    entry = AIFreeReservation
    query = select(entry).where(entry.day == day).subquery()
    columns = query.c
    scope_filter = {
        'users': columns.user_id,
        'providers': columns.connection_id,
        'models': columns.model_id,
    }.get(scope)
    currency = policy.get('currency') if policy else None
    statement = select(
        func.count().label('requests'),
        func.coalesce(func.sum(columns.actual_tokens), 0).label('known_tokens'),
        func.coalesce(func.sum(columns.token_ceiling).filter(
            columns.actual_tokens.is_(None), columns.state != 'released',
        ), 0).label('held_tokens'),
        func.coalesce(func.sum(columns.cost_ceiling_minor).filter(columns.state != 'released'), 0).label('held_minor'),
        func.count().filter(columns.state == 'awaiting_statement').label('awaiting_statement'),
        func.count().filter(columns.state != 'released', columns.currency != currency).label('currency_mismatches'),
    )
    if scope_filter is not None:
        statement = statement.where(scope_filter == (int(target) if scope == 'users' else target))
    row = db.execute(statement).one()
    comparable = currency is not None and not row.currency_mismatches
    return {
        'day': day, 'requests': row.requests, 'known_tokens': int(row.known_tokens),
        'held_tokens': int(row.held_tokens), 'awaiting_statement': row.awaiting_statement,
        'held_minor': int(row.held_minor) if comparable else None, 'currency': currency,
        'warning': (row.held_minor * 100 >= policy['daily_minor'] * policy['warning_percent']) if comparable else None,
    }
