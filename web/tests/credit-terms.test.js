// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import ActivitiesView from '../src/views/ActivitiesView.vue'
import { marketingApi as api } from '../src/api'
import { fmtDateTime } from '../src/utils/time'

vi.mock('vue-router', () => ({ useRoute: () => ({ query: {} }), useRouter: () => ({}) }))
vi.mock('../src/api', () => ({
  marketingApi: {
    campaigns: vi.fn(),
    claims: vi.fn(),
    coupons: vi.fn(),
    claim: vi.fn(),
    redeem: vi.fn(),
  },
}))
const toast = vi.hoisted(() => vi.fn())
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast }) }))
const promo = {
  id: 4,
  title: '阅读礼',
  version: 3,
  eligible: true,
  reward_type: 'token_units',
  reward_valid_days: 7,
  reward_value: { units: 60 },
  auto_approve: false,
}
const coupon = {
  id: 7,
  code: 'GIFT',
  kind: 'token_units',
  status: 'active',
  value: { units: 75 },
  expires_at: '2030-01-04T23:30:00Z',
  token_valid_days: 30,
}
let view
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(new Date('2030-01-01T00:00:00Z'))
  api.campaigns.mockResolvedValue([promo])
  api.claims.mockResolvedValue([])
  api.coupons.mockResolvedValue([])
})
afterEach(() => {
  view?.unmount()
  vi.useRealTimers()
  vi.clearAllMocks()
})
async function open() {
  view = mount(ActivitiesView, { global: { stubs: { RouterLink: true } } })
  await flushPromises()
}
it('领取时核对活动版本，变更时刷新，旧申请按原天数展示', async () => {
  api.claims.mockResolvedValue([
    {
      claim_no: 'A',
      status: 'pending',
      reward_snapshot: {
        campaign_title: '阅读礼',
        type: 'token_units',
        value: { units: 50 },
        valid_days: 14,
      },
    },
  ])
  await open()
  expect(view.get('article').text()).toContain('审核通过后发放')
  expect(view.get('article').text()).toContain('7 天')
  expect(view.get('.row').text()).toContain('14 天')
  api.claim.mockRejectedValueOnce({ status: 409, message: '活动已更新' })
  api.campaigns.mockResolvedValue([{ ...promo, reward_valid_days: 2, version: 4 }])
  await view.get('article button').trigger('click')
  await flushPromises()
  expect(api.claim).toHaveBeenCalledWith(4, expect.any(String), 3)
  expect(view.get('article').text()).toContain('2 天')
  expect(toast).toHaveBeenCalledWith('活动已更新')
})
it('旧记录的 UTC 时间按本地显示，过期后仍保留发放记录', async () => {
  api.claims.mockResolvedValue([
    {
      claim_no: 'B',
      status: 'granted',
      reward_snapshot: {
        type: 'token_units',
        token_units: 60,
        token_expires_at: '2029-12-31T23:30:00',
      },
    },
  ])
  await open()
  expect(view.get('.row').text()).toContain(fmtDateTime('2029-12-31T23:30:00Z'))
  expect(view.get('.row').text()).toContain('已过期')
})
it('额度券展示两段期限，已兑换的额度按实际发放记录显示', async () => {
  api.campaigns.mockResolvedValue([
    {
      ...promo,
      reward_type: 'coupon',
      reward_value: { kind: 'token_units', units: 75 },
      reward_valid_days: 3,
      token_valid_days: 30,
    },
  ])
  api.coupons.mockResolvedValue([coupon])
  await open()
  expect(view.get('article').text()).toContain('3 天内兑换')
  expect(view.get('.coupon').text()).toContain(fmtDateTime(coupon.expires_at))
  expect(view.get('.coupon').text()).toContain('兑换后额度有效 30 天')
  const used = { ...coupon, status: 'used', token_expires_at: '2030-02-02T08:00:00Z' }
  api.redeem.mockResolvedValue(used)
  api.coupons.mockResolvedValue([used])
  api.claims.mockResolvedValue([
    {
      claim_no: 'C',
      status: 'granted',
      reward_snapshot: { type: 'coupon', value: coupon.value },
      coupon: used,
    },
  ])
  await view.get('.coupon button').trigger('click')
  await flushPromises()
  expect(view.text()).toContain(fmtDateTime(used.token_expires_at))
  expect(view.text()).not.toContain(fmtDateTime(coupon.expires_at))
  expect(view.find('.coupon button').exists()).toBe(false)
})
it('页面停留到券过期时撤下兑换操作', async () => {
  api.coupons.mockResolvedValue([{ ...coupon, expires_at: '2030-01-01T00:00:02Z' }])
  await open()
  expect(view.get('.coupon button').text()).toBe('兑换')
  await vi.advanceTimersByTimeAsync(3000)
  expect(view.find('.coupon button').exists()).toBe(false)
  expect(view.text()).toContain('已过期')
})

it('无原期限的历史奖励提示核对，不使用券截止日或当前活动天数推算', async () => {
  api.claims.mockResolvedValue([
    {
      claim_no: 'D',
      status: 'granted',
      reward_snapshot: { type: 'coupon' },
      coupon: { ...coupon, status: 'used' },
    },
    { claim_no: 'E', status: 'pending', reward_snapshot: { type: 'token_units' } },
    {
      claim_no: 'F',
      status: 'granted',
      reward_snapshot: { type: 'token_units', token_expires_at: 'broken' },
    },
    {
      claim_no: 'G',
      status: 'pending',
      reward_snapshot: { type: 'membership_days', value: { days: 5 } },
    },
  ])
  await open()
  const records = view.findAll('.row')
  expect(records[0].text()).toContain('到期时间待核对')
  expect(records[0].text()).not.toContain(fmtDateTime(coupon.expires_at))
  expect(records[1].text()).toContain('有效期待核对')
  expect(records[2].text()).toContain('到期时间待核对')
  expect(records[3].text()).not.toContain('待核对')
  expect(view.text()).not.toContain('undefined')
})
