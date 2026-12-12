// @vitest-environment happy-dom
// P5 回归：VIP 月/季/年定价展示、AI 用量可见、免费额度用完才拦、精品资料提示。
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import { it, expect, vi, beforeEach, afterEach } from 'vitest'

const push = vi.fn()
const toast = vi.fn()
vi.mock('../src/stores/auth', () => ({
  useAuthStore: () => ({ user: { id: 2, nickname: '研友' }, setUser: vi.fn() }),
}))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast }) }))
vi.mock('../src/composables/useConfirm', () => ({ askConfirm: vi.fn() }))
vi.mock('../src/composables/useClipboard', () => ({
  useClipboard: () => ({ copy: vi.fn(), manualCopy: { value: null } }),
}))
vi.mock('../src/api', () => ({
  aiApi: {
    enabled: vi.fn(),
    key: vi.fn(),
    scenes: vi.fn(),
    usage: vi.fn(),
    createConversation: vi.fn(),
    chatStream: vi.fn(),
    importTasks: vi.fn(),
    undoTasks: vi.fn(),
    conversations: vi.fn(),
    conversation: vi.fn(),
  },
  vipApi: { status: vi.fn(), plans: vi.fn(), redeem: vi.fn() },
  resourceApi: { get: vi.fn(), create: vi.fn(), update: vi.fn() },
  attachmentApi: { uploadImage: vi.fn() },
}))
vi.mock('../src/sync/engine', () => ({ syncNow: vi.fn().mockResolvedValue(false) }))

import VipView from '../src/views/VipView.vue'
import AiView from '../src/views/AiView.vue'
import ResourceDetailView from '../src/views/ResourceDetailView.vue'
import { vipApi, aiApi, resourceApi } from '../src/api'
import { db } from '../src/db'
import { useSubjectsStore } from '../src/stores/subjects'

const PLANS = [
  {
    key: 'monthly',
    label: '月卡',
    days: 30,
    price_cny: 19,
    note: '默认定价，用户可改：月 19 元 / 季 49 元 / 年 149 元；暂未接支付网关，开通走兑换码或管理员发放，不会静默扣费。',
  },
  { key: 'quarterly', label: '季卡', days: 90, price_cny: 49, note: '默认定价，用户可改。' },
  { key: 'yearly', label: '年卡', days: 365, price_cny: 149, note: '默认定价，用户可改。' },
]

beforeEach(async () => {
  await db.open()
  vi.clearAllMocks()
  vipApi.status.mockResolvedValue({
    is_vip: false,
    vip_until: null,
    vip_permanent: false,
    legacy_permanent: false,
    needs_confirmation: false,
    days_left: 0,
  })
  vipApi.plans.mockResolvedValue(PLANS)
  aiApi.enabled.mockResolvedValue({
    enabled: true,
    access: false,
    free_remaining: 2,
    free_daily_limit: 5,
    vision: true,
    tools: false,
    search: false,
    model_vision: false,
    model_tools: false,
  })
  aiApi.key.mockResolvedValue({ configured: true })
  aiApi.scenes.mockResolvedValue([])
  aiApi.usage.mockResolvedValue({
    requests: 3,
    remaining: 2,
    daily_limit: 5,
    vip_unlimited: false,
    quota_kind: 'free',
  })
  aiApi.createConversation.mockResolvedValue({ id: 41 })
  aiApi.conversations.mockResolvedValue([])
  resourceApi.get.mockResolvedValue({
    id: 5,
    title: '精品冲刺资料',
    url: 'https://pan.quark.cn/s/abc******',
    code: '',
    category: '其他',
    intro: '精品测试',
    masked: true,
    is_premium: true,
    premium_hint: '精品资料：完整链接与提取码需 VIP（月/季/年）查看；暂未接支付，开通见会员中心。',
    can_edit: false,
    can_delete: false,
    owner: { id: 9, nickname: '发布者' },
    like_count: 0,
    favorited: false,
    review_status: 'approved',
  })
})

afterEach(async () => {
  await db.delete().catch(() => {})
})

