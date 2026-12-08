import { expect, it, vi } from 'vitest'
import { createIdentityClient, IdentityError } from './identity'

const endpoint = '/api/v1/auth/legal-documents'
const response = (data, options) => new Response(JSON.stringify(data), options)

it('reads the first page and sends back the server cursor without changing the returned agreements', async () => {
  const firstPage = {
    items: [
      {
        id: '10000000-0000-4000-8000-000000000001',
        document_key: 'terms',
        version: '9007199254740993',
        content_ref: 'synthetic:terms:9007199254740993',
        published_at: '2026-12-01T08:00:00Z',
      },
    ],
    next_cursor: 'opaque+/=?&page#2',
  }
  const lastPage = {
    items: [
      {
        id: '10000000-0000-4000-8000-000000000002',
        document_key: 'privacy',
        version: '7',
        content_ref: 'synthetic:privacy:7',
        published_at: '2026-12-01T09:00:00Z',
      },
    ],
    next_cursor: null,
  }
  const send = vi
    .fn()
    .mockResolvedValueOnce(response(firstPage))
    .mockResolvedValueOnce(response(lastPage))
  const client = createIdentityClient({ send })
  const request = {
    method: 'GET',
    credentials: 'same-origin',
    cache: 'no-store',
    redirect: 'error',
    headers: { Accept: 'application/json, application/problem+json' },
    body: undefined,
  }

  const page = await client.legalDocuments()
  expect(page).toEqual(firstPage)
  expect(send).toHaveBeenNthCalledWith(1, endpoint, request)
  await expect(client.legalDocuments(page.next_cursor)).resolves.toEqual(lastPage)
  expect(send).toHaveBeenNthCalledWith(
    2,
    endpoint + '?cursor=opaque%2B%2F%3D%3F%26page%232',
    request,
  )
  expect(send).toHaveBeenCalledTimes(2)
})

it.each([
  { code: 'VALIDATION_FAILED', status: 422, retryAfter: undefined },
  { code: 'SERVICE_UNAVAILABLE', status: 503, retryAfter: 9 },
])(
  'surfaces $code to the caller without returning a page',
  async ({ code, status, retryAfter }) => {
    const send = vi.fn().mockResolvedValue(
      response(
        { code, detail: 'synthetic internal detail' },
        {
          status,
          headers: retryAfter === undefined ? {} : { 'Retry-After': String(retryAfter) },
        },
      ),
    )
    const client = createIdentityClient({ send })

    const pending = client.legalDocuments('synthetic-page-cursor')
    await expect(pending).rejects.toBeInstanceOf(IdentityError)
    await expect(pending).rejects.toMatchObject({ code, message: code, status, retryAfter })
    expect(send).toHaveBeenCalledTimes(1)
  },
)
