import { fmtDateTime } from './time'

// Historical campaign timestamps without an offset are UTC.
function deadline(value) {
  if (!value) return null
  const date = new Date(/(Z|[+-]\d\d:\d\d)$/i.test(value) ? value : value + 'Z')
  return Number.isFinite(date.getTime()) ? date : null
}

export function campaignTerms(item) {
  const days = Number(item.reward_valid_days) || 30
  const review = item.auto_approve === false ? '审核通过后发放，' : ''
  if (item.reward_type === 'token_units') {
    return review + `额度自发放起有效 ${item.token_valid_days || days} 天`
  }
  if (item.reward_type === 'coupon' && item.reward_value?.kind === 'token_units') {
    return review + `自发券起 ${days} 天内兑换，兑换后额度有效 ${item.token_valid_days || 30} 天`
  }
  return ''
}

export function ticketExpired(ticket, now) {
  if (ticket.kind !== 'token_units') return false
  const limit = deadline(ticket.expires_at)
  return (
    ticket.status === 'expired' || (ticket.status === 'active' && limit !== null && now >= limit)
  )
}

function grantText(units, stamp, now) {
  const limit = deadline(stamp)
  const label = units == null ? 'AI 额度' : units + ' 点 AI 额度'
  if (!limit) return label + ' · 到期时间待核对'
  return (
    label +
    ' · ' +
    (now >= limit ? '已过期（' + fmtDateTime(limit) + '）' : '有效至 ' + fmtDateTime(limit))
  )
}

export function ticketTerms(ticket, now) {
  if (ticket.kind !== 'token_units') return ''
  if (ticket.status === 'used') return grantText(ticket.value?.units, ticket.token_expires_at, now)
  const limit = deadline(ticket.expires_at)
  if (ticketExpired(ticket, now))
    return '额度券已过期' + (limit ? '（' + fmtDateTime(limit) + '）' : '')
  if (ticket.status !== 'active') return ''
  const end = limit ? '请在 ' + fmtDateTime(limit) + ' 前兑换' : '兑换截止时间待核对'
  const label = ticket.value?.units == null ? 'AI 额度券' : ticket.value.units + ' 点 AI 额度券'
  return `${label} · ${end}，兑换后额度有效 ${ticket.token_valid_days || 30} 天`
}

export function claimTerms(item, now) {
  const snapshot = item.reward_snapshot
  if (!snapshot) return ''
  if (item.status === 'pending') {
    if (
      snapshot.valid_days == null &&
      (snapshot.type === 'token_units' ||
        (snapshot.type === 'coupon' && snapshot.value?.kind === 'token_units'))
    )
      return '有效期待核对'
    return campaignTerms({
      reward_type: snapshot.type,
      reward_value: snapshot.value,
      reward_valid_days: snapshot.valid_days,
      auto_approve: false,
    })
  }
  if (item.status !== 'granted') return ''
  if (snapshot.type === 'token_units') {
    return grantText(snapshot.token_units ?? snapshot.value?.units, snapshot.token_expires_at, now)
  }
  return item.coupon ? ticketTerms(item.coupon, now) : ''
}

export function manualGiftTerms(order, now = Date.now()) {
  if (order?.source !== 'gift' || order.product?.kind !== 'token') return ''
  const days = order.product.token_valid_days
  const period = days > 0 ? ' · 有效期 ' + days + ' 天' : ''
  const limit = deadline(order.token_expires_at)
  const end = !limit
    ? '到期时间待核对'
    : now >= limit
      ? '已过期（' + fmtDateTime(limit) + '）'
      : '有效至 ' + fmtDateTime(limit)
  return (
    '后台赠送 · ' +
    order.product.token_units +
    ' 点 AI 额度' +
    period +
    '\n' +
    end +
    (limit ? '（本地时间）' : '')
  )
}

export function bucketDeadline(bucket, now = Date.now()) {
  // Only the explicit null in a current response denotes an open-ended purchase.
  if (bucket.expires_at === null) return '无固定到期日'
  const limit = deadline(bucket.expires_at)
  if (!limit) return '到期时间待核对'
  return (bucket.expired || now >= limit ? '已过期 · ' : '有效至 ') + fmtDateTime(limit)
}