async function mountWithRouter(comp, path) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div/>' } },
      { path: '/vip', component: { template: '<div/>' } },
      { path: '/vip/redeem', component: { template: '<div/>' } },
      { path: '/requests', component: { template: '<div/>' } },
      { path: '/ai', component: { template: '<div/>' } },
      { path: '/ai/settings', component: { template: '<div/>' } },
      { path: '/resources/:id', component: { template: '<div/>' } },
    ],
  })
  await router.push(path)
  await router.isReady()
  const wrapper = mount(comp, { global: { plugins: [router], stubs: { BlobImage: true } } })
  await flushPromises()
  return wrapper
}

it('会员中心展示月/季/年三档价格与邀请码开通说明', async () => {
  const wrapper = await mountWithRouter(VipView, '/vip')
  await flushPromises()
  const text = wrapper.text()
  expect(text).toContain('月卡 · ¥19')
  expect(text).toContain('季卡 · ¥49')
  expect(text).toContain('年卡 · ¥149')
  expect(text).toContain('当前套餐展示价')
  expect(text).toContain('使用邀请码')
  wrapper.unmount()
})

it.each([false, true])('会员中心不以会员身份承诺无限AI（会员=%s）', async (isVip) => {
  vipApi.status.mockResolvedValue({ is_vip: isVip, days_left: 10 })
  aiApi.enabled.mockResolvedValue({ enabled: false, access: false })
  aiApi.usage.mockResolvedValue({ remaining: 0, daily_limit: 5 })
  const wrapper = await mountWithRouter(VipView, '/vip')
  const row = wrapper.findAll('.benefit-row').find((item) => item.text().includes('AI 问答'))
  expect(row.text()).not.toMatch(/不限量|无限|每天少量次数/)
  expect(row.text()).toContain('AI 页面')
  expect(row.text()).toContain('可用模型和额度')
  expect(row.find('.benefit-check').exists()).toBe(false)
  expect(wrapper.text()).toContain('VIP 专属标识')
  expect(aiApi.chatStream).not.toHaveBeenCalled()
  wrapper.unmount()
})

it('历史永久 VIP 不再暴露 P5 内部转期话术', async () => {
  vipApi.status.mockResolvedValue({
    is_vip: true,
    vip_until: null,
    vip_permanent: true,
    legacy_permanent: true,
    needs_confirmation: true,
    legacy_note:
      '历史永久 VIP（P5 前发放），待管理员确认并按月/季/年转为有到期时间的 VIP；新发永久已停售。',
    days_left: null,
  })
  const wrapper = await mountWithRouter(VipView, '/vip')
  await flushPromises()
  expect(wrapper.text()).toContain('历史永久')
  expect(wrapper.text()).not.toContain('P5')
  expect(wrapper.text()).not.toContain('待管理员确认')
  expect(wrapper.text()).not.toContain('永久VIP')
  expect(wrapper.text()).not.toContain('永久有效')
  wrapper.unmount()
})

it('免费额度未用完时 AI 页不拦对话，并显示今日已用/剩余', async () => {
  useSubjectsStore().list = []
  const wrapper = await mountWithRouter(AiView, '/ai')
  await flushPromises()
  expect(wrapper.text()).not.toContain('今日免费次数已用完')
  expect(wrapper.text()).toContain('今日已用 3 次 · 剩余 2 次')
  expect(wrapper.find('.composer textarea').exists()).toBe(true)
  wrapper.unmount()
})

it('免费额度用完时 AI 页明确提示开通 VIP，不静默扣费', async () => {
  aiApi.enabled.mockResolvedValue({
    enabled: true,
    access: false,
    free_remaining: 0,
    free_daily_limit: 5,
    vision: true,
    tools: false,
    search: false,
    model_vision: false,
    model_tools: false,
  })
  aiApi.usage.mockResolvedValue({
    requests: 5,
    remaining: 0,
    daily_limit: 5,
    vip_unlimited: false,
    quota_kind: 'free',
  })
  const wrapper = await mountWithRouter(AiView, '/ai')
  await flushPromises()
  expect(wrapper.text()).toContain('今日免费次数已用完')
  expect(wrapper.text()).toContain('不会自动扣费')
  wrapper.unmount()
})

it('精品资料详情页显示精品标记与付费提示，不直接给完整链接', async () => {
  const wrapper = await mountWithRouter(ResourceDetailView, '/resources/5')
  await flushPromises()
  expect(wrapper.text()).toContain('精品')
  expect(wrapper.text()).toContain('精品资料：完整链接与提取码需 VIP')
  expect(wrapper.text()).not.toContain('abc123')
  wrapper.unmount()
})
