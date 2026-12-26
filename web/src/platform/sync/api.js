import { http } from '../http/client'

export const syncApi = {
  records: (query) => http.get('/sync/records', { query }),
  commands: (operationId, changes) => http.post('/sync/commands', { operationId, changes }),
}
