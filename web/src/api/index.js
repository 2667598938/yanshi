// 后端接口集中封装（统一前缀 /api/v1）。所有方法返回 data 部分。
import { http, streamPost, fetchBlob } from './http'

// 多标签页共享 refresh Cookie，按顺序轮换，避免同时续期互相作废。
function sessionCookieRequest(request) {
  const locks = globalThis.navigator?.locks
  return locks?.request ? locks.request('yanshi:auth-cookie', request) : request()
}

// ------------------------------------------------------------ 公共
export const publicApi = {
  config: () => http.get('/config/public', { auth: false }),
  legal: () => http.get('/legal', { auth: false }),
  announcements: () => http.get('/announcements', { auth: false }),
  appearance: () => http.get('/site/appearance', { auth: false }),
}

// ------------------------------------------------------------ 认证 / 账号
export const authApi = {
  bindPhoneCode: (phone) => http.post('/users/me/phone/send-code', { phone }),
  bindPhone: (phone, code) => http.put('/users/me/phone', { phone, code }),
  sendCode: (email, scene = 'register') =>
    http.post('/auth/email-code', { email, scene }, { auth: false }),
  emailLogin: (body) =>
    sessionCookieRequest(() => http.post('/auth/email-login', body, { auth: false })),
  oauthAuthorize: (provider, accepted = false) =>
    http.get(`/auth/oauth/${provider}/authorize`, {
      auth: false,
      query: { accepted_terms: accepted },
    }),
  oauthExchange: (ticket, password) =>
    sessionCookieRequest(() =>
      http.post(
        '/auth/oauth/exchange',
        password ? { ticket, password, confirm_link: true } : { ticket },
        { auth: false },
      ),
    ),
  phoneSendCode: (phone) => http.post('/auth/phone/send-code', { phone }, { auth: false }),
  phoneVerify: (phone, code, accepted = false) =>
    sessionCookieRequest(() =>
      http.post(
        '/auth/phone/verify-code',
        { phone, code, accepted_terms: accepted },
        { auth: false },
      ),
    ),
  register: (body) =>
    sessionCookieRequest(() => http.post('/auth/register', body, { auth: false })),
  login: (email, password, remember = true) =>
    sessionCookieRequest(() =>
      http.post('/auth/login', { email, password, remember }, { auth: false }),
    ),
  refresh: () => sessionCookieRequest(() => http.post('/auth/refresh', {}, { auth: false })),
  logout: (isCurrent = () => true) =>
    sessionCookieRequest(() => (isCurrent() ? http.post('/auth/logout', {}) : false)),
  resetPassword: (body) => http.post('/auth/reset-password', body, { auth: false }),
  me: () => http.get('/auth/me'),
  updateMe: (body) => http.put('/users/me', body),
  changePassword: (old_password, new_password) =>
    http.put('/users/me/password', { old_password, new_password }),
}

// ------------------------------------------------------------ 数据同步
export const syncApi = {
  records: (query) => http.get('/sync/records', { query }),
  commands: (operationId, changes) => http.post('/sync/commands', { operationId, changes }),
}

