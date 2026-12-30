// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi } from 'vitest'
import { askConfirm } from '../src/composables/useConfirm'
import Notices from '../src/views/AdminNoticesView.vue'
import Marketing from '../src/views/AdminMarketingView.vue'
import { adminNoticeApi as n, adminMarketingApi as m, attachmentApi } from '../src/api'
vi.mock('../src/api', () => ({
  adminNoticeApi: { list: vi.fn(), create: vi.fn(), publish: vi.fn() },
  adminMarketingApi: {
    campaigns: vi.fn(),
    claims: vi.fn(),
    coupons: vi.fn(),
    revokeCoupon: vi.fn(),
    patchCampaign: vi.fn(),
    setStatus: vi.fn(),
  },
  attachmentApi: { uploadImage: vi.fn(), viewUrl: vi.fn() },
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

it('旧折扣活动和待审快照缺少比例时给出原因，保留编辑和驳回入口', async () => {
  const reward = { kind: 'discount', days: 1, units: 1 }
  const issue = '折扣券配置不完整或无效'
  const legacy = { ...item, reward_type: 'coupon', reward_value: reward, reward_issue: issue }
  m.campaigns.mockResolvedValue([
    { ...legacy, id: 8, status: 'draft' },
    { ...legacy, id: 9, status: 'paused' },
    { ...legacy, id: 10, status: 'published' },
  ])
  m.claims.mockResolvedValue([
    {
      claim_no: 'legacy',
      status: 'pending',
      campaign_id: 10,
      user_id: 21,
      reward_snapshot: { type: 'coupon', value: reward },
      reward_issue: issue,
    },
  ])
  m.coupons.mockResolvedValue([])
  const w = mount(Marketing)
  await flushPromises()
  expect(w.text()).not.toContain('undefined%')
  for (const card of w.findAll('.campaign')) expect(card.text()).toContain('折扣券')
  const disabled = (label) => w.findAll('button').find((b) => b.text() === label).element.disabled
  for (const label of ['发布', '恢复', '通过']) expect(disabled(label)).toBe(true)
  for (const label of ['编辑', '暂停', '驳回']) expect(disabled(label)).toBe(false)
  await click(w, '编辑')
  expect(w.vm.form.discount_percent).toBe('')
  w.unmount()
})

it('撤销前核对券码和实际归属，取消时不改变历史券', async () => {
  m.campaigns.mockResolvedValue([])
  m.claims.mockResolvedValue([])
  m.coupons.mockResolvedValue([
    {
      id: 91,
      code: 'OLD234',
      kind: 'discount',
      user_id: 21,
      status: 'unavailable',
      unavailable_reason: '请核对原活动和领取记录',
    },
    { id: 92, code: 'FREE', user_id: null, status: 'used' },
    { id: 93, code: 'UNKNOWN', status: 'used' },
  ])
  const w = mount(Marketing)
  await flushPromises()
  for (const label of ['用户 #21', '未绑定', '归属未知', '待处理', '请核对原活动和领取记录'])
    expect(w.text()).toContain(label)
  askConfirm.mockResolvedValueOnce(false)
  await click(w, '撤销')
  expect(askConfirm).toHaveBeenLastCalledWith(
    expect.stringMatching(/OLD234.*用户 #21.*无法恢复/),
    expect.objectContaining({ danger: true }),
  )
  expect(m.revokeCoupon).not.toHaveBeenCalled()
  await click(w, '撤销')
  expect(m.revokeCoupon).toHaveBeenCalledExactlyOnceWith(91)
  w.unmount()
})

async function legacyCampaign() {
  m.campaigns.mockResolvedValue([{ ...item, unavailable_images: ['cover_key'], cover_key: '' }])
  m.claims.mockResolvedValue([])
  m.coupons.mockResolvedValue([])
  const wrapper = mount(Marketing)
  await flushPromises()
  expect(wrapper.text()).toContain('封面不可用')
  await click(wrapper, '编辑')
  return wrapper
}

it('编辑其他字段时保留不可见的原附件，只有明确清空才解除引用', async () => {
  const w = await legacyCampaign()
  await click(w, '保存活动')
  expect(m.patchCampaign.mock.lastCall[1]).not.toHaveProperty('cover_key')
  await click(w, '编辑')
  await click(w, '清空封面')
  await click(w, '保存活动')
  expect(m.patchCampaign.mock.lastCall[1].cover_key).toBe('')
  w.unmount()
})

it('放弃上传后重新进入编辑，旧回执不能修改当前活动', async () => {
  const w = await legacyCampaign()
  let finish
  attachmentApi.uploadImage.mockReturnValueOnce(
    new Promise((resolve) => {
      finish = resolve
    }),
  )
  const input = w.get('input[aria-label="上传封面"]')
  const file = new File(['a'], 'a.jpg', { type: 'image/jpeg' })
  Object.defineProperty(input.element, 'files', { value: [file] })
  await input.trigger('change')
  expect(attachmentApi.uploadImage).toHaveBeenCalledWith(file, 'ops')
  expect(w.get('.drawer-actions .primary').element.disabled).toBe(true)
  await click(w, '取消')
  await click(w, '编辑')
  finish({ key: 'ops/1/' + 'a'.repeat(32) + '.jpg' })
  await flushPromises()
  await click(w, '保存活动')
  expect(m.patchCampaign.mock.lastCall[1]).not.toHaveProperty('cover_key')
  w.unmount()
})
