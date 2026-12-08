const csrfCookie = '__Host-yanshi-csrf'
const sessionLock = 'yanshi-r1-identity-session'

function readCsrf() {
  const name = csrfCookie + '='
  return document.cookie
    .split(/;\s*/)
    .find((value) => value.startsWith(name))
    ?.slice(name.length)
}

function serializeSessionChange(task) {
  // A refresh rotates the shared cookie. Read it only after this tab obtains the lock.
  if (!navigator.locks) throw new IdentityError('SESSION_LOCK_UNAVAILABLE')
  return navigator.locks.request(sessionLock, task)
}

export class IdentityError extends Error {
  constructor(code, status, retryAfter) {
    super(code)
    this.name = 'IdentityError'
    this.code = code
    this.status = status
    this.retryAfter = retryAfter
  }
}

export function createIdentityClient({
  send = (...args) => fetch(...args),
  csrf = readCsrf,
  lock = serializeSessionChange,
} = {}) {
  let session = null

  async function request(path, { body, accessToken, idempotencyKey, csrfToken } = {}) {
    const headers = { Accept: 'application/json, application/problem+json' }
    if (body !== undefined) headers['Content-Type'] = 'application/json'
    if (accessToken) headers.Authorization = 'Bearer ' + accessToken
    if (idempotencyKey) headers['Idempotency-Key'] = idempotencyKey
    if (csrfToken) headers['X-CSRF-Token'] = csrfToken

    const response = await send('/api/v1' + path, {
      method: body === undefined ? 'GET' : 'POST',
      credentials: 'same-origin',
      cache: 'no-store',
      redirect: 'error',
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
    const data = await response.json().catch(() => null)
    if (!response.ok || !data) {
      const retry = response.headers.get('Retry-After')
      throw new IdentityError(
        data?.code ?? 'IDENTITY_REQUEST_FAILED',
        response.status,
        retry && /^\d+$/.test(retry) ? Number(retry) : undefined,
      )
    }
    return data
  }

  function updateSession(data) {
    session = {
      id: data.session_id,
      expiresAt: data.expires_at,
      accessToken: data.access_token,
    }
    return { id: session.id, expiresAt: session.expiresAt }
  }

  function requireSession() {
    if (!session) throw new IdentityError('AUTH_REQUIRED', 401)
    return session
  }

  return {
    providers: () => request('/auth/providers'),
    issueChallenge(email, idempotencyKey) {
      return request('/auth/challenges', {
        body: { purpose: 'registration', channel: 'email', target: email },
        idempotencyKey,
      })
    },
    verifyChallenge(id, proof) {
      return request('/auth/challenges/' + encodeURIComponent(id) + '/verify', { body: { proof } })
    },
    createRegistrationIntent(verificationTicket) {
      return request('/auth/registration-intents', {
        body: { verification_ticket: verificationTicket },
      })
    },
    confirmRegistration(id, { intentTicket, documentIds, password, idempotencyKey }) {
      return request('/auth/registration-intents/' + encodeURIComponent(id) + '/confirm', {
        body: {
          intent_ticket: intentTicket,
          accepted_document_ids: documentIds,
          new_password: password,
        },
        idempotencyKey,
      })
    },
    legalDocuments(cursor) {
      const query = cursor == null ? '' : '?' + new URLSearchParams({ cursor })
      return request('/auth/legal-documents' + query)
    },
    login(identifier, password) {
      return lock(async () =>
        updateSession(
          await request('/auth/login', {
            body: { identifier, password },
          }),
        ),
      )
    },
    refresh() {
      return lock(async () => {
        const csrfToken = csrf()
        if (!csrfToken) {
          session = null
          throw new IdentityError('AUTH_REQUIRED', 401)
        }
        try {
          const data = await request('/auth/refresh', { body: {}, csrfToken })
          if (session && session.id !== data.session_id) {
            throw new IdentityError('SESSION_CHANGED', 401)
          }
          return updateSession(data)
        } catch (error) {
          if (error.status === 401) session = null
          throw error
        }
      })
    },
    listSessions() {
      return request('/me/sessions', { accessToken: requireSession().accessToken })
    },
    revokeSession(id, revision, idempotencyKey) {
      return lock(async () => {
        const current = requireSession()
        const result = await request('/me/sessions/' + encodeURIComponent(id) + '/revoke', {
          body: { expected_revision: revision },
          accessToken: current.accessToken,
          idempotencyKey,
        })
        if (id === current.id) session = null
        return result
      })
    },
  }
}
