import { http } from '../../../platform/http/client'

export const requestApi = {
  mine: () => http.get('/requests/mine'),
  create: (body) => http.post('/requests', body),
  withdraw: (id) => http.post(`/requests/${id}/withdraw`, {}),
}

export const eventApi = {
  ticket: () => http.post('/events/ticket', {}),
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
