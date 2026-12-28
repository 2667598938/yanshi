import { http } from '../../platform/http/client'

export const adminMarketingApi = {
  campaigns: () => http.get('/admin/marketing/campaigns'),
  createCampaign: (body) => http.post('/admin/marketing/campaigns', body),
  patchCampaign: (id, body) => http.patch(`/admin/marketing/campaigns/${id}`, body),
  setStatus: (id, status) => http.post(`/admin/marketing/campaigns/${id}/status`, { status }),
  claims: (status = '') => http.get('/admin/marketing/claims', { query: status ? { status } : {} }),
  reviewClaim: (claimNo, decision, note = '') =>
    http.post(`/admin/marketing/claims/${claimNo}/review`, { decision, note }),
  stats: (id) => http.get(`/admin/marketing/campaigns/${id}/stats`),
  coupons: () => http.get('/admin/marketing/coupons'),
  revokeCoupon: (id) => http.post(`/admin/marketing/coupons/${id}/revoke`, {}),
}

export const adminCommerceApi = {
  contacts: () => http.get('/admin/operation/contacts'),
  createContact: (body) => http.post('/admin/operation/contacts', body),
  updateContact: (id, body) => http.patch(`/admin/operation/contacts/${id}`, body),
  disableContact: (id) => http.del(`/admin/operation/contacts/${id}`),
  manualOrders: (status = '') =>
    http.get('/admin/commerce/manual-orders', { query: status ? { status } : {} }),
  manualOrder: (orderNo) =>
    http.get(`/admin/commerce/manual-orders/${encodeURIComponent(orderNo)}`),
  transitionManual: (orderNo, action, note = '') =>
    http.post(`/admin/commerce/manual-orders/${encodeURIComponent(orderNo)}/transition`, {
      action,
      note,
    }),
  giftManual: (body) => http.post('/admin/commerce/manual-orders/gift', body),
  config: () => http.get('/admin/commerce/config'),
  setConfig: (paymentMode) => http.put('/admin/commerce/config', { payment_mode: paymentMode }),
  products: () => http.get('/admin/commerce/products'),
  createProduct: (body) => http.post('/admin/commerce/products', body),
  patchProduct: (sku, body) => http.patch(`/admin/commerce/products/${sku}`, body),
  orders: () => http.get('/admin/commerce/orders'),
  refunds: (query = {}) => http.get('/admin/commerce/refunds', { query }),
  reviewRefund: (refundNo, decision, note = '') =>
    http.post(`/admin/commerce/refunds/${refundNo}/review`, { decision, note }),
  syncRefund: (refundNo) => http.post(`/admin/commerce/refunds/${refundNo}/sync`, {}),
  finance: () => http.get('/admin/commerce/finance'),
}
