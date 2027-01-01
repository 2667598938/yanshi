// 统一 HTTP 封装：Bearer 注入、access 过期自动刷新一次、统一 {code,message,data} 解包。
// 开发期经 Vite proxy 转发到 127.0.0.1:8000，生产同源，无需写绝对地址。
import { syncSession } from '../sync/session'
import { useAuthStore } from '../stores/auth'

const BASE = '/api/v1'

function accountGuard(store, owner, generation) {
  if (store.user?.id !== owner || store.sessionGeneration !== generation) {
    const error = new Error('账号已切换，旧请求已停止')
    error.code = 40990
    error.status = 409
    throw error
  }
}

async function perform(url, options, timeoutMs) {
  const controller = timeoutMs && new AbortController()
  const timer = controller && setTimeout(() => controller.abort(), timeoutMs)
  try {
    const res = await fetch(url, controller ? { ...options, signal: controller.signal } : options)
    let data = null
    try {
      data = await res.json()
    } catch {
      /* 非 JSON（如图片流）由调用方用 raw 处理 */
    }
    if (controller?.signal.aborted) throw new Error('请求超时')
    return { res, data }
  } finally {
    if (timer) clearTimeout(timer)
  }
}

function buildOptions(method, body, headers) {
  const options = { method, headers: { ...headers } }
  if (body !== undefined && body !== null) {
    if (body instanceof FormData || body instanceof Blob) {
      options.body = body
    } else {
      options.headers['Content-Type'] = 'application/json'
      options.body = JSON.stringify(body)
    }
  }
  return options
}

async function request(
  method,
  path,
  { body, query, auth = true, raw = false, timeoutMs, retryOn401 = true, expectedStatus } = {},
) {
  const sync = path.startsWith('/sync/') ? syncSession() : null
  sync?.assertCurrent()
  const authStore = useAuthStore()
  const owner = authStore.user?.id
  const generation = authStore.sessionGeneration
  // undefined / null 的 query 值直接丢掉：URLSearchParams 会把它们拼成
  // 字面量 "undefined" / "null"，后端 int|None 校验失败 → 400。
  // 曾导致管理员删他人帖子必定 400（postApi.remove 不传 revision 时）。
  // 0 / false / '' 是合法值，必须保留。
  const cleanQuery = query
    ? Object.fromEntries(Object.entries(query).filter(([, v]) => v !== undefined && v !== null))
    : null
  const url =
    BASE +
    path +
    (cleanQuery && Object.keys(cleanQuery).length
      ? '?' + new URLSearchParams(cleanQuery).toString()
      : '')
  const headers = {}
  if (auth && authStore.accessToken) {
    headers['Authorization'] = 'Bearer ' + authStore.accessToken
  }

  let options = buildOptions(method, body, headers)
  let { res, data } = await perform(url, options, timeoutMs)
  if (auth) accountGuard(authStore, owner, generation)

  // access 过期：用 refresh 换一次，重试原请求（只重试一次）
  if (
    retryOn401 &&
    res.status === 401 &&
    auth &&
    authStore.canRefresh &&
    !['/auth/refresh', '/auth/logout'].includes(path)
  ) {
    const ok = await authStore.tryRefresh({ throwOnError: true })
    if (auth) accountGuard(authStore, owner, generation)
    if (ok) {
      sync?.assertCurrent()
      headers['Authorization'] = 'Bearer ' + authStore.accessToken
      options = buildOptions(method, body, headers)
      const retried = await perform(url, options, timeoutMs)
      res = retried.res
      data = retried.data
      if (auth) accountGuard(authStore, owner, generation)
    }
  }

  if (raw) {
    if (!res.ok) {
      const err = new Error(data?.message || '请求失败')
      err.status = res.status
      err.data = data
      throw err
    }
    return { res, data }
  }

  if (
    !res.ok ||
    (expectedStatus !== undefined && res.status !== expectedStatus) ||
    !data ||
    data.code !== 0
  ) {
    const err = new Error(data?.message || `请求失败（${res.status}）`)
    err.code = data?.code
    err.status = res.status
    err.detail = data?.detail
    err.data = data?.data
    throw err
  }
  return data.data
}