// ------------------------------------------------------------ 自习室
// A timeout bounds each fetch attempt. A lost write response still needs a fresh read.
const roomRequestOptions = { timeoutMs: 15000 }
export const roomApi = {
  get: (id) => http.get(id ? `/rooms/${id}` : '/room', roomRequestOptions),
  heartbeat: (body, id) => http.post(id ? `/rooms/${id}/heartbeat` : '/room/heartbeat', body),
  ranking: (range, id) =>
    http.get(id ? `/rooms/${id}/ranking` : '/room/ranking', { query: { range } }),
  postMessage: (content, id) =>
    http.post(id ? `/rooms/${id}/messages` : '/room/messages', { content }),
  deleteMessage: (messageId, id) =>
    http.del(id ? `/rooms/${id}/messages/${messageId}` : `/room/messages/${messageId}`),
  putGoal: (body, id) => http.put(id ? `/rooms/${id}/goal` : '/room/goal', body),
  list: () => http.get('/rooms'),
  create: (body) => http.post('/rooms', body),
  join: (id, code = '', acceptSharing = false) =>
    http.post(`/rooms/${id}/join`, { code, accept_sharing: acceptSharing }),
  joinByCode: (code, acceptSharing = false) =>
    http.post('/rooms/join-by-code', { code, accept_sharing: acceptSharing }),
  updateSharing: (id, data) => http.put(`/rooms/${id}/sharing`, data, roomRequestOptions),
  confirmSharing: (id) => http.post(`/rooms/${id}/sharing/confirm`, { accept_sharing: true }),
  preview: (id) => http.get(`/rooms/${id}/preview`, roomRequestOptions),
  sfuToken: (id) => http.get(`/rooms/${id}/sfu-token`),
  apply: (id, message = '', acceptSharing = false) =>
    http.post(`/rooms/${id}/apply`, { message, accept_sharing: acceptSharing }),
  applies: (id, status = 'pending') => http.get(`/rooms/${id}/applies`, { query: { status } }),
  reviewApply: (id, applyId, approve) =>
    http.post(`/rooms/${id}/applies/${applyId}/review`, { approve }),
  leave: (id) => http.post(`/rooms/${id}/leave`, {}),
  update: (id, body) => http.patch(`/rooms/${id}`, body),
  newCode: (id) => http.post(`/rooms/${id}/code`, {}),
  offerTransfer: (id, recipient, revision) =>
    http.post(
      `/rooms/${id}/transfer`,
      { to_account: recipient, expected_revision: revision },
      roomRequestOptions,
    ),
  decideTransfer: (id, action, revision) =>
    http.post(
      `/room-transfers/${id}/${action}`,
      { expected_revision: revision },
      roomRequestOptions,
    ),
  kick: (id, uid) => http.del(`/rooms/${id}/members/${uid}`),
  dissolve: (id) => http.del(`/rooms/${id}`),
}

import { cacheImage } from '../db/imageCache'
import { localAccountScope } from '../db'

// ------------------------------------------------------------ 附件 / 图片
export const attachmentApi = {
  viewUrl: (key) => `/api/v1/attachments/view?key=${encodeURIComponent(key)}`,
  uploadAvatar: (file) => {
    const fd = new FormData()
    fd.append('file', file)
    const scope = localAccountScope()
    return http.post('/attachments/avatar', fd).then(async (result) => {
      await cacheImage(result.key, file, scope)
      return result
    })
  },
  uploadImage: (file, biz, mistakeSlot) => {
    const fd = new FormData()
    fd.append('file', file)
    if (biz === 'mistake' && mistakeSlot) fd.append('mistake_slot', mistakeSlot)
    const scope = localAccountScope()
    return http.post('/attachments/image', fd, { query: { biz } }).then(async (result) => {
      await cacheImage(result.key, file, scope)
      return result
    })
  },
  remove: (key) => http.del('/attachments', { query: { key } }),
  storage: () => http.get('/attachments/storage', { query: { include_candidates: true } }),
  reclaim: (keys) => http.post('/attachments/reclaim-selected', keys),
}

// ------------------------------------------------------------ 院校
export const groupApi = {
  members: (roomId) => http.get('/group/members', { query: roomId ? { room_id: roomId } : {} }),
  changes: (id, since, roomId) =>
    http.get(`/group/members/${id}/learning/changes`, {
      query: { since, ...(roomId ? { room_id: roomId } : {}) },
    }),
  learning: (id, after = '', roomId) =>
    http.get(`/group/members/${id}/learning`, {
      query: { after, ...(roomId ? { room_id: roomId } : {}) },
    }),
  presence: (body) => http.post('/group/presence', body),
}
export const timeNodeApi = { list: () => http.get('/time-nodes') }
export const schoolApi = {
  create: (body) => http.post('/schools', body),
  update: (key, body) => http.put(`/schools/${key}`, body),
  appendAlbum: (key, albumKeys) => http.post(`/schools/${key}/album`, { album_keys: albumKeys }),
  remove: (key) => http.del(`/schools/${key}`),
  list: () => http.get('/schools'),
  get: (key) => http.get(`/schools/${key}`),
  adminCreate: (body) => http.post('/admin/schools', body),
  adminUpdate: (key, body) => http.put(`/admin/schools/${key}`, body),
}

