// @vitest-environment happy-dom
// W3 后台 CRUD 产品化：邮件任务 / 资料审核 / 设置日志 / 科目管理 / 后台删除确认。
import { mount, flushPromises } from '@vue/test-utils'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import EmailJobsView from '../src/views/EmailJobsView.vue'
import ResourceReviewView from '../src/views/ResourceReviewView.vue'
import AdminOperationsView from '../src/views/AdminOperationsView.vue'
import SubjectManageView from '../src/views/SubjectManageView.vue'
import AdminView from '../src/views/AdminView.vue'
import { adminApi } from '../src/api'
import { useSubjectsStore } from '../src/stores/subjects'
import { useLearningSettingsStore } from '../src/stores/learningSettings'

const toast = vi.hoisted(() => vi.fn())
const askConfirm = vi.hoisted(() => vi.fn())
const askInput = vi.hoisted(() => vi.fn())
vi.mock('vue-router', () => ({
  useRouter: () => ({ back: vi.fn(), push: vi.fn(), replace: vi.fn() }),
}))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast }) }))
vi.mock('../src/composables/useConfirm', () => ({ askConfirm, askInput }))
vi.mock('../src/api', () => ({
  adminApi: {
    overview: vi.fn(),
    members: vi.fn(),
    updateMember: vi.fn(),
    invites: vi.fn(),
    announcements: vi.fn(),
    deleteInvite: vi.fn(),
    deleteAnnouncement: vi.fn(),
    emailJobs: vi.fn(),
    retryEmail: vi.fn(),
    resourceQueue: vi.fn(),
    reviewResource: vi.fn(),
    config: vi.fn(),
    auditLogs: vi.fn(),
    diagnostics: vi.fn(),
    updateConfig: vi.fn(),
    batchInvites: vi.fn(),
  },
  resourceApi: { remove: vi.fn() },
  inspirationApi: {},
}))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ isAdmin: true }) }))

let wrapper
afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.clearAllMocks()
})

describe('邮件任务：胶囊筛选 + 状态徽章', () => {
  const rows = [
    {
      id: 1,
      subject: '复盘提醒',
      recipient: 'a@example.com',
      status: 'failed',
      attempts: 3,
      last_error: 'SMTP 超时',
    },
    {
      id: 2,
      subject: '欢迎加入',
      recipient: 'b@example.com',
      status: 'sent',
      attempts: 1,
      last_error: null,
    },
  ]
  beforeEach(() => {
    adminApi.emailJobs.mockResolvedValue(rows)
  })

  it('七个胶囊替代下拉框，点“发送失败”只查该状态', async () => {
    wrapper = mount(EmailJobsView)
    await flushPromises()
    expect(wrapper.find('select').exists()).toBe(false)
    const pills = wrapper.findAll('.pill')
    expect(pills).toHaveLength(7)
    expect(pills.map((p) => p.text())).toEqual([
      '全部状态',
      '等待发送',
      '发送中',
      '已发送',
      '等待重试',
      '发送失败',
      '已取消',
    ])
    expect(pills[0].classes()).toContain('active')
    await pills[5].trigger('click')
    expect(adminApi.emailJobs).toHaveBeenLastCalledWith('failed')
    expect(pills[5].classes()).toContain('active')
  })

  it('每行有状态徽章，错误文案标红，失败行可重发', async () => {
    wrapper = mount(EmailJobsView)
    await flushPromises()
    const first = wrapper.findAll('.email-row')[0]
    expect(first.find('.tag.st-failed').text()).toBe('发送失败')
    expect(first.find('.err').text()).toBe('SMTP 超时')
    expect(first.findAll('button').some((b) => b.text() === '重新发送')).toBe(true)
    expect(wrapper.findAll('.email-row')[1].find('.tag.st-sent').text()).toBe('已发送')
  })

  it('刷新改图标按钮，空态有引导文案', async () => {
    wrapper = mount(EmailJobsView)
    await flushPromises()
    const calls = adminApi.emailJobs.mock.calls.length
    await wrapper.get('button[aria-label="刷新"]').trigger('click')
    expect(adminApi.emailJobs.mock.calls.length).toBe(calls + 1)
    adminApi.emailJobs.mockResolvedValue([])
    wrapper.unmount()
    wrapper = mount(EmailJobsView)
    await flushPromises()
    expect(wrapper.get('.empty').text()).toContain('还没有邮件任务，有通知要发时会出现在这里')
  })
})

