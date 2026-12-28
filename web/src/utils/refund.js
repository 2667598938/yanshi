export const REFUND_STATUS = {
  requested: '待审核',
  approved: '已通过',
  processing: '退款中',
  failed: '退款失败',
  success: '已退款',
  rejected: '已驳回',
}

export function needsManualReview(refund, expired = refund.credit?.expired) {
  return (
    expired &&
    !refund.held_units &&
    refund.benefit_units > 0 &&
    ['requested', 'failed'].includes(refund.status)
  )
}