// ------------------------------------------------------------ AI
export const aiApi = {
  importTasks: (id, selected, edits) =>
    http.post(`/ai/messages/${id}/import-tasks`, {
      confirmed: true,
      ...(selected ? { selected } : {}),
      ...(edits ? { edits } : {}),
    }),
  undoTasks: (id) => http.post(`/ai/messages/${id}/undo-tasks`, { confirmed: true }),
  usage: () => http.get('/ai/usage'),
  preferences: (body) => http.put('/ai/preferences', body),
  enabled: () => http.get('/ai/enabled'),
  scenes: () => http.get('/ai/scenes'),
  chat: (body) => http.post('/ai/chat', body),
  extractMistake: (imageKey) => http.post('/ai/mistake-extract', { image_key: imageKey }),
  chatStream: (body, onEvent, opts) => streamPost('/ai/chat/stream', body, onEvent, opts),
  key: () => http.get('/ai/key'),
  saveKey: (body) => http.put('/ai/key', body),
  deleteKey: () => http.del('/ai/key'),
  models: (body) => http.post('/ai/models', body),
  conversations: () => http.get('/ai/conversations'),
  createConversation: (body) => http.post('/ai/conversations', body),
  branchConversation: (id, body) => http.post(`/ai/conversations/${id}/branches`, body),
  conversation: (id) => http.get(`/ai/conversations/${id}`),
  renameConversation: (id, title) => http.put(`/ai/conversations/${id}`, { title }),
  deleteConversation: (id) => http.del(`/ai/conversations/${id}`),
}

// ------------------------------------------------------------ 运营 / 会员
export const vipApi = {
  status: () => http.get('/vip/status'),
  plans: () => http.get('/vip/plans'),
  redeem: (code) => http.post('/vip/redeem', { code }),
}

export const operationApi = {
  contacts: (placement = 'me') => http.get('/operation/contacts', { query: { placement } }),
}

// 渠道请求在服务端有 10 秒超时。客户端超时后由订单页核对原单。
const checkoutOptions = { timeoutMs: 15000 }
export const commerceApi = {
  products: (personal = false) =>
    personal
      ? http.get('/commerce/my-products', checkoutOptions)
      : http.get('/commerce/products', { auth: false, ...checkoutOptions }),
  quote: (sku, couponCode = '') =>
    http.post('/commerce/quotes', { sku, coupon_code: couponCode }, checkoutOptions),
  createManualOrder: (sku, idempotencyKey, note = '', couponCode = '', confirmation) =>
    http.post(
      '/commerce/manual-orders',
      {
        sku,
        idempotency_key: idempotencyKey,
        note,
        coupon_code: couponCode,
        ...(confirmation && { confirmation }),
      },
      checkoutOptions,
    ),
  manualOrders: () => http.get('/commerce/manual-orders'),
  manualOrder: (orderNo) => http.get(`/commerce/manual-orders/${orderNo}`),
  markManualContacted: (orderNo) => http.post(`/commerce/manual-orders/${orderNo}/contacted`, {}),
  submitManualProof: (orderNo, proofKeys, note = '') =>
    http.post(`/commerce/manual-orders/${orderNo}/proof`, { proof_keys: proofKeys, note }),
  cancelManualOrder: (orderNo) => http.post(`/commerce/manual-orders/${orderNo}/cancel`, {}),
  createOrder: (sku, idempotencyKey, couponCode = '', confirmation) =>
    http.post(
      '/commerce/orders',
      {
        sku,
        idempotency_key: idempotencyKey,
        coupon_code: couponCode,
        ...(confirmation && { confirmation }),
      },
      checkoutOptions,
    ),
  cancelOrder: (orderNo) => http.post(`/commerce/orders/${orderNo}/cancel`, {}),
  orders: () => http.get('/commerce/orders'),
  order: (orderNo) => http.get(`/commerce/orders/${encodeURIComponent(orderNo)}`, checkoutOptions),
  pay: (orderNo, provider = 'sandbox') =>
    http.post(`/commerce/orders/${encodeURIComponent(orderNo)}/pay`, { provider }, checkoutOptions),
  syncPayment: (orderNo) =>
    http.post(`/commerce/orders/${encodeURIComponent(orderNo)}/sync-payment`, {}, checkoutOptions),
  sandboxPay: (orderNo) => http.post(`/commerce/orders/${orderNo}/sandbox-pay`, {}),
  refundPreview: (orderNo) =>
    http.get('/commerce/orders/' + encodeURIComponent(orderNo) + '/refund-preview'),
  refund: (orderNo, reason, amountCents = null, units = null) =>
    http.post('/commerce/refunds', {
      order_no: orderNo,
      reason,
      amount_cents: amountCents,
      benefit_units: units,
    }),
}

