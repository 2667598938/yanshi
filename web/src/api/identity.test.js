import { describe, expect, it, vi } from 'vitest'
import { createIdentityClient } from './identity'

const response = (data, status = 200, headers) =>
  new Response(JSON.stringify(data), { status, headers })

function tokens(id, access) {
  return { session_id: id, access_token: access, expires_at: '2030-01-01T00:10:00Z' }
}

describe('isolated R1 identity client', () => {
  it('uses the confirmed registration intent, preserving the command key', async () => {
    const send = vi
      .fn()
      .mockResolvedValue(response({ account_id: 'account', login_required: true }))
    const client = createIdentityClient({ send })
    await client.confirmRegistration('intent', {
      intentTicket: 'proof',
      documentIds: ['terms'],
      password: 'synthetic password',
      idempotencyKey: 'registration-command',
    })
    const [path, options] = send.mock.calls[0]
    expect(path).toBe('/api/v1/auth/registration-intents/intent/confirm')
    expect(options).toMatchObject({
      method: 'POST',
      credentials: 'same-origin',
      cache: 'no-store',
      redirect: 'error',
    })
    expect(options.headers['Idempotency-Key']).toBe('registration-command')
    expect(JSON.parse(options.body)).toEqual({
      intent_ticket: 'proof',
      accepted_document_ids: ['terms'],
      new_password: 'synthetic password',
    })
  })

  it('reads the CSRF cookie under the shared lock and only sends the access token to protected operations', async () => {
    let locked = false
    const lock = async (task) => {
      locked = true
      try {
        return await task()
      } finally {
        locked = false
      }
    }
    const send = vi
      .fn()
      .mockResolvedValueOnce(response(tokens('session', 'private-access')))
      .mockResolvedValueOnce(response({ items: [] }))
      .mockResolvedValueOnce(response({ data: { revoked: true } }))
    const client = createIdentityClient({
      send,
      lock,
      csrf: () => {
        expect(locked).toBe(true)
        return 'csrf-generation'
      },
    })

    expect(await client.refresh()).toEqual({ id: 'session', expiresAt: '2030-01-01T00:10:00Z' })
    expect(send.mock.calls[0][1]).toMatchObject({
      body: '{}',
      headers: { 'X-CSRF-Token': 'csrf-generation' },
    })
    await client.listSessions()
    expect(send.mock.calls[1][1].headers.Authorization).toBe('Bearer private-access')

    await client.revokeSession('session', '4', 'logout-command')
    expect(() => client.listSessions()).toThrow('AUTH_REQUIRED')
    expect(send.mock.calls[2][1].headers['Idempotency-Key']).toBe('logout-command')
  })

  it('clears the in-memory session when another account replaces the shared cookie', async () => {
    const send = vi
      .fn()
      .mockResolvedValueOnce(response(tokens('first', 'first-access')))
      .mockResolvedValueOnce(response(tokens('second', 'second-access')))
    const client = createIdentityClient({ send, lock: (task) => task(), csrf: () => 'csrf' })

    await client.login('first@example.test', 'synthetic password')
    await expect(client.refresh()).rejects.toMatchObject({ code: 'SESSION_CHANGED' })
    expect(() => client.listSessions()).toThrow('AUTH_REQUIRED')
    expect(send).toHaveBeenCalledTimes(2)
  })

  it('surfaces retry metadata without exposing a backend error body', async () => {
    const send = vi
      .fn()
      .mockResolvedValue(
        response({ code: 'RATE_LIMITED', detail: 'internal detail' }, 429, { 'Retry-After': '9' }),
      )
    const client = createIdentityClient({ send })
    await expect(
      client.issueChallenge('email@example.test', 'challenge-command'),
    ).rejects.toMatchObject({
      message: 'RATE_LIMITED',
      status: 429,
      retryAfter: 9,
    })
  })
})
