import { http } from '../../../platform/http/client'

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