export const marketingApi = {
  campaigns: (placement = 'activity', campaignId) =>
    http.get('/marketing/campaigns', {
      query: { placement, ...(campaignId ? { campaign_id: campaignId } : {}) },
    }),
  claim: (campaignId, idempotencyKey, expectedVersion) =>
    http.post(`/marketing/campaigns/${campaignId}/claim`, {
      idempotency_key: idempotencyKey,
      expected_version: expectedVersion,
    }),
  event: (campaignId, kind, eventKey = '') =>
    http.post(`/marketing/campaigns/${campaignId}/event`, { kind, event_key: eventKey }),
  claims: () => http.get('/marketing/claims'),
  coupons: () => http.get('/marketing/coupons'),
  redeem: (code) => http.post(`/marketing/coupons/${encodeURIComponent(code)}/redeem`, {}),
}

export const helpApi = {
  categories: () => http.get('/help/categories'),
  articles: (params = {}) => http.get('/help/articles', { query: params }),
  article: (slug) => http.get(`/help/articles/${slug}`),
  feedback: (slug, body) => http.post(`/help/articles/${slug}/feedback`, body),
}

export const adminHelpApi = {
  summary: () => http.get('/admin/help/summary'),
  feedback: (params = {}) => http.get('/admin/help/feedback', { query: params }),
  handleFeedback: (id, body) => http.patch(`/admin/help/feedback/${id}`, body),
  bulkFeedback: (body) => http.post('/admin/help/feedback/bulk', body),
  feedbackHistory: (id) => http.get(`/admin/help/feedback/${id}/history`),
  exportFeedback: (params = {}) =>
    http.get('/admin/help/feedback/export', { query: params, raw: true }),
  categories: () => http.get('/admin/help/categories'),
  createCategory: (body) => http.post('/admin/help/categories', body),
  patchCategory: (id, body) => http.patch(`/admin/help/categories/${id}`, body),
  articles: () => http.get('/admin/help/articles'),
  article: (id) => http.get(`/admin/help/articles/${id}`),
  createArticle: (body) => http.post('/admin/help/articles', body),
  patchArticle: (id, body) => http.patch(`/admin/help/articles/${id}`, body),
  publish: (id) => http.post(`/admin/help/articles/${id}/publish`, {}),
  unpublish: (id) => http.post(`/admin/help/articles/${id}/unpublish`, {}),
  revisions: (id) => http.get(`/admin/help/articles/${id}/revisions`),
  restoreRevision: (id, revisionId) =>
    http.post(`/admin/help/articles/${id}/revisions/${revisionId}/restore`, {}),
}

export const supportApi = {
  list: () => http.get('/support/tickets'),
  create: (body) => http.post('/support/tickets', body),
  get: (ticketNo) => http.get(`/support/tickets/${ticketNo}`),
  reply: (ticketNo, body, attachmentKeys = []) =>
    http.post(`/support/tickets/${ticketNo}/messages`, {
      body,
      attachment_keys: attachmentKeys,
    }),
  rate: (ticketNo, rating, comment = '') =>
    http.post(`/support/tickets/${ticketNo}/rating`, { rating, comment }),
}

export const adminSupportApi = {
  schedules: (start) => http.get('/admin/support/schedules', { query: { start } }),
  schedule: (body) => http.post('/admin/support/schedules', body),
  cancelSchedule: (id) => http.del('/admin/support/schedules/' + id),
  list: (status = '', assignee = '') =>
    http.get('/admin/support/tickets', { query: { status, assignee } }),
  agents: () => http.get('/admin/support/agents'),
  get: (ticketNo) => http.get(`/admin/support/tickets/${ticketNo}`),
  reply: (ticketNo, body, internal = false, attachmentKeys = []) =>
    http.post(`/admin/support/tickets/${ticketNo}/messages`, {
      body,
      internal,
      attachment_keys: attachmentKeys,
    }),
  update: (ticketNo, body) => http.patch(`/admin/support/tickets/${ticketNo}`, body),
  report: (days = 30) => http.get('/admin/support/report', { query: { days } }),
  shiftCurrent: () => http.get('/admin/support/shifts/current'),
  clockIn: (note = '') => http.post('/admin/support/shifts/clock-in', { note }),
  clockOut: () => http.post('/admin/support/shifts/clock-out', {}),
  followUp: (ticketNo, status, note = '') =>
    http.post(`/admin/support/tickets/${ticketNo}/follow-up`, { status, note }),
}

