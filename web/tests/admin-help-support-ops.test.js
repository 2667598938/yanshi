// @vitest-environment happy-dom
// 后台帮助/客服运营增强：批量反馈、绩效报表、低分回访。
import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import AdminHelpView from '../src/views/AdminHelpView.vue'
import AdminSupportView from '../src/views/AdminSupportView.vue'
import { adminHelpApi, adminSupportApi } from '../src/api'

const toast = vi.hoisted(() => vi.fn())
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  useRoute: () => ({ query: {} }),
}))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast }) }))
vi.mock('../src/api', () => ({
  adminHelpApi: {
    summary: vi.fn(),
    categories: vi.fn(),
    articles: vi.fn(),
    feedback: vi.fn(),
    bulkFeedback: vi.fn(),
    exportFeedback: vi.fn(),
    feedbackHistory: vi.fn(),
    article: vi.fn(),
    createArticle: vi.fn(),
    patchArticle: vi.fn(),
    publish: vi.fn(),
    unpublish: vi.fn(),
    revisions: vi.fn(),
    restoreRevision: vi.fn(),
    createCategory: vi.fn(),
    patchCategory: vi.fn(),
  },
  attachmentApi: { uploadImage: vi.fn() },
  adminSupportApi: {
    list: vi.fn(),
    agents: vi.fn(),
    report: vi.fn(),
    get: vi.fn(),
    update: vi.fn(),
    reply: vi.fn(),
    followUp: vi.fn(),
    shiftCurrent: vi.fn(),
    clockIn: vi.fn(),
    clockOut: vi.fn(),
  },
}))

let wrapper
afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.clearAllMocks()
})

const feedbackRow = {
  id: 9,
  article_title: '人工订单怎么付',
  article_slug: 'manual-order-pay',
  user_nickname: '研友甲',
  helpful: false,
  comment: '还是没看懂',
  status: 'open',
  admin_note: '',
  handled_by_nickname: '',
  handled_at: null,
  created_at: '2026-12-09T10:00:00',
}
const ticket = {
  ticket_no: 'T-1',
  subject: '支付没到账',
  category: 'payment',
  description: '付了没反应',
  status: 'resolved',
  priority: 'high',
  assignee: '客服甲',
  assignee_id: 1,
  assignment_source: 'auto',
  rating: 2,
  rating_comment: '没解决',
  rated_at: '2026-12-09T10:10:00',
  follow_up_status: 'pending',
  follow_up_note: '',
  followed_up_at: null,
  created_at: '2026-12-09T09:00:00',
  messages: [],
}

beforeEach(() => {
  adminHelpApi.summary.mockResolvedValue({ feedback_open: 1 })
  adminHelpApi.categories.mockResolvedValue([])
  adminHelpApi.articles.mockResolvedValue([])
  adminHelpApi.feedback.mockResolvedValue({ items: [feedbackRow], total: 1 })
  adminHelpApi.bulkFeedback.mockResolvedValue({ updated: 1 })
  adminSupportApi.list.mockResolvedValue([ticket])
  adminSupportApi.agents.mockResolvedValue([{ id: 1, nickname: '客服甲', email: 'a@test.com' }])
  adminSupportApi.report.mockResolvedValue({
    note: '按公开回复统计',
    agents: [
      {
        agent_id: 1,
        agent_nickname: '客服甲',
        assigned: 2,
        open: 1,
        resolved: 1,
        first_response_avg_minutes: 12.5,
        resolution_avg_minutes: 60,
        rating_avg: 2,
        rating_count: 1,
        low_ratings: 1,
        public_messages: 3,
        active_days: 1,
      },
    ],
  })
  adminSupportApi.get.mockResolvedValue(ticket)
  adminSupportApi.followUp.mockResolvedValue({ ...ticket, follow_up_status: 'done' })
  adminSupportApi.shiftCurrent.mockResolvedValue(null)
  adminSupportApi.clockIn.mockResolvedValue({ open: true, minutes: 0 })
  adminSupportApi.clockOut.mockResolvedValue({ open: false, minutes: 60 })
})

describe('后台帮助运营增强', () => {
  it('刷新后台列表不卸载已打开工单的状态控件', async () => {
    wrapper = mount(AdminSupportView, { attachTo: document.body })
    await flushPromises()
    await wrapper.get('.ticket-row').trigger('click')
    await flushPromises()
    const status = wrapper.get('.controls select').element
    status.focus()
    let resolveList
    adminSupportApi.list.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveList = resolve
        }),
    )
    adminSupportApi.update.mockResolvedValueOnce({ ...ticket, status: 'closed' })
    await wrapper.get('.controls select').setValue('closed')
    await flushPromises()
    try {
      expect(wrapper.get('.controls select').element).toBe(status)
      expect(document.activeElement).toBe(status)
    } finally {
      resolveList([ticket])
      await flushPromises()
    }
  })

  it('勾选反馈后可批量处置', async () => {
    wrapper = mount(AdminHelpView)
    await flushPromises()
    await wrapper
      .findAll('button')
      .find((row) => row.text().includes('反馈'))
      .trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('还是没看懂')
    await wrapper.find('.feedback-check input').setValue(true)
    expect(wrapper.vm.selectedFeedback).toEqual([9])
    const bulk = wrapper.findAll('button').find((row) => row.text() === '批量处置')
    expect(bulk.exists()).toBe(true)
    await bulk.trigger('click')
    await flushPromises()
    expect(adminHelpApi.bulkFeedback).toHaveBeenCalledWith({
      ids: [9],
      status: 'handled',
      note: '',
    })
  })
})

