// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import Wallet from '../src/views/admin-ai/WalletPanel.vue'
import { aiAdminApi } from '../src/api/aiAdmin'
vi.mock('../src/api/aiAdmin', () => ({ aiAdminApi: { walletRun: vi.fn() } }))
const id = 'a0c1f500-bbbb-4ccc-8ddd-012345678901'
it.each([
  ['succeeded', id, true],
  ['failed', id, true],
  ['failed', '', false],
  ['succeeded', '11111111-2222-4333-8444-555555555555', false],
  ['failed', 'synthetic-provider-ref', false],
])('copies only an authorized returned internal id %s %s', async (state, run_id, allowed) => {
  const writeText = vi.fn().mockResolvedValue(undefined)
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } })
  aiAdminApi.walletRun.mockResolvedValue({
    state,
    run_id,
    provider_request_id: 'synthetic-provider-ref',
  })
  const w = mount(Wallet)
  const input = w.get('input[placeholder*="UUID"]')
  await input.setValue(id)
  expect(writeText).not.toHaveBeenCalled()
  await input.element.closest('form').dispatchEvent(new Event('submit', { cancelable: true }))
  await flushPromises()
  const btn = w.findAll('button').find((b) => b.text() === '复制生成记录 ID')
  expect(Boolean(btn)).toBe(allowed)
  expect(writeText).not.toHaveBeenCalled()
  if (allowed) {
    await btn.trigger('click')
    await flushPromises()
    expect(writeText.mock.calls).toEqual([[id]])
    expect(w.text()).toContain('已复制生成记录 ID')
    writeText.mockRejectedValueOnce(Error('clipboard unavailable'))
    await btn.trigger('click')
    await flushPromises()
    expect(w.text()).toContain('无法复制，请手动选择')
  }
  w.unmount()
})
