// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi } from 'vitest'
import { askConfirm } from '../src/composables/useConfirm'
import Notices from '../src/views/AdminNoticesView.vue'
import Marketing from '../src/views/AdminMarketingView.vue'
import { adminNoticeApi as n, adminMarketingApi as m } from '../src/api'
vi.mock('../src/api', () => ({
  adminNoticeApi: { list: vi.fn(), create: vi.fn(), publish: vi.fn() },
  adminMarketingApi: {
    campaigns: vi.fn(),
    claims: vi.fn(),
    coupons: vi.fn(),
    patchCampaign: vi.fn(),
    setStatus: vi.fn(),
  },
  attachmentApi: {},
}))
vi.mock('../src/composables/useConfirm', () => ({
  askConfirm: vi.fn(async () => true),
  askInput: vi.fn(),
}))
vi.mock('vue-router', () => ({ useRouter: () => ({}) }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
const item = {
  id: 7,
  version: 3,
  status: 'published',
  title: '开学活动',
  content: '详情',
  starts_at: '2099-01-02T00:00:00Z',
  inbox_state: 'pending',
  placements: ['home'],
  audience: 'all',
  kind: 'system',
  content_format: 'plain',
  link: '/messages',
  button_label: '查看',
  code: 'new_school',
  activity_type: 'token_gift',
  reward_type: 'token_units',
  reward_value: { units: 10 },
  cta_label: '领取',
  cta_url: '/activities',
}
async function click(w, label) {
  await w
    .findAll('button')
    .find((b) => b.text().trim() === label)
    .trigger('click')
  await flushPromises()
}
it('复用公告重置时段和投递选择，保留原文', async () => {
  n.list.mockResolvedValue([item])
  const w = mount(Notices)
  await flushPromises()
  expect(w.text()).toContain('已预约站内信')
  await click(w, '复制为草稿')
  await click(w, '保存草稿')
  const data = n.create.mock.calls[0][0]
  expect(data).toMatchObject({
    title: '开学活动',
    content: '详情',
    starts_at: null,
    send_inbox: false,
  })
  expect(data.expected_version).toBeUndefined()
  w.unmount()
})
it('编辑活动不提交固定字段，校验版本并支持清空预约', async () => {
  m.campaigns.mockResolvedValue([item])
  m.claims.mockResolvedValue([])
  m.coupons.mockResolvedValue([])
  const w = mount(Marketing)
  await flushPromises()
  await click(w, '编辑')
  await w.get('input[type=datetime-local]').setValue('')
  await click(w, '保存活动')
  expect(askConfirm).toHaveBeenCalledWith(expect.stringContaining('立即生效'), expect.anything())
  const data = m.patchCampaign.mock.calls[0][1]
  expect(data).toMatchObject({ expected_version: 3, starts_at: null, send_inbox: true })
  expect(data).not.toHaveProperty('activity_type')
  expect(data).not.toHaveProperty('code')
  w.unmount()
})
it('发布前确认范围，取消不发送，确认后绑定当前草稿版本', async () => {
  n.list.mockResolvedValue([{ ...item, status: 'draft', send_inbox: true }])
  n.publish.mockResolvedValue({ ...item, status: 'published' })
  const w = mount(Notices)
  await flushPromises()
  askConfirm.mockResolvedValueOnce(false)
  await click(w, '发布')
  expect(n.publish).not.toHaveBeenCalled()
  expect(askConfirm).toHaveBeenLastCalledWith(
    expect.stringMatching(/全体用户.*首页.*站内信/),
    expect.anything(),
  )
  await click(w, '发布')
  expect(n.publish).toHaveBeenCalledWith(7, 3)
  w.unmount()
})

it('在活动编辑区和发布确认中区分直接赠额与额度券的有效期', async () => {
  const ticket = {
    ...item,
    status: 'draft',
    reward_type: 'coupon',
    reward_value: { kind: 'token_units', units: 20 },
    reward_valid_days: 3,
  }
  m.campaigns.mockResolvedValue([ticket])
  m.claims.mockResolvedValue([])
  m.coupons.mockResolvedValue([])
  const w = mount(Marketing)
  await flushPromises()
  askConfirm.mockResolvedValueOnce(false)
  await click(w, '发布')
  expect(askConfirm).toHaveBeenLastCalledWith(
    expect.stringContaining('3 天内兑换，兑换后额度有效 30 天'),
    expect.anything(),
  )
  expect(m.setStatus).not.toHaveBeenCalled()
  await click(w, '编辑')
  expect(w.text()).toContain('兑换期限（天）')
  w.vm.form.reward_type = 'token_units'
  w.vm.form.reward_valid_days = 0
  await flushPromises()
  expect(w.text()).toContain('额度有效期（天）')
  expect(w.text()).toContain('额度自发放起有效 30 天')
  w.unmount()
})
