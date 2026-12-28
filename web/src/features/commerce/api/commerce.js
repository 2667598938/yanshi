import { http } from '../../../platform/http/client'

export const vipApi = {
  status: () => http.get('/vip/status'),
  plans: () => http.get('/vip/plans'),
  redeem: (code) => http.post('/vip/redeem', { code }),
}

export const commerceApi = {
  products: () => http.get('/commerce/products', { auth: false }),
  createManualOrder: (sku, idempotencyKey, note = '', couponCode = '') =>
    http.post('/commerce/manual-orders', {
      sku,
      idempotency_key: idempotencyKey,
      note,
      coupon_code: couponCode,
    }),
  manualOrders: () => http.get('/commerce/manual-orders'),
  manualOrder: (orderNo) => http.get(`/commerce/manual-orders/${orderNo}`),
  markManualContacted: (orderNo) => http.post(`/commerce/manual-orders/${orderNo}/contacted`, {}),
  submitManualProof: (orderNo, proofKeys, note = '') =>
    http.post(`/commerce/manual-orders/${orderNo}/proof`, { proof_keys: proofKeys, note }),
  cancelManualOrder: (orderNo) => http.post(`/commerce/manual-orders/${orderNo}/cancel`, {}),
  createOrder: (sku, idempotencyKey, couponCode = '') =>
    http.post('/commerce/orders', {
      sku,
      idempotency_key: idempotencyKey,
      coupon_code: couponCode,
    }),
  cancelOrder: (orderNo) => http.post(`/commerce/orders/${orderNo}/cancel`, {}),
  orders: () => http.get('/commerce/orders'),
  order: (orderNo) => http.get(`/commerce/orders/${orderNo}`),
  pay: (orderNo, provider = 'sandbox') =>
    http.post(`/commerce/orders/${orderNo}/pay`, { provider }),
  sandboxPay: (orderNo) => http.post(`/commerce/orders/${orderNo}/sandbox-pay`, {}),
  refund: (orderNo, reason, amountCents = null) =>
    http.post('/commerce/refunds', { order_no: orderNo, reason, amount_cents: amountCents }),
}

export const marketingApi = {
  campaigns: (placement = 'activity') => http.get('/marketing/campaigns', { query: { placement } }),
  claim: (campaignId, idempotencyKey) =>
    http.post(`/marketing/campaigns/${campaignId}/claim`, { idempotency_key: idempotencyKey }),
  event: (campaignId, kind, eventKey = '') =>
    http.post(`/marketing/campaigns/${campaignId}/event`, { kind, event_key: eventKey }),
  claims: () => http.get('/marketing/claims'),
  coupons: () => http.get('/marketing/coupons'),
  redeem: (code) => http.post(`/marketing/coupons/${encodeURIComponent(code)}/redeem`, {}),
}
