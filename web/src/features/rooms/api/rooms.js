import { http } from '../../../platform/http/client'

export const roomApi = {
  get: (id) => http.get(id ? `/rooms/${id}` : '/room'),
  heartbeat: (body, id) => http.post(id ? `/rooms/${id}/heartbeat` : '/room/heartbeat', body),
  ranking: (range, id) =>
    http.get(id ? `/rooms/${id}/ranking` : '/room/ranking', { query: { range } }),
  postMessage: (content, id) =>
    http.post(id ? `/rooms/${id}/messages` : '/room/messages', { content }),
  deleteMessage: (messageId, id) =>
    http.del(id ? `/rooms/${id}/messages/${messageId}` : `/room/messages/${messageId}`),
  putGoal: (body, id) => http.put(id ? `/rooms/${id}/goal` : '/room/goal', body),
  transfer: (id, recipient_id) => http.post(`/rooms/${id}/transfers`, { recipient_id }),
  decideTransfer: (id, request, decision) =>
    http.post(`/rooms/${id}/transfers/${request.id}/${decision}`, { revision: request.revision }),
  list: () => http.get('/rooms'),
  create: (body) => http.post('/rooms', body),
  join: (id, code = '', acceptSharing = false) =>
    http.post(`/rooms/${id}/join`, { code, accept_sharing: acceptSharing }),
  joinByCode: (code, acceptSharing = false) =>
    http.post('/rooms/join-by-code', { code, accept_sharing: acceptSharing }),
  sharing: (id) => http.get(`/rooms/${id}/sharing`),
  sharingMistakes: (id, after) => http.get(`/rooms/${id}/sharing/mistakes`, { query: { after } }),
  saveSharing: (id, body) => http.put(`/rooms/${id}/sharing`, body),
  confirmSharing: (id) => http.post(`/rooms/${id}/sharing/confirm`, { accept_sharing: true }),
  preview: (id) => http.get(`/rooms/${id}/preview`),
  sfuToken: (id) => http.get(`/rooms/${id}/sfu-token`),
  apply: (id, message = '', acceptSharing = false) =>
    http.post(`/rooms/${id}/apply`, { message, accept_sharing: acceptSharing }),
  applies: (id, status = 'pending') => http.get(`/rooms/${id}/applies`, { query: { status } }),
  reviewApply: (id, applyId, approve) =>
    http.post(`/rooms/${id}/applies/${applyId}/review`, { approve }),
  leave: (id) => http.post(`/rooms/${id}/leave`, {}),
  update: (id, body) => http.patch(`/rooms/${id}`, body),
  newCode: (id) => http.post(`/rooms/${id}/code`, {}),
  kick: (id, uid) => http.del(`/rooms/${id}/members/${uid}`),
  dissolve: (id) => http.del(`/rooms/${id}`),
}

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