// 流式 POST（SSE）：逐条解析 data: {...} 事件；401 时自动刷新一次后重试
export async function streamPost(path, body, onEvent, { signal } = {}) {
  const authStore = useAuthStore()
  const owner = authStore.user?.id
  const generation = authStore.sessionGeneration
  const url = BASE + path
  const doFetch = (token) =>
    fetch(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
        ...(token ? { Authorization: 'Bearer ' + token } : {}),
      },
      body: JSON.stringify(body),
      signal,
    })

  let res = await doFetch(authStore.accessToken)
  accountGuard(authStore, owner, generation)
  if (res.status === 401 && authStore.canRefresh) {
    const ok = await authStore.tryRefresh({ throwOnError: true })
    accountGuard(authStore, owner, generation)
    if (ok) res = await doFetch(authStore.accessToken)
    accountGuard(authStore, owner, generation)
  }
  if (!res.ok) {
    let data = null
    try {
      data = await res.json()
    } catch {
      /* 非 JSON 错误体 */
    }
    const err = new Error(data?.message || `请求失败（${res.status}）`)
    err.code = data?.code
    err.status = res.status
    throw err
  }
  if (!res.body) throw new Error('当前浏览器不支持流式响应')

  const reader = res.body.getReader()
  const decoder = new TextDecoder('utf-8', { fatal: true })
  const maxEvent = 1024 * 1024
  let buffer = ''
  let fields = []
  let eventId
  let eventSize = 0
  let terminal
  let runId
  let sequence = 0
  const seen = new Set()
  function interrupted(message) {
    return Object.assign(new Error(message), { state: 'interrupted', run_id: runId })
  }
  function dispatch() {
    const payload = fields.join('\n')
    const id = eventId
    fields = []
    eventId = undefined
    eventSize = 0
    if (!payload) return

    let event
    try {
      event = JSON.parse(payload)
    } catch {
      throw interrupted('流式响应包含不完整或无效的 JSON，请重试')
    }
    if (!event || typeof event !== 'object' || typeof event.type !== 'string') {
      throw interrupted('流式事件格式无效，请重试')
    }

    if (
      (event.type === 'delta' && typeof event.text !== 'string') ||
      (event.type === 'done' && event.state !== undefined && event.state !== 'succeeded')
    ) {
      throw interrupted('流式事件内容无效，请重试')
    }
    const hasRun = event.run_id !== undefined || event.sequence !== undefined
    if (
      hasRun &&
      (typeof event.run_id !== 'string' ||
        !event.run_id ||
        !Number.isSafeInteger(event.sequence) ||
        event.sequence < 1 ||
        (runId && event.run_id !== runId))
    ) {
      throw interrupted('流式响应的运行标识无效，请重试')
    }
    const identity = hasRun ? event.run_id + ':' + event.sequence : id
    if (identity !== undefined && seen.has(identity)) return
    if ((runId && !hasRun) || (hasRun && event.sequence !== sequence + 1) || terminal) {
      throw interrupted('流式响应的事件顺序无效，请重试')
    }
    if (identity !== undefined) {
      if (seen.size >= 65536) throw interrupted('流式事件过多，请重试')
      seen.add(identity)
    }
    if (hasRun) {
      runId = event.run_id
      sequence = event.sequence
    }
    accountGuard(authStore, owner, generation)
    if (event.type === 'done' || event.type === 'error') terminal = event
    else onEvent(event)
  }
  function line(value) {
    if (!value) {
      dispatch()
      return
    }
    eventSize += value.length
    if (eventSize > maxEvent) throw interrupted('流式事件过大，请重试')
    const separator = value.indexOf(':')
    const name = separator < 0 ? value : value.slice(0, separator)
    const field = separator < 0 ? '' : value.slice(separator + 1).replace(/^ /, '')
    if (name === 'data') fields.push(field)
    if (name === 'id' && field && !field.includes('\u0000')) eventId = field
  }
  function feed(text, final) {
    buffer += text
    const limit = !final && buffer.endsWith('\r') ? buffer.length - 1 : buffer.length
    let offset = 0
    for (const ending of buffer.slice(0, limit).matchAll(/\r\n|[\r\n]/g)) {
      line(buffer.slice(offset, ending.index))
      offset = ending.index + ending[0].length
    }
    buffer = buffer.slice(offset)
    if (eventSize + buffer.length > maxEvent) throw interrupted('流式事件过大，请重试')
    if (final) {
      if (buffer) line(buffer)
      dispatch()
    }
  }
  function decode(value, stream) {
    try {
      return decoder.decode(value, { stream })
    } catch {
      throw interrupted('流式响应的 UTF-8 编码无效，请重试')
    }
  }
  let atEof = false
  try {
    for (;;) {
      let next
      try {
        next = await reader.read()
      } catch (error) {
        if (signal?.aborted || error?.name === 'AbortError') throw error
        throw interrupted('流式连接中断，请重试')
      }
      if (next.done) break
      feed(decode(next.value, true), false)
    }
    atEof = true
    feed(decode(undefined, false), true)
    if (!terminal) throw interrupted('连接提前结束，回答尚未完成，请重试')
    accountGuard(authStore, owner, generation)
    onEvent(terminal)
  } finally {
    if (!atEof) reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}

export const http = {
  get: (path, opts) => request('GET', path, opts),
  post: (path, body, opts) => request('POST', path, { ...opts, body }),
  put: (path, body, opts) => request('PUT', path, { ...opts, body }),
  patch: (path, body, opts) => request('PATCH', path, { ...opts, body }),
  del: (path, opts) => request('DELETE', path, opts),
}

// 带鉴权拉取二进制（图片附件 view 接口需要 Authorization 头，<img> 标签无法带 token）
export async function fetchBlob(url) {
  const authStore = useAuthStore()
  const owner = authStore.user?.id
  const generation = authStore.sessionGeneration
  const doFetch = (token) =>
    fetch(url, { headers: token ? { Authorization: 'Bearer ' + token } : {} })
  let res = await doFetch(authStore.accessToken)
  accountGuard(authStore, owner, generation)
  // access 过期：复用全局刷新一次后重试，避免令牌过期瞬间图片被误判为加载失败
  if (res.status === 401 && authStore.canRefresh) {
    const ok = await authStore.tryRefresh({ throwOnError: true })
    accountGuard(authStore, owner, generation)
    if (ok) res = await doFetch(authStore.accessToken)
    accountGuard(authStore, owner, generation)
  }
  if (!res.ok) throw new Error('图片加载失败')
  const blob = await res.blob()
  accountGuard(authStore, owner, generation)
  return blob
}