export const adminSegmentApi = {
  list: (includeDisabled = false) =>
    http.get('/admin/segments', { query: { include_disabled: includeDisabled } }),
  preview: (rules) => http.post('/admin/segments/preview', { rules }),
  create: (body) => http.post('/admin/segments', body),
  patch: (id, body) => http.patch(`/admin/segments/${id}`, body),
  disable: (id) => http.delete(`/admin/segments/${id}`),
  members: (id, offset = 0, limit = 50) =>
    http.get(`/admin/segments/${id}/members`, { query: { offset, limit } }),
}

export const adminCockpitApi = {
  get: () => http.get('/admin/cockpit'),
}

export const adminNoticeApi = {
  list: () => http.get('/admin/notices'),
  create: (body) => http.post('/admin/notices', body),
  patch: (id, body) => http.patch(`/admin/notices/${id}`, body),
  publish: (id, expected_version) =>
    http.post(`/admin/notices/${id}/publish`, {}, { query: { expected_version } }),
  revoke: (id, expected_version) =>
    http.post(`/admin/notices/${id}/revoke`, {}, { query: { expected_version } }),
  stats: (id) => http.get(`/admin/notices/${id}/stats`),
}

export const adminMarketingApi = {
  campaigns: () => http.get('/admin/marketing/campaigns'),
  createCampaign: (body) => http.post('/admin/marketing/campaigns', body),
  patchCampaign: (id, body) => http.patch(`/admin/marketing/campaigns/${id}`, body),
  setStatus: (id, status, expected_version) =>
    http.post(`/admin/marketing/campaigns/${id}/status`, { status, expected_version }),
  claims: (status = '', page = {}) =>
    http.get('/admin/marketing/claims', { query: status ? { ...page, status } : page }),
  reviewClaim: (claimNo, decision, note = '') =>
    http.post(`/admin/marketing/claims/${claimNo}/review`, { decision, note }),
  stats: (id) => http.get(`/admin/marketing/campaigns/${id}/stats`),
  coupons: () => http.get('/admin/marketing/coupons'),
  revokeCoupon: (id) => http.post(`/admin/marketing/coupons/${id}/revoke`, {}),
}

