import { http } from '../../platform/http/client'

export const adminApi = {
  resourceQueue: (status = 'pending', after_id = 0) =>
    http.get('/admin/resources', { query: { status, after_id } }),
  reviewResource: (id, body) => http.post(`/admin/resources/${id}/review`, body),
  config: () => http.get('/admin/config'),
  diagnostics: () => http.get('/admin/diagnostics'),
  batchInvites: (body) => http.post('/admin/invites/batch', body),
  emailJobs: (status = 'all') => http.get('/admin/email-jobs', { query: { status } }),
  retryEmail: (id) => http.post(`/admin/email-jobs/${id}/retry`, {}),
  overview: () => http.get('/admin/overview'),
  members: () => http.get('/admin/members'),
  createMember: (body) => http.post('/admin/members', body),
  vipReceipt: (id, idempotencyKey) =>
    http.get(`/admin/members/${id}/vip-receipt`, { idempotencyKey }),
  updateMember: (id, body, idempotencyKey, expectedVipExpiry) =>
    http.put(`/admin/members/${id}`, body, { idempotencyKey, expectedVipExpiry }),
  recoveryLogin: (body) => http.post('/owner/recovery-session', body, { auth: false }),
  recoveryLogout: (recoveryToken) =>
    http.del('/owner/recovery-session', { auth: false, recoveryToken }),
  recoveryEligibility: (uid, recoveryToken) =>
    http.get('/owner/recovery-requests/eligibility/' + uid, { auth: false, recoveryToken }),
  recoveryCreate: (body, recoveryToken) =>
    http.post('/owner/recovery-requests', body, { auth: false, recoveryToken }),
  recoveryLatest: (uid, recoveryToken) =>
    http.get('/owner/recovery-requests/latest/' + uid, { auth: false, recoveryToken }),
  recoveryStatus: (id, recoveryToken) =>
    http.get('/owner/recovery-requests/' + id, { auth: false, recoveryToken }),
  recoveryRevoke: (id, recoveryToken) =>
    http.post('/owner/recovery-requests/' + id + '/revoke', {}, { auth: false, recoveryToken }),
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
