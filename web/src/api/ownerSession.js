// Separate, optional boundary client. No auth store, token persistence, refresh cookie or legacy fallback.
export function ownerSessionClient(credential, send = fetch) {
  if (!/^ow1_[A-Za-z0-9_-]{43}$/.test(credential)) throw new Error('需要独立后台会话')
  async function request(method, path) {
    const response = await send('/api/v1/owner/' + path, {
      method,
      credentials: 'omit',
      mode: 'same-origin',
      redirect: 'error',
      cache: 'no-store',
      headers: { Authorization: 'Bearer ' + credential },
    })
    if (!response.ok)
      throw Object.assign(new Error('后台会话无效或未授权'), { status: response.status })
    return (await response.json()).data
  }
  return {
    read: () => request('GET', 'session'),
    countOwn: () => request('GET', 'sessions/count'),
    logout: () => request('DELETE', 'session'),
  }
}
