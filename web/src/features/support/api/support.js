import { http } from '../../../platform/http/client'

export const helpApi = {
  categories: () => http.get('/help/categories'),
  articles: (params = {}) => http.get('/help/articles', { query: params }),
  article: (slug) => http.get(`/help/articles/${slug}`),
  feedback: (slug, body) => http.post(`/help/articles/${slug}/feedback`, body),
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