describe('资料审核：胶囊筛选 + 审核卡片', () => {
  const row = {
    id: 4,
    title: '待审资料',
    url: 'https://example.com/share',
    review_status: 'pending',
    revision: 2,
    user_id: 9,
    category: '数学',
    intro: '高数笔记',
    code: '1234',
    has_published_version: true,
  }
  beforeEach(() => {
    adminApi.resourceQueue.mockResolvedValue({ items: [row], next: null })
  })

  it('四个胶囊替代下拉框，点“已通过”只查该队列', async () => {
    wrapper = mount(ResourceReviewView)
    await flushPromises()
    expect(wrapper.find('select').exists()).toBe(false)
    const pills = wrapper.findAll('.pill')
    expect(pills.map((p) => p.text())).toEqual(['待审核', '已通过', '已驳回', '全部'])
    await pills[1].trigger('click')
    expect(adminApi.resourceQueue).toHaveBeenLastCalledWith('approved', 0)
  })

  it('审核卡片有状态徽章与分类 chip，通过/驳回并排', async () => {
    wrapper = mount(ResourceReviewView)
    await flushPromises()
    const card = wrapper.get('.review-card')
    expect(card.find('.tag.st-pending').text()).toBe('待审核')
    expect(card.find('.cat-chip').text()).toBe('数学')
    expect(card.text()).toContain('有已公开版本')
    const actions = card.get('.review-actions').findAll('button')
    expect(actions.map((b) => b.text())).toEqual(['驳回', '通过并公开'])
  })

  it('空队列显示新空态文案', async () => {
    adminApi.resourceQueue.mockResolvedValue({ items: [], next: null })
    wrapper = mount(ResourceReviewView)
    await flushPromises()
    expect(wrapper.get('.empty').text()).toContain('这个队列是空的，没有等着审核的资料')
  })
})

describe('设置、日志与运行状态：开关 / 步进器 / 徽章 / 日志卡片', () => {
  function mockOps(logs) {
    adminApi.config.mockResolvedValue({
      values: {
        site_name: '研时',
        exam_year: 2027,
        exam_date: '2027-12-25',
        registration_open: true,
      },
      auth_password_only: true,
      revision: 3,
    })
    adminApi.auditLogs.mockResolvedValue(
      logs ?? [
        {
          id: 1,
          created_at: '2026-11-30 10:00',
          actor_id: 2,
          user_id: 3,
          action: 'member.create',
          detail: '新建成员',
        },
      ],
    )
    adminApi.diagnostics.mockResolvedValue({
      database_ready: true,
      image_storage: '本地存储',
      smtp_configured: false,
      qiniu_configured: true,
      account_max_users: 100,
      auth_channels: ['账号密码'],
    })
    adminApi.updateConfig.mockResolvedValue({ revision: 4 })
  }
  beforeEach(() => mockOps())

  it('开放注册是开关，内测模式下禁用；初试日期有中文提示', async () => {
    wrapper = mount(AdminOperationsView)
    await flushPromises()
    const sw = wrapper.get('[role="switch"]')
    expect(sw.attributes('disabled')).toBeDefined()
    expect(sw.attributes('aria-checked')).toBe('false')
    expect(wrapper.text()).toContain('内测仅账号密码')
    expect(wrapper.get('.date-hint').text()).toContain('12月25日')
  })

  it('年份步进器 ±1，保存时把新年份发给接口', async () => {
    wrapper = mount(AdminOperationsView)
    await flushPromises()
    const stepper = wrapper.findAll('.stepper')[0]
    await stepper.find('button[aria-label="加一年"]').trigger('click')
    expect(stepper.find('.tnum').text()).toBe('2028')
    await stepper.find('button[aria-label="减一年"]').trigger('click')
    await stepper.find('button[aria-label="加一年"]').trigger('click')
    await wrapper
      .findAll('button')
      .find((b) => b.text() === '保存配置')
      .trigger('click')
    await flushPromises()
    expect(adminApi.updateConfig).toHaveBeenCalledWith(
      expect.objectContaining({ exam_year: 2028, expected_revision: 3 }),
    )
  })

  it('批量邀请码三个步进器都按上下限夹取', async () => {
    wrapper = mount(AdminOperationsView)
    await flushPromises()
    const steppers = wrapper.findAll('.stepper')
    const count = steppers[1],
      expires = steppers[2],
      vip = steppers[3]
    const dec = (s) => s.findAll('button')[0]
    const inc = (s) => s.findAll('button')[1]
    for (let i = 0; i < 6; i++) await dec(count).trigger('click')
    expect(count.find('.tnum').text()).toBe('1')
    await inc(count).trigger('click')
    expect(count.find('.tnum').text()).toBe('2')
    for (let i = 0; i < 8; i++) await dec(expires).trigger('click')
    expect(expires.find('.tnum').text()).toBe('1 天')
    for (let i = 0; i < 31; i++) await dec(vip).trigger('click')
    expect(vip.find('.tnum').text()).toBe('0 天')
    expect(wrapper.text()).toContain('还没生成过邀请码')
  })

  it('运行诊断是徽章行，操作日志是卡片行', async () => {
    wrapper = mount(AdminOperationsView)
    await flushPromises()
    const diags = wrapper.findAll('.diag-row')
    expect(diags[0].text()).toContain('就绪')
    expect(diags[0].find('.tag.ok').exists()).toBe(true)
    expect(diags[2].text()).toContain('未配置')
    expect(diags[2].find('.tag.bad').exists()).toBe(true)
    expect(diags[3].text()).toContain('已配置')
    const log = wrapper.get('.log-row')
    expect(log.text()).toContain('member.create')
    expect(log.text()).toContain('新建成员')
  })

  it('无日志时显示空态', async () => {
    mockOps([])
    wrapper = mount(AdminOperationsView)
    await flushPromises()
    const empties = wrapper.findAll('.empty').map((e) => e.text())
    expect(empties).toContain('还没有操作日志，管理员的操作会记在这里')
  })
})

