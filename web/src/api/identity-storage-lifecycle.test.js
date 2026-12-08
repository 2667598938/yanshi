// @vitest-environment happy-dom
import { expect, it, vi } from 'vitest'
import { createIdentityClient } from './identity'

const response = (data) => new Response(JSON.stringify(data))

it('keeps access in one client, restores it by refresh, and clears it on current-session revoke', async () => {
  // Restore the browser-like Storage API replaced by the shared test setup.
  vi.stubGlobal('localStorage', new window.Storage())
  const id = '10000000-0000-4000-8000-000000000001'
  const expiresAt = '2030-01-01T00:10:00Z'
  const issuedAccess = 'A'.repeat(43)
  const refreshedAccess = 'B'.repeat(43)
  const devices = {
    items: [
      {
        id,
        authenticated_at: '2030-01-01T00:00:00Z',
        expires_at: expiresAt,
        status: 'active',
        revision: '4',
      },
    ],
  }
  const revoked = { data: { revoked: true } }
  const send = vi
    .fn()
    .mockResolvedValueOnce(
      response({ session_id: id, expires_at: expiresAt, access_token: issuedAccess }),
    )
    .mockResolvedValueOnce(response(devices))
    .mockResolvedValueOnce(
      response({ session_id: id, expires_at: expiresAt, access_token: refreshedAccess }),
    )
    .mockResolvedValueOnce(response(devices))
    .mockResolvedValueOnce(response(revoked))
  const options = { send, lock: (task) => task(), csrf: () => 'C'.repeat(43) }

  const firstClient = createIdentityClient(options)
  await expect(
    firstClient.login('student@example.invalid', 'synthetic login password'),
  ).resolves.toEqual({ id, expiresAt })
  expect(window.localStorage.length).toBe(0)
  expect(window.sessionStorage.length).toBe(0)
  expect(document.cookie).not.toContain(issuedAccess)

  const reopenedClient = createIdentityClient(options)
  expect(() => reopenedClient.listSessions()).toThrow('AUTH_REQUIRED')
  expect(send).toHaveBeenCalledTimes(1)
  await expect(firstClient.listSessions()).resolves.toEqual(devices)
  expect(send).toHaveBeenNthCalledWith(
    2,
    '/api/v1/me/sessions',
    expect.objectContaining({
      method: 'GET',
      headers: expect.objectContaining({ Authorization: `Bearer ${issuedAccess}` }),
    }),
  )

  await expect(reopenedClient.refresh()).resolves.toEqual({ id, expiresAt })
  expect(send).toHaveBeenNthCalledWith(3, '/api/v1/auth/refresh', {
    method: 'POST',
    credentials: 'same-origin',
    cache: 'no-store',
    redirect: 'error',
    headers: {
      Accept: 'application/json, application/problem+json',
      'Content-Type': 'application/json',
      'X-CSRF-Token': 'C'.repeat(43),
    },
    body: '{}',
  })
  await expect(reopenedClient.listSessions()).resolves.toEqual(devices)
  expect(send).toHaveBeenNthCalledWith(
    4,
    '/api/v1/me/sessions',
    expect.objectContaining({
      method: 'GET',
      headers: expect.objectContaining({ Authorization: `Bearer ${refreshedAccess}` }),
    }),
  )
  expect(window.localStorage.length).toBe(0)
  expect(window.sessionStorage.length).toBe(0)
  expect(document.cookie).not.toContain(refreshedAccess)

  await expect(reopenedClient.revokeSession(id, '4', 'synthetic-logout')).resolves.toEqual(revoked)
  expect(send).toHaveBeenNthCalledWith(
    5,
    `/api/v1/me/sessions/${id}/revoke`,
    expect.objectContaining({
      method: 'POST',
      body: '{"expected_revision":"4"}',
      headers: expect.objectContaining({
        Authorization: `Bearer ${refreshedAccess}`,
        'Idempotency-Key': 'synthetic-logout',
      }),
    }),
  )
  expect(() => reopenedClient.listSessions()).toThrow('AUTH_REQUIRED')
  expect(send).toHaveBeenCalledTimes(5)
})