export const adminCommerceApi = {
  bills: (day) => http.get('/admin/commerce/bills', { query: { day } }),
  importBill: (provider, day, file) =>
    http.post(
      '/admin/commerce/bills/' + encodeURIComponent(provider) + '/' + encodeURIComponent(day),
      file,
    ),
  bill: (id, offset) => http.get('/admin/commerce/bills/' + id, { query: { offset } }),
  exportBill: (id) => fetchBlob('/api/v1/admin/commerce/bills/' + id + '/export'),
  checks: (day, offset) => http.get('/admin/commerce/checks', { query: { day, offset } }),
  pendingReceipts: (offset) => http.get('/admin/commerce/checks/exceptions', { query: { offset } }),
  runChecks: (day) => http.post('/admin/commerce/checks/run/' + encodeURIComponent(day), {}),
  reviewCheck: (subject, note) =>
    http.post('/admin/commerce/checks/' + encodeURIComponent(subject) + '/review', { note }),
  exportChecks: (day) =>
    fetchBlob('/api/v1/admin/commerce/checks/export?day=' + encodeURIComponent(day)),
  contacts: () => http.get('/admin/operation/contacts'),
  createContact: (body) => http.post('/admin/operation/contacts', body),
  updateContact: (id, body) => http.patch(`/admin/operation/contacts/${id}`, body),
  disableContact: (id) => http.del(`/admin/operation/contacts/${id}`),
  manualOrders: (status = '') =>
    http.get('/admin/commerce/manual-orders', { query: status ? { status } : {} }),
  manualOrder: (orderNo) =>
    http.get(`/admin/commerce/manual-orders/${encodeURIComponent(orderNo)}`),
  cashReceipt: (orderNo) =>
    http.get(`/admin/commerce/manual-orders/${encodeURIComponent(orderNo)}/cash-receipt`),
  reconcileReceipt: (orderNo, body) =>
    http.post(
      `/admin/commerce/manual-orders/${encodeURIComponent(orderNo)}/reconcile-receipt`,
      body,
    ),
  recordRefund: (orderNo, body) =>
    http.post(
      `/admin/commerce/manual-orders/${encodeURIComponent(orderNo)}/record-unfulfilled-refund`,
      body,
    ),
  transitionManual: (orderNo, action, note = '', evidence) =>
    http.post(`/admin/commerce/manual-orders/${encodeURIComponent(orderNo)}/transition`, {
      action,
      note,
      ...(evidence ? { evidence } : {}),
    }),
  giftManual: (body) => http.post('/admin/commerce/manual-orders/gift', body),
  config: () => http.get('/admin/commerce/config'),
  setConfig: (paymentMode) => http.put('/admin/commerce/config', { payment_mode: paymentMode }),
  products: () => http.get('/admin/commerce/products'),
  createProduct: (body) => http.post('/admin/commerce/products', body),
  patchProduct: (sku, body) =>
    http.patch(`/admin/commerce/products/${encodeURIComponent(sku)}`, body),
  orders: () => http.get('/admin/commerce/orders'),
  refunds: (query = {}) => http.get('/admin/commerce/refunds', { query }),
  reviewRefund: (refundNo, decision, note = '', units = null) =>
    http.post(`/admin/commerce/refunds/${refundNo}/review`, {
      decision,
      note,
      benefit_units: units,
    }),
  syncRefund: (refundNo) => http.post(`/admin/commerce/refunds/${refundNo}/sync`, {}),
  finance: () => http.get('/admin/commerce/finance'),
}

export const requestApi = {
  mine: () => http.get('/requests/mine'),
  create: (body) => http.post('/requests', body),
  withdraw: (id) => http.post(`/requests/${id}/withdraw`, {}),
}

export const errorTypeApi = {
  list: () => http.get('/mistake/error-types'),
  create: (name) => http.post('/mistake/error-types', { name }),
  rename: (id, name, version) =>
    http.put(`/mistake/error-types/${id}`, { name }, { query: { expected_version: version } }),
  remove: (id, version) =>
    http.del(`/mistake/error-types/${id}`, { query: { expected_version: version } }),
}

export const noticeApi = {
  active: (placement = 'message') => http.get('/notices/active', { query: { placement } }),
}

export const eventApi = {
  ticket: () => http.post('/events/ticket', {}),
}

export const messageApi = {
  list: (limit = 50, beforeId = null) =>
    http.get('/messages', { query: { limit, ...(beforeId ? { before_id: beforeId } : {}) } }),
  unread: () => http.get('/messages/unread-count'),
  read: (id) => http.post(`/messages/${id}/read`, {}),
  readAll: () => http.post('/messages/read-all', {}),
}

export const resourceApi = {
  list: (params = {}) => http.get('/resources', { query: params }),
  favorites: () => http.get('/resources/favorites'),
  mine: () => http.get('/resources/mine'),
  get: (id) => http.get(`/resources/${id}`),
  create: (body) => http.post('/resources', body),
  update: (id, body) => http.put(`/resources/${id}`, body),
  remove: (id, reason = '') => http.del('/resources/' + id, { query: { reason } }),
  like: (id) => http.post(`/resources/${id}/like`, {}),
  favorite: (id) => http.post(`/resources/${id}/favorite`, {}),
  favoriteMirror: (afterId = 0) =>
    http.get('/resources/favorite-mirror', { query: { after_id: afterId } }),
  setFavorite: (id, favorited, revision) =>
    http.put(`/resources/${id}/favorite`, { favorited, expected_revision: revision }),
}

