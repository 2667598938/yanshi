export const pricingBases = {
  per_million_tokens: '每百万 Token',
  per_request: '按次',
}

export const tokenPriceFields = [
  ['input', '输入价格'],
  ['output', '输出价格'],
  ['cache_read', '缓存读取价格'],
  ['cache_write', '缓存创建价格'],
  ['cache_write_1h', '1 小时缓存创建价格'],
]
const requestPriceFields = [['per_request', '每次价格']]
const decimalPattern = /^(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,8})?$/
const currencyPattern = /^[A-Z]{3}$/
export const isPriceDecimal = (value) => typeof value === 'string' && decimalPattern.test(value)
export const fieldsForBasis = (basis) =>
  basis === 'per_request' ? requestPriceFields : tokenPriceFields

export function blankTier(source = {}) {
  return {
    condition: source.condition ?? '',
    ...Object.fromEntries(
      [...tokenPriceFields, ...requestPriceFields].map(([key]) => [key, source[key] ?? '']),
    ),
  }
}

export function pricingForm(draft) {
  return {
    basis: draft?.basis ?? 'per_million_tokens',
    priceUnit: draft?.unit === 'platform_credit' ? 'platform_credit' : 'currency',
    currency: draft?.unit && draft.unit !== 'platform_credit' ? draft.unit : 'CNY',
    tiers: draft?.tiers?.length ? draft.tiers.map(blankTier) : [blankTier()],
    group: draft?.group ?? '',
    groupMultiplier: draft?.group_multiplier ?? '',
    source: draft?.source ?? '',
    conversionCurrency: draft?.credit_conversion?.currency ?? '',
    currencyPerCredit: draft?.credit_conversion?.currency_per_credit ?? '',
  }
}

function checkPrice(value, label) {
  if (!isPriceDecimal(value))
    throw new Error(`${label}须为非负十进制数，最多 9 位整数和 8 位小数。`)
}

export function pricingPayload(form) {
  const currency = form.currency.trim().toUpperCase()
  const unit = form.priceUnit === 'platform_credit' ? 'platform_credit' : currency
  if (unit !== 'platform_credit' && !currencyPattern.test(unit))
    throw new Error('币种须为三个英文字母。')
  if (form.tiers.length < 1 || form.tiers.length > 12)
    throw new Error('价目必须包含 1 至 12 个档位。')
  const conditions = new Set(form.tiers.map(({ condition }) => condition.trim()))
  if (form.tiers.length > 1 && (conditions.has('') || conditions.size !== form.tiers.length)) {
    throw new Error('多档费率须填写各自不同的适用条件。')
  }
  const tiers = form.tiers.map((tier, i) => {
    const condition = tier.condition.trim()
    const result = condition ? { condition } : {}
    for (const [key, label] of fieldsForBasis(form.basis)) {
      const value = tier[key].trim()
      if (!value && key.startsWith('cache_')) continue
      checkPrice(value, `第 ${i + 1} 档${label}`)
      result[key] = value
    }
    return result
  })
  const result = { basis: form.basis, unit, tiers }
  if (form.group.trim()) result.group = form.group.trim()
  if (form.source.trim()) result.source = form.source.trim()
  if (form.groupMultiplier.trim()) {
    checkPrice(form.groupMultiplier.trim(), '分组倍率')
    result.group_multiplier = form.groupMultiplier.trim()
  }
  if (
    unit === 'platform_credit' &&
    (form.conversionCurrency.trim() || form.currencyPerCredit.trim())
  ) {
    const conversionCurrency = form.conversionCurrency.trim().toUpperCase()
    const amount = form.currencyPerCredit.trim()
    if (!currencyPattern.test(conversionCurrency)) throw new Error('换算币种须为三个英文字母。')
    checkPrice(amount, '每额度换算金额')
    result.credit_conversion = { currency: conversionCurrency, currency_per_credit: amount }
  }
  return result
}

export function pricingAuditRows(draft) {
  if (!draft) return [['供应商价目草稿', '未设置']]
  if (!Object.hasOwn(pricingBases, draft.basis) || !Array.isArray(draft.tiers)) return []
  const rows = [
    ['草稿计价方式', pricingBases[draft.basis]],
    [
      '草稿计价单位',
      draft.unit === 'platform_credit'
        ? '站内额度'
        : currencyPattern.test(draft.unit)
          ? draft.unit
          : '未提供',
    ],
  ]
  if (typeof draft.group === 'string' && draft.group) rows.push(['草稿分组', draft.group])
  if (isPriceDecimal(draft.group_multiplier)) rows.push(['草稿分组倍率', draft.group_multiplier])
  if (typeof draft.source === 'string' && draft.source) rows.push(['草稿来源', draft.source])
  const conversion = draft.credit_conversion
  if (
    draft.unit === 'platform_credit' &&
    currencyPattern.test(conversion?.currency) &&
    isPriceDecimal(conversion?.currency_per_credit)
  ) {
    rows.push(['每额度换算', `${conversion.currency_per_credit} ${conversion.currency}`])
  }
  for (const [i, tier] of draft.tiers.entries()) {
    if (!tier || typeof tier !== 'object') continue
    const label = `草稿第 ${i + 1} 档`
    if (typeof tier.condition === 'string' && tier.condition)
      rows.push([`${label}条件`, tier.condition])
    for (const [key, field] of fieldsForBasis(draft.basis)) {
      if (isPriceDecimal(tier[key])) rows.push([`${label}${field}`, tier[key]])
    }
  }
  return rows
}
