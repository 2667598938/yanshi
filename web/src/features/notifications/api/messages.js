import { http } from '../../../platform/http/client'

export const noticeApi = {
  active: (placement = 'message') => http.get('/notices/active', { query: { placement } }),
}

export const messageApi = {
  list: (limit = 50, beforeId = null) =>
    http.get('/messages', { query: { limit, ...(beforeId ? { before_id: beforeId } : {}) } }),
  unread: () => http.get('/messages/unread-count'),
  read: (id) => http.post(`/messages/${id}/read`, {}),
  readAll: () => http.post('/messages/read-all', {}),
}
