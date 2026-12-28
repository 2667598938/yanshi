// Only explicit null means a purchase without a deadline. Older snapshots
// without the field follow the same 365-day default as fulfillment.
export function productBenefit(product) {
  if (product.kind !== 'token') return `有效期 ${product.days} 天 · 到期不自动续费`
  const duration =
    product.token_valid_days === null
      ? '无固定到期日，会员到期后仍可用'
      : `有效期 ${product.token_valid_days || 365} 天`
  return `${product.token_units} 点 AI 额度 · ${duration}`
}
