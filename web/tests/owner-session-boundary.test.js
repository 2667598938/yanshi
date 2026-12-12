import { expect, it, vi } from 'vitest'
import { ownerSessionClient } from '../src/api/ownerSession'
it('会员凭据不能发送；后台拒绝不借用会员令牌、续期或重试', async () => {
  const send = vi.fn().mockResolvedValue({ ok: false, status: 401 })
  expect(() => ownerSessionClient('member-token', send)).toThrow()
  expect(send).not.toHaveBeenCalled()
  const token = 'ow1_' + 'x'.repeat(43)
  await expect(ownerSessionClient(token, send).read()).rejects.toMatchObject({ status: 401 })
  expect(send).toHaveBeenCalledTimes(1)
  expect(send).toHaveBeenCalledWith('/api/v1/owner/session', {
    method: 'GET',
    credentials: 'omit',
    mode: 'same-origin',
    redirect: 'error',
    cache: 'no-store',
    headers: { Authorization: 'Bearer ' + token },
  })
})
