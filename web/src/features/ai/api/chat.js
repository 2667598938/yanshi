import { http, streamPost } from '../../../platform/http/client'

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
  branchConversation: (id, body) => http.post(`/ai/conversations/${id}/branches`, body),
  createConversation: (body) => http.post('/ai/conversations', body),
  conversation: (id) => http.get(`/ai/conversations/${id}`),
  renameConversation: (id, title) => http.put(`/ai/conversations/${id}`, { title }),
  deleteConversation: (id) => http.del(`/ai/conversations/${id}`),
}
