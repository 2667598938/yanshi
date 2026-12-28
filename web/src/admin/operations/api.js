import { http } from '../../platform/http/client'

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

export const adminAppearanceApi = {
  list: () => http.get('/admin/appearance'),
  preview: (config) => http.post('/admin/appearance/preview', { config }),
  create: (body) => http.post('/admin/appearance', body),
  patch: (id, body) => http.patch(`/admin/appearance/${id}`, body),
  publish: (id) => http.post(`/admin/appearance/${id}/publish`, {}),
  rollback: (id) => http.post(`/admin/appearance/${id}/rollback`, {}),
}
