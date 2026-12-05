// Owner credentials stay in this page's memory; never use learner auth/refresh.
async function request(prefix, path, { token = '', body, signal } = {}) {
  const response = await fetch(prefix + path, {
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

export const ownerRequest = (path, options) => request('/api/v1/owner/auth', path, options)
export const ownerOperations = (path, options) => request('/api/v1/owner/operations', path, options)

export async function ownerInspirationImage(id, token, signal) {
  const response = await fetch('/api/v1/owner/operations/inspirations/' + encodeURIComponent(id) + '/image', {
    headers: { Authorization: 'Bearer ' + token }, credentials: 'same-origin', cache: 'no-store', redirect: 'error', signal,
  })
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    const error = new Error(data?.message || '投稿配图读取失败')
    error.status = response.status
    throw error
  }
  if (!response.headers.get('content-type')?.startsWith('image/jpeg')) throw new Error('投稿配图格式无效')
  const blob = await response.blob()
  if (blob.size > 10 * 1024 * 1024) throw new Error('投稿配图超过读取限制')
  return blob
}
