import { http } from '../../../platform/http/client'

export const publicApi = {
  config: () => http.get('/config/public', { auth: false }),
  legal: () => http.get('/legal', { auth: false }),
  announcements: () => http.get('/announcements', { auth: false }),
  appearance: () => http.get('/site/appearance', { auth: false }),
}

export const operationApi = {
  contacts: (placement = 'me') => http.get('/operation/contacts', { query: { placement } }),
}