describe('后台客服运营增强', () => {
  it('上下班打卡按钮调用打卡接口', async () => {
    wrapper = mount(AdminSupportView)
    await flushPromises()
    const shiftButton = wrapper.find('.shift-btn')
    expect(shiftButton.text()).toContain('上班打卡')
    await shiftButton.trigger('click')
    await flushPromises()
    expect(adminSupportApi.clockIn).toHaveBeenCalled()
  })

  it('报表展示个人工作量，低分详情可记录回访', async () => {
    wrapper = mount(AdminSupportView)
    await flushPromises()
    await wrapper
      .findAll('button')
      .find((row) => row.text().includes('绩效报表'))
      .trigger('click')
    await flushPromises()
    expect(adminSupportApi.report).toHaveBeenCalledWith(30)
    expect(wrapper.text()).toContain('客服甲')
    expect(wrapper.text()).toContain('12.5 分')

    await wrapper.find('.ticket-row').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('低分评价待回访')
    await wrapper.find('.follow-up input').setValue('已电话回访')
    await wrapper.find('.follow-up button').trigger('click')
    await flushPromises()
    expect(adminSupportApi.followUp).toHaveBeenCalledWith('T-1', 'done', '已电话回访')
  })
})
it('仅自己的工单草稿：切到另一单不带正文、附件、内部标记或回访说明', async () => {
  const a = { ...ticket, status: 'processing' },
    b = { ...a, ticket_no: 'T-2', subject: '乙单' }
  adminSupportApi.list.mockResolvedValue([a, b])
  adminSupportApi.get.mockImplementation(async (no) => (no === 'T-2' ? b : a))
  wrapper = mount(AdminSupportView)
  await flushPromises()
  await wrapper.findAll('.ticket-row')[0].trigger('click')
  await flushPromises()
  await wrapper.get('.reply textarea').setValue('甲单草稿')
  await wrapper.get('.check input').setValue(true)
  await wrapper.get('.follow-up input').setValue('甲回访')
  wrapper
    .getComponent({ name: 'ProofAttachmentUploader' })
    .vm.$emit('update:modelValue', ['synthetic-A'])
  await wrapper.get('.link').trigger('click')
  await wrapper.findAll('.ticket-row')[1].trigger('click')
  await flushPromises()
  expect(wrapper.get('.reply textarea').element.value).toBe('')
  expect(wrapper.get('.check input').element.checked).toBe(false)
  expect(wrapper.get('.follow-up input').element.value).toBe('')
  expect(wrapper.getComponent({ name: 'ProofAttachmentUploader' }).props('modelValue')).toEqual([])
  await wrapper.get('.link').trigger('click')
  await wrapper.findAll('.ticket-row')[0].trigger('click')
  await flushPromises()
  expect(wrapper.get('.reply textarea').element.value).toBe('甲单草稿')
  expect(wrapper.get('.check input').element.checked).toBe(true)
  expect(wrapper.get('.follow-up input').element.value).toBe('甲回访')
  expect(wrapper.getComponent({ name: 'ProofAttachmentUploader' }).props('modelValue')).toEqual([
    'synthetic-A',
  ])
  expect(adminSupportApi.reply).not.toHaveBeenCalled()
  expect(adminSupportApi.followUp).not.toHaveBeenCalled()
})
it('较迟的A详情不覆盖B草稿', async () => {
  const a = { ...ticket, status: 'processing' },
    b = { ...a, ticket_no: 'T-2', subject: '乙单' }
  let resolve
  adminSupportApi.list.mockResolvedValue([a, b])
  adminSupportApi.get
    .mockImplementationOnce(() => new Promise((r) => (resolve = r)))
    .mockResolvedValueOnce(b)
  wrapper = mount(AdminSupportView)
  await flushPromises()
  await wrapper.findAll('.ticket-row')[0].trigger('click')
  await wrapper.findAll('.ticket-row')[1].trigger('click')
  await flushPromises()
  await wrapper.get('.reply textarea').setValue('乙草稿')
  resolve(a)
  await flushPromises()
  expect(wrapper.text()).toContain('乙单')
  expect(wrapper.get('.reply textarea').element.value).toBe('乙草稿')
})
