// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'
import Page from '../src/views/AdminMarketingView.vue'
const api = vi.hoisted(() => ({ campaigns: vi.fn(), claims: vi.fn(), coupons: vi.fn() }))
vi.mock('../src/api', () => ({ adminMarketingApi: api }))
vi.mock('vue-router', () => ({ useRouter: () => ({}) }))
beforeEach(() => {
  for (const fn of Object.values(api)) fn.mockReset().mockResolvedValue([])
})
it.each([
  ['campaigns', '活动'],
  ['claims', '领取'],
  ['coupons', '优惠券'],
])('preserves successful siblings and retries only %s', async (key, label) => {
  api.campaigns.mockResolvedValue([{ id: 1, title: '合成春季' }])
  api.coupons.mockResolvedValue([{ id: 1, code: '合成券' }])
  api[key].mockRejectedValueOnce(new Error('503'))
  const w = mount(Page)
  await flushPromises()
  expect(w.text()).toContain(label + '读取失败')
  expect(w.text()).not.toContain('还没有活动')
  expect(w.text()).toContain(key === 'campaigns' ? '合成券' : '合成春季')
  await w.get('[role="alert"] button').trigger('click')
  await flushPromises()
  expect(w.find('[role="alert"]').exists()).toBe(false)
  for (const k of Object.keys(api)) expect(api[k]).toHaveBeenCalledTimes(k === key ? 2 : 1)
  w.unmount()
})
it('does not present old mutable claim controls when a refresh fails', async () => {
  api.claims
    .mockResolvedValueOnce([{ claim_no: '测试领取', campaign_id: 1, status: 'pending' }])
    .mockRejectedValueOnce(new Error('503'))
  const w = mount(Page)
  await flushPromises()
  expect(w.text()).toContain('测试领取')
  await w.get('.nav button:last-child').trigger('click')
  await flushPromises()
  expect(w.text()).toContain('领取读取失败')
  expect(w.text()).not.toContain('测试领取')
  expect(w.text()).toContain('还没有活动')
  w.unmount()
})
