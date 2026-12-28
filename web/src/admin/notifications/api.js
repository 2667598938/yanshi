import { http } from '../../platform/http/client'

export const adminNoticeApi = {
  list: () => http.get('/admin/notices'),
  create: (body) => http.post('/admin/notices', body),
  patch: (id, body) => http.patch(`/admin/notices/${id}`, body),
  publish: (id) => http.post(`/admin/notices/${id}/publish`, {}),
  revoke: (id) => http.post(`/admin/notices/${id}/revoke`, {}),
  stats: (id) => http.get(`/admin/notices/${id}/stats`),
}
