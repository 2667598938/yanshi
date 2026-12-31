import { http } from './http'

const base = '/admin/ai'
const connection = (id) => `${base}/connections/${encodeURIComponent(id)}`
const model = (id) => `${base}/models/${encodeURIComponent(id)}`

function safeConnection({
  id,
  name,
  protocol,
  base_url,
  enabled,
  key_configured,
  request_profile,
  traffic_policy,
  traffic,
}) {
  const profile = ['standard', 'completion_tokens', 'completion_tokens_no_thinking'].includes(
    request_profile,
  )
    ? { request_profile }
    : {}
  const limits = traffic_policy
    ? {
        requests_per_minute: traffic_policy.requests_per_minute,
        failure_threshold: traffic_policy.failure_threshold,
        cooldown_seconds: traffic_policy.cooldown_seconds,
      }
    : null
  const health = traffic
    ? {
        circuit: traffic.circuit,
        remaining_seconds: traffic.remaining_seconds,
        minute_requests: traffic.minute_requests,
        rate_limited: traffic.rate_limited,
        failures: traffic.failures,
      }
    : null
  return {
    id,
    name,
    protocol,
    base_url,
    enabled,
    key_configured,
    ...profile,
    ...(limits ? { traffic_policy: limits } : {}),
    ...(health ? { traffic: health } : {}),
  }
}

export const aiAdminApi = {
  supplierBudgetPolicy: (scope, target) =>
    http.get(base + '/supplier-budgets/policies/' + scope + '/' + encodeURIComponent(target)),
  supplierBudgetUsage: (scope, target) =>
    http.get(base + '/supplier-budgets/usage/' + scope + '/' + encodeURIComponent(target)),
  saveSupplierBudget: (scope, target, body) =>
    http.put(base + '/supplier-budgets/policies/' + scope + '/' + encodeURIComponent(target), body),
  freeAIPolicy: (scope, target) =>
    http.get(base + '/free-ai/policies/' + scope + '/' + encodeURIComponent(target)),
  freeAIUsage: (scope, target) =>
    http.get(base + '/free-ai/usage/' + scope + '/' + encodeURIComponent(target)),
  saveFreeAIPolicy: (scope, target, body) =>
    http.put(base + '/free-ai/policies/' + scope + '/' + encodeURIComponent(target), body),
  overview: () => http.get(`${base}/overview`),
  connections: () =>
    http.get(`${base}/connections`).then(({ items }) => ({ items: items.map(safeConnection) })),
  createConnection: (body) => http.post(`${base}/connections`, body).then(safeConnection),
  updateConnection: (id, body) => http.patch(connection(id), body).then(safeConnection),
  deleteConnection: (id) => http.del(connection(id)),
  rotateKey: (id, apiKey) =>
    http.post(`${connection(id)}/rotate`, { api_key: apiKey }).then(safeConnection),
  testConnection: (id) => http.post(`${connection(id)}/test`),
  discover: (id) => http.post(`${connection(id)}/discover`),
  statementEntries: (id, { limit, before_id } = {}) =>
    http.get(`${connection(id)}/statement-entries`, { query: { limit, before_id } }),
  recordStatementEntry: (id, body) => http.post(`${connection(id)}/statement-entries`, body),
  models: () => http.get(`${base}/models`),
  createModel: (body) => http.post(`${base}/models`, body),
  updateModel: (id, body) => http.patch(model(id), body),
  saveUserCreditDraft: (id, body) => http.put(`${model(id)}/user-credit-pricing/draft`, body),
  publishUserCreditPrice: (id, version) =>
    http.post(`${model(id)}/user-credit-pricing/publish`, { version }),
  grant: (id, userId, allowed) =>
    http.put(`${model(id)}/grants/${encodeURIComponent(userId)}`, { allowed }),
  probe: (id, capability, limit) =>
    http.post(model(id) + '/probe', {
      capability,
      ...(limit > 32 ? { max_output_tokens: limit } : {}),
    }),
  updateRouting: (body) => http.put(`${base}/routing`, body),
  usage: ({ model_id, limit, before_id } = {}) =>
    http.get(`${base}/usage`, { query: { model_id, limit, before_id } }),
  grantWallet: (body) => http.post(`${base}/wallet/grants`, body),
  grantReceipt: (user_id, key) =>
    http.get(`${base}/wallet/grants/${encodeURIComponent(key)}`, { query: { user_id } }),
  recentGrants: (user_id, before_id) =>
    http.get(`${base}/wallet/grants`, { query: { user_id, before_id, limit: 20 } }),
  walletBuckets: ({ user_id, after_id, limit }) =>
    http.get(`${base}/wallet/reconciliation`, {
      query: { user_id, after_id, limit, sources: true },
    }),
  walletRun: (id) => http.get(`${base}/wallet/reconciliation/runs/${encodeURIComponent(id)}`),
  audit: ({ limit, before_id } = {}) => http.get(`${base}/audit`, { query: { limit, before_id } }),
  logs: ({ model_id, limit, before_id } = {}) =>
    http.get(`${base}/logs`, { query: { model_id, limit, before_id } }),
}
