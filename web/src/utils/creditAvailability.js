const reasons = {
  wallet_disabled: '额度消费未开放',
  free_mode: '当前使用免费模式',
  no_model: '暂时没有可用的文本模型',
  pricing_invalid: '模型价目暂不可用',
  budget_missing: '服务预算尚未配置',
  budget_paused: '服务预算已暂停',
  budget_invalid: '服务预算暂不可用',
  budget_exhausted: '服务预算已用尽',
  payment_disabled: '购买通道未开放',
  empty_balance: '当前可用余额为零',
}
export function creditReason(code) {
  return Object.hasOwn(reasons, code) ? reasons[code] : '额度服务暂不可用'
}
export function validAvailability(data) {
  return (
    typeof data?.can_spend === 'boolean' &&
    typeof data.can_buy_credits === 'boolean' &&
    Array.isArray(data.models) &&
    data.models.every(
      (m) => typeof m?.model_id === 'string' && typeof m.credit_quotable === 'boolean',
    ) &&
    ['available', 'reserved'].every(
      (k) => Number.isSafeInteger(data.balance?.[k]) && data.balance[k] >= 0,
    )
  )
}
