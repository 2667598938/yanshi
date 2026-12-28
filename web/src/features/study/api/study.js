import { http } from '../../../platform/http/client'

export const scheduleMistake = (payload) => http.post('/v3/mistakes/schedule', payload)

export const timeNodeApi = { list: () => http.get('/time-nodes') }

export const errorTypeApi = {
  list: () => http.get('/mistake/error-types'),
  create: (name) => http.post('/mistake/error-types', { name }),
  rename: (id, name) => http.put(`/mistake/error-types/${id}`, { name }),
  remove: (id) => http.del(`/mistake/error-types/${id}`),
}

export const timerApi = {
  current: () => http.get('/timer/current'),
  start: (body) => http.post('/timer/start', body),
  heartbeat: (body) => http.put('/timer/heartbeat', body),
  release: (body) => http.post('/timer/release', body),
  conflicts: () => http.get('/timer/conflicts'),
  resolve: (body) => http.post('/timer/resolve', body),
}
