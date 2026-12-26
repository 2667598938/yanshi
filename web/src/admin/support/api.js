import { http } from '../../platform/http/client'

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

export const adminSupportApi = {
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