describe('科目管理：内置标签与归档确认', () => {
  async function mountSubjects() {
    await useLearningSettingsStore().load()
    const subjects = useSubjectsStore()
    subjects.list = [
      {
        id: 's1',
        name: '数学',
        color: '#6366f1',
        icon: 'BookOpen',
        order: 0,
        builtin: 1,
        archived: 0,
      },
      {
        id: 's2',
        name: '英语',
        color: '#10b981',
        icon: 'BookOpen',
        order: 1,
        builtin: 0,
        archived: 0,
      },
      {
        id: 's3',
        name: '物理',
        color: '#f59e0b',
        icon: 'BookOpen',
        order: 2,
        builtin: 0,
        archived: 1,
      },
    ]
    subjects.loaded = true
    wrapper = mount(SubjectManageView, { global: { stubs: { MajorTrackSelect: true } } })
    await flushPromises()
    return subjects
  }

  it('科目行标内置/自定义，已归档行说明历史统计仍保留', async () => {
    await mountSubjects()
    const tags = wrapper.findAll('.subj-tag').map((t) => t.text())
    expect(tags).toContain('内置')
    expect(tags).toContain('自定义')
    expect(tags).toContain('已归档，历史统计仍保留')
  })

  it('归档先确认：取消不归档，确认才归档；恢复不弹确认', async () => {
    const subjects = await mountSubjects()
    const setArchived = vi.spyOn(subjects, 'setArchived').mockResolvedValue()
    askConfirm.mockResolvedValue(false)
    await wrapper.findAll('button[aria-label="归档科目"]')[0].trigger('click')
    expect(askConfirm).toHaveBeenCalledWith(
      expect.stringContaining('归档「数学」'),
      expect.objectContaining({ confirmLabel: '归档' }),
    )
    expect(setArchived).not.toHaveBeenCalled()
    askConfirm.mockResolvedValue(true)
    await wrapper.findAll('button[aria-label="归档科目"]')[0].trigger('click')
    await flushPromises()
    expect(setArchived).toHaveBeenCalledWith('s1', 1)
    askConfirm.mockClear()
    await wrapper.get('button[aria-label="恢复科目"]').trigger('click')
    await flushPromises()
    expect(askConfirm).not.toHaveBeenCalled()
    expect(setArchived).toHaveBeenCalledWith('s3', 0)
  })
})

