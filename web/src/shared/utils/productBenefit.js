// Only explicit null means a purchase without a deadline. Older snapshots
// without the field follow the same 365-day default as fulfillment.
export function productBenefit(product) {
  if (product.kind !== 'token') {
    const period = product.calendar_months
      ? product.calendar_months + ' 个月'
      : product.days + ' 天'
    return `有效期 ${period} · 到期不自动续费`
  }
  const duration =
    product.token_valid_days === null
      ? '无固定到期日，会员到期后仍可用'
      : `有效期 ${product.token_valid_days || 365} 天`
  return `${product.token_units} 点 AI 额度 · ${duration}`
}

// A review hint only. Limited-time promotions and gift terms can legitimately
// appear in a description, so never remove text or alter an existing order.
export function expiryCopyFields(product) {
  if (product.kind !== 'token') return []
  const fields = [
    ['商品名称', product.title],
    ['一句介绍', product.description],
    ['标签', product.badge],
    ...(product.perks || []).map((text, index) => ['亮点 ' + (index + 1), text]),
  ]
  const duration =
    /[0-9零〇一二三四五六七八九十百千万两半]+(?:个)?(?:天|日|周|星期|月|年|小时|days?|months?|years?)|[年月季]包|有效期|过期|到期|失效|清零|截止|限期|限时|期满|时效|当月|年底|永久|expires?/i
  return fields
    .filter(([, text]) => {
      const value = String(text || '')
        .normalize('NFKC')
        .replace(/\s+/g, '')
        .replace(
          /无固定到期日?|无固定有效期|不(?:会)?过期|不随会员到期(?:而)?失效|会员到期后仍可用/g,
          '',
        )
      return duration.test(value)
    })
    .map(([name]) => name)
}
