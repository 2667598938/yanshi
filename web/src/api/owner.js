// Owner credentials stay in this page's memory; never use learner auth/refresh.
export async function ownerRequest(path, { token = '', body, signal } = {}) {
  const response = await fetch('/api/v1/owner/auth' + path, {
    method: body === undefined ? 'GET' : 'POST', credentials: 'same-origin', cache: 'no-store', signal,
    headers: { ...(body === undefined ? {} : { 'Content-Type': 'application/json' }), ...(token ? { Authorization: 'Bearer ' + token } : {}) },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  })
  const result = await response.json().catch(() => null)
  if (!response.ok || result?.code !== 0) {
    const error = new Error(result?.message || 'Owner 服务连接失败，请重试')
    error.status = response.status
    throw error
  }
  return result.data
}