describe('后台删除操作：邀请码与公告先二次确认', () => {
  beforeEach(() => {
    adminApi.overview.mockResolvedValue({ member_count: 1 })
    adminApi.members.mockResolvedValue([
      { id: 1, nickname: '成员1', email: 'm1@example.com', role: 'admin', status: 'active' },
    ])
    adminApi.invites.mockResolvedValue([
      { id: 1, code: 'ABC123', is_used: false, remark: '', vip_days: 0 },
    ])
    adminApi.announcements.mockResolvedValue([
      {
        id: 7,
        content: '停课通知',
        revision: 1,
        is_active: true,
        created_at: '2026-11-30T10:00:00',
      },
    ])
    adminApi.deleteInvite.mockResolvedValue({})
    adminApi.deleteAnnouncement.mockResolvedValue({})
  })
  function mountAdmin() {
    wrapper = mount(AdminView, {
      global: { stubs: { RouterLink: true, BlobImage: true, CopyFallback: true } },
    })
    return flushPromises()
  }

  it('删邀请码先确认：取消不删，确认才删', async () => {
    await mountAdmin()
    askConfirm.mockResolvedValue(false)
    await wrapper.get('.invite-row .mini.danger').trigger('click')
    expect(askConfirm).toHaveBeenCalledWith(
      expect.stringContaining('ABC123'),
      expect.objectContaining({ danger: true, confirmLabel: '删除' }),
    )
    expect(adminApi.deleteInvite).not.toHaveBeenCalled()
    askConfirm.mockResolvedValue(true)
    await wrapper.get('.invite-row .mini.danger').trigger('click')
    await flushPromises()
    expect(adminApi.deleteInvite).toHaveBeenCalledWith(1)
  })

  it('删公告先确认：取消不删，确认才删', async () => {
    await mountAdmin()
    await wrapper.findAll('.tabs button')[4].trigger('click')
    askConfirm.mockResolvedValue(false)
    await wrapper.get('.ann-row .mini.danger').trigger('click')
    expect(askConfirm).toHaveBeenCalledWith(
      expect.stringContaining('删除这条公告'),
      expect.objectContaining({ danger: true }),
    )
    expect(adminApi.deleteAnnouncement).not.toHaveBeenCalled()
    askConfirm.mockResolvedValue(true)
    await wrapper.get('.ann-row .mini.danger').trigger('click')
    await flushPromises()
    expect(adminApi.deleteAnnouncement).toHaveBeenCalledWith(7)
  })

  it('封禁及恢复标明目标与后果；取消不写，原因沿用已有备注字段', async () => {
    adminApi.members.mockResolvedValue([
      { id: 8, nickname: '合成成员', role: 'member', status: 'active' },
    ])
    await mountAdmin()
    await wrapper.findAll('.tabs button')[1].trigger('click')
    askInput.mockResolvedValueOnce(null)
    const ban = wrapper.get('[title="封禁成员账号"]')
    await ban.trigger('click')
    await flushPromises()
    expect(adminApi.updateMember).not.toHaveBeenCalled()
    expect(askInput).toHaveBeenCalledWith(
      expect.stringContaining('成员 #8'),
      expect.objectContaining({ danger: true, confirmLabel: '确认封禁' }),
    )
    askInput.mockResolvedValueOnce('合成记录')
    adminApi.updateMember.mockResolvedValueOnce({ status: 'banned' })
    await ban.trigger('click')
    await flushPromises()
    expect(adminApi.updateMember).toHaveBeenCalledWith(8, { status: 'banned', note: '合成记录' })
    askInput.mockResolvedValueOnce('')
    adminApi.updateMember.mockResolvedValueOnce({ status: 'active' })
    await wrapper.get('[title="恢复成员账号"]').trigger('click')
    await flushPromises()
    expect(adminApi.updateMember).toHaveBeenLastCalledWith(8, { status: 'active' })
  })

  it('成员为空时显示引导空态', async () => {
    adminApi.members.mockResolvedValue([])
    await mountAdmin()
    await wrapper.findAll('.tabs button')[1].trigger('click')
    expect(wrapper.findAll('.member-row')).toHaveLength(0)
    expect(wrapper.get('.empty').text()).toContain('还没有成员，先生成邀请码发给研友吧')
  })
})