export const postApi = {
  mirror: (afterId = 0) => http.get('/posts/mirror', { query: { after_id: afterId } }),
  update: (id, content, revision) =>
    http.put(`/posts/${id}`, { content, expected_revision: revision }),
  list: () => http.get('/posts'),
  mine: () => http.get('/posts/mine'),
  get: (id) => http.get(`/posts/${id}`),
  create: (content, clientId = '') =>
    http.post('/posts', clientId ? { content, client_id: clientId } : { content }),
  remove: (id, reason = '', revision) =>
    http.del('/posts/' + id, { query: { reason, expected_revision: revision } }),
  comments: (id) => http.get(`/posts/${id}/comments`),
  comment: (id, body) => http.post(`/posts/${id}/comments`, body),
  deleteComment: (id, reason = '') => http.del('/comments/' + id, { query: { reason } }),
}

export const inspirationApi = {
  bullets: () => http.get('/inspirations/bullets', { auth: false }),
  list: () => http.get('/inspirations', { auth: false }),
  mine: () => http.get('/inspirations/mine'),
  submit: (body) => http.post('/inspirations', body),
  adminList: (status = 'pending') => http.get('/admin/inspirations', { query: { status } }),
  adminReview: (id, body) => http.post(`/admin/inspirations/${id}/review`, body),
  withdraw: (id, note = '') => http.post(`/inspirations/${id}/withdraw`, { note }),
  takedown: (id, note) => http.post(`/admin/inspirations/${id}/takedown`, { note }),
}

// ------------------------------------------------------------ 后台
export const adminAppearanceApi = {
  list: () => http.get('/admin/appearance'),
  preview: (config) => http.post('/admin/appearance/preview', { config }),
  create: (body) => http.post('/admin/appearance', body),
  patch: (id, body) => http.patch(`/admin/appearance/${id}`, body),
  publish: (id) => http.post(`/admin/appearance/${id}/publish`, {}),
  rollback: (id) => http.post(`/admin/appearance/${id}/rollback`, {}),
}

export const adminApi = {
  resourceQueue: (status = 'pending', after_id = 0) =>
    http.get('/admin/resources', { query: { status, after_id } }),
  reviewResource: (id, body) => http.post(`/admin/resources/${id}/review`, body),
  config: () => http.get('/admin/config'),
  operationPolicy: () => http.get('/admin/operation-policy'),
  saveOperationPolicy: (body) => http.put('/admin/operation-policy', body),
  cancelEmail: (id) => http.post('/admin/email-jobs/' + id + '/cancel', {}),
  diagnostics: () => http.get('/admin/diagnostics'),
  batchInvites: (body) => http.post('/admin/invites/batch', body),
  emailJobs: (status = 'all') => http.get('/admin/email-jobs', { query: { status } }),
  retryEmail: (id) => http.post(`/admin/email-jobs/${id}/retry`, {}),
  overview: () => http.get('/admin/overview'),
  members: () => http.get('/admin/members'),
  createMember: (body) => http.post('/admin/members', body),
  updateMember: (id, body) => http.put(`/admin/members/${id}`, body),
  resetMemberPassword: (id, new_password) =>
    http.post(`/admin/members/${id}/reset-password`, { new_password }),
  deleteMember: (id) => http.del(`/admin/members/${id}`),
  requests: (status = 'pending') => http.get('/admin/requests', { query: { status } }),
  reviewRequest: (id, body) => http.post(`/admin/requests/${id}/review`, body),
  revokeRequest: (id) => http.post(`/admin/requests/${id}/revoke`, {}),
  invites: () => http.get('/admin/invites'),
  createInvite: (body) => http.post('/admin/invites', body),
  deleteInvite: (id) => http.del(`/admin/invites/${id}`),
  announcements: () => http.get('/admin/announcements'),
  createAnnouncement: (content) => http.post('/admin/announcements', { content }),
  updateAnnouncement: (id, body) => http.put(`/admin/announcements/${id}`, body),
  deleteAnnouncement: (id) => http.del(`/admin/announcements/${id}`),
  auditLogs: (limit = 100, filters = {}) =>
    http.get('/admin/audit-logs', { query: { limit, ...filters } }),
  updateConfig: (body) => http.put('/admin/config', body),
  exportData: () => http.get('/admin/export'),
}

export const timerApi = {
  current: () => http.get('/timer/current'),
  start: (body) => http.post('/timer/start', body),
  heartbeat: (body) => http.put('/timer/heartbeat', body),
  release: (body) => http.post('/timer/release', body),
  conflicts: () => http.get('/timer/conflicts'),
  resolve: (body) => http.post('/timer/resolve', body),
}
