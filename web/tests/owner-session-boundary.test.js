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
it('旧会话响应保持原样，不根据角色推测动作', async () => {
  const old = { principal_id: 'fixture', role: 'operator', expires_at: '2030-01-01T00:00:00Z' }
  const send = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ data: old }) })
  expect(await ownerSessionClient('ow1_' + 'x'.repeat(43), send).read()).toEqual(old)
})
