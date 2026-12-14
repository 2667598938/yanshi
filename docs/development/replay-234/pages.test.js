// @vitest-environment happy-dom
// Copy into the matching candidate's temporary web/tests directory.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { adminMarketingApi, commerceApi, marketingApi, vipApi } from '../src/api'
import ActivitiesView from '../src/views/ActivitiesView.vue'
import AdminMarketingView from '../src/views/AdminMarketingView.vue'
import VipView from '../src/views/VipView.vue'
import fixture from './coupons-234.json'

vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ user: {}, setUser: vi.fn() }) }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
vi.mock('../src/api', () => ({
  marketingApi: { campaigns: vi.fn(), claims: vi.fn(), coupons: vi.fn() },
  adminMarketingApi: { campaigns: vi.fn(), claims: vi.fn(), coupons: vi.fn() },
  vipApi: { status: vi.fn(), plans: vi.fn() },
  commerceApi: { products: vi.fn(), createManualOrder: vi.fn(), createOrder: vi.fn() },
}))

let page

async function show(view) {
  page = mount(view, { global: { stubs: { OperationContacts: true } } })
  await flushPromises()
}

afterEach(() => page?.unmount())

describe.each(['manual', 'sandbox'])('旧库升级 %s', (mode) => {
  const manual = mode === 'manual'
  const submit = manual ? commerceApi.createManualOrder : commerceApi.createOrder
  const other = manual ? commerceApi.createOrder : commerceApi.createManualOrder

  beforeEach(() => {
    expect(fixture.commit).toMatch(/^[0-9a-f]{40}$/)
    expect(fixture.commit).toBe(process.env.REPLAY_234_SHA)
    const { member, operator } = fixture.modes[mode]
    vi.resetAllMocks()
    for (const api of [marketingApi, adminMarketingApi]) {
      api.campaigns.mockResolvedValue([])
      api.claims.mockResolvedValue([])
    }
    marketingApi.coupons.mockResolvedValue(structuredClone(member))
    adminMarketingApi.coupons.mockResolvedValue(structuredClone(operator))
    vipApi.status.mockResolvedValue({ is_vip: false })
    vipApi.plans.mockResolvedValue([])
    commerceApi.products.mockResolvedValue({
      payment_mode: mode, manual_purchasable: manual, purchasable: !manual,
      items: [{ kind: 'membership', sku: 'vip_monthly', title: '月卡', price_cny: 19, days: 30 }],
    })
    submit.mockResolvedValue({ order_no: 'TEST' })
  })

  it('活动中心不把缺比例券列为可抵扣', async () => {
    await show(ActivitiesView)
    const rows = page.findAll('.coupon, .b-coupon').map((row) => row.text())
    expect(rows.some((row) => row.includes('VALID') && row.includes('20%'))).toBe(true)
    expect(rows.filter((row) => row.includes('LEGACY') && /下单抵扣|下单时填写代码抵扣/.test(row))).toEqual([])
  })

  it('后台不把已绑定会员的两张券标为通用', async () => {
    await show(AdminMarketingView)
    for (const code of ['LEGACY', 'VALID']) {
      const label = page.findAll('strong').find((item) => item.text() === code)
      expect(label, code).toBeDefined()
      expect.soft(label.element.parentElement.textContent).not.toContain('通用')
    }
  })

  it('会员中心不能点选缺比例券并传给订单接口', async () => {
    await show(VipView)
    const chips = page.findAll('.coupon-chips button')
    expect(chips.some((button) => button.text().includes('VALID'))).toBe(true)
    const legacy = chips.find((button) => button.text().includes('LEGACY'))
    if (legacy && !legacy.element.disabled) {
      await legacy.trigger('click')
      expect.soft(page.get('.coupon-input-row input').element.value, legacy.text()).not.toBe('LEGACY')
      await page.get('.buy-btn').trigger('click')
      await flushPromises()
    }
    expect(submit.mock.calls).toEqual([])
    expect(other).not.toHaveBeenCalled()
  })

  it.each(['VALID', ''])('会员购买保留对照券或原价，券码为 "%s"', async (code) => {
    await show(VipView)
    if (code) {
      const valid = page.findAll('.coupon-chips button').find((button) => button.text().includes(code))
      expect(valid.text()).toContain('20%')
      await valid.trigger('click')
    }
    await page.get('.buy-btn').trigger('click')
    await flushPromises()
    expect(submit).toHaveBeenCalledTimes(1)
    const args = ['vip_monthly', expect.any(String)]
    if (manual) args.push('')
    expect(submit).toHaveBeenCalledWith(...args, code)
    expect(other).not.toHaveBeenCalled()
  })
})
