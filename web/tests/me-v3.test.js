// W5：星光奖励商店 / 复试与调剂工作台 / 排程模板（http 层全部 mock，不碰后端）。
// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import RewardsView from '../src/features/study/pages/RewardsView.vue'
import AdmissionView from '../src/features/schools/pages/AdmissionView.vue'
import TimeNodesView from '../src/features/study/pages/TimeNodesView.vue'
import { askConfirm } from '../src/shared/composables/useConfirm'

const mocks = vi.hoisted(() => ({ toast: vi.fn(), back: vi.fn(), push: vi.fn() }))
vi.mock('vue-router', () => ({ useRouter: () => ({ back: mocks.back, push: mocks.push }) }))
vi.mock('../src/shared/composables/useToast', () => ({ useToast: () => ({ toast: mocks.toast }) }))
vi.mock('../src/shared/composables/useConfirm', () => ({
  askConfirm: vi.fn(() => Promise.resolve(true)),
}))
const http = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), put: vi.fn(), del: vi.fn() }))
vi.mock('../src/platform/http/client', () => ({ http }))
const nodes = vi.hoisted(() => ({ list: [], load: vi.fn(), save: vi.fn(), remove: vi.fn() }))
vi.mock('../src/features/study/stores/timeNodes', () => ({ useTimeNodesStore: () => nodes }))
vi.mock('../src/features/account/stores/profile', () => ({
  useProfileStore: () => ({ save: vi.fn() }),
}))
vi.mock('../src/features/account/stores/auth', () => ({
  useAuthStore: () => ({ user: { custom_motto: '' } }),
}))

let rewardsFixture
let choicesFixture

const starsFixture = {
  balance: 120,
  rules: { focus: 10, task: 5, checkin: 5, paper: 5, review: 2 },
  events: [{ id: 1, source: 'task', amount: 5, ref: 't-1', created_at: '2026-11-30T10:00:00' }],
}
const redemptionsFixture = [
  {
    id: 9,
    reward_id: 1,
    reward_title: '看一集喜欢的剧',
    cost: 50,
    created_at: '2026-11-30T09:00:00',
  },
]
const templatesFixture = [
  {
    key: 'foundation',
    name: '基础版',
    description: '打地基',
    items: [{ title: '基础阶段启动', offset_days_before_exam: 365 }],
  },
  {
    key: 'intensive',
    name: '强化版',
    description: '提能力',
    items: [{ title: '强化阶段启动', offset_days_before_exam: 180 }],
  },
  {
    key: 'sprint',
    name: '冲刺版',
    description: '收口',
    items: [{ title: '冲刺阶段启动', offset_days_before_exam: 60 }],
  },
]

function mockRewardsApi() {
  http.get.mockImplementation((url) => {
    // 每次返回拷贝：视图会原地改 balance、往兑换记录 unshift，须防止跨测试污染 fixture。
    if (url === '/v3/stars')
      return Promise.resolve({
        ...starsFixture,
        rules: { ...starsFixture.rules },
        events: [...starsFixture.events],
      })
    if (url === '/v3/rewards') return Promise.resolve([...rewardsFixture])
    if (url === '/v3/redemptions') return Promise.resolve([...redemptionsFixture])
    return Promise.reject(new Error(`unexpected GET ${url}`))
  })
  http.post.mockImplementation((url, body) => {
    if (url === '/v3/rewards') {
      const created = { id: 3, user_id: 7, official: false, title: body.title, cost: body.cost }
      rewardsFixture.push(created)
      return Promise.resolve(created)
    }
    return Promise.reject(new Error(`unexpected POST ${url}`))
  })
  http.put.mockImplementation((url, body) => {
    const m = url.match(/^\/v3\/rewards\/(\d+)$/)
    if (m) {
      const row = rewardsFixture.find((r) => r.id === Number(m[1]))
      Object.assign(row, body)
      return Promise.resolve(row)
    }
    return Promise.reject(new Error(`unexpected PUT ${url}`))
  })
  http.del.mockImplementation((url) => {
    const m = url.match(/^\/v3\/rewards\/(\d+)$/)
    if (m) {
      rewardsFixture = rewardsFixture.filter((r) => r.id !== Number(m[1]))
      return Promise.resolve({})
    }
    return Promise.reject(new Error(`unexpected DELETE ${url}`))
  })
}

function resetFixtures() {
  starsFixture.balance = 120
  rewardsFixture = [
    { id: 1, user_id: null, official: true, title: '看一集喜欢的剧', cost: 50 },
    { id: 5, user_id: null, official: true, title: '吃一顿大餐', cost: 300 },
    { id: 2, user_id: 7, official: false, title: '我的奖励', cost: 30 },
  ]
  choicesFixture = [
    {
      id: 1,
      school: '复旦大学',
      major: '计算机技术',
      locked: false,
      locked_at: null,
      created_at: '2026-11-30',
    },
  ]
}

function findButton(wrapper, text) {
  return wrapper.findAll('button').find((b) => b.text().trim() === text)
}

beforeEach(() => {
  vi.clearAllMocks()
  resetFixtures()
  nodes.list = []
})

describe('星光奖励商店', () => {
  it('加载后展示接口返回的真实余额与官方/自定义奖励，不写死演示数', async () => {
    mockRewardsApi()
    const wrapper = mount(RewardsView)
    await flushPromises()
    expect(http.get).toHaveBeenCalledWith('/v3/stars')
    expect(http.get).toHaveBeenCalledWith('/v3/rewards')
    expect(http.get).toHaveBeenCalledWith('/v3/redemptions')
    expect(wrapper.text()).toContain('120')
    expect(wrapper.text()).not.toContain('240')
    expect(wrapper.text()).toContain('看一集喜欢的剧')
    expect(wrapper.text()).toContain('我的奖励')
    expect(wrapper.text()).toContain('完成任务')
    wrapper.unmount()
  })

  it('兑换成功后余额按接口返回值更新并追加兑换记录', async () => {
    mockRewardsApi()
    http.post.mockImplementationOnce((url) => {
      expect(url).toBe('/v3/rewards/1/redeem')
      return Promise.resolve({
        id: 10,
        reward_id: 1,
        reward_title: '看一集喜欢的剧',
        cost: 50,
        balance: 70,
        created_at: '2026-12-01T10:00:00',
      })
    })
    const wrapper = mount(RewardsView)
    await flushPromises()
    const item = wrapper.findAll('.rw-item').find((el) => el.text().includes('看一集喜欢的剧'))
    await item.find('button').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('70')
    expect(mocks.toast).toHaveBeenCalledWith(expect.stringContaining('已兑换'))
    wrapper.unmount()
  })

  it('余额不足时后端 400 只提示不扣款，余额与记录不变', async () => {
    mockRewardsApi()
    const err = new Error('星光不足')
    err.status = 400
    http.post.mockRejectedValueOnce(err)
    const wrapper = mount(RewardsView)
    await flushPromises()
    const item = wrapper.findAll('.rw-item').find((el) => el.text().includes('吃一顿大餐'))
    await item.find('button').trigger('click')
    await flushPromises()
    expect(http.post).toHaveBeenCalledWith('/v3/rewards/5/redeem', {})
    expect(mocks.toast).toHaveBeenCalledWith('星光不足')
    expect(wrapper.text()).toContain('120')
    expect(wrapper.text()).not.toContain('70')
    wrapper.unmount()
  })

  it('自定义奖励可新增', async () => {
    mockRewardsApi()
    const wrapper = mount(RewardsView)
    await flushPromises()
    await findButton(wrapper, '新建奖励').trigger('click')
    await wrapper.find('input[placeholder="如：奖励自己一杯奶茶"]').setValue('周末看场电影')
    await wrapper.find('input[placeholder="如：80"]').setValue(80)
    await findButton(wrapper, '添加奖励').trigger('click')
    await flushPromises()
    expect(http.post).toHaveBeenCalledWith('/v3/rewards', { title: '周末看场电影', cost: 80 })
    expect(wrapper.text()).toContain('周末看场电影')
    wrapper.unmount()
  })

  it('自定义奖励可改可删，官方奖励没有改/删入口', async () => {
    mockRewardsApi()
    const wrapper = mount(RewardsView)
    await flushPromises()
    const custom = wrapper.findAll('.rw-item').find((el) => el.text().includes('我的奖励'))
    await findButton(custom, '改').trigger('click')
    await wrapper.find('input[placeholder="如：奖励自己一杯奶茶"]').setValue('改名后的奖励')
    await findButton(wrapper, '保存修改').trigger('click')
    await flushPromises()
    expect(http.put).toHaveBeenCalledWith('/v3/rewards/2', { title: '改名后的奖励', cost: 30 })
    expect(wrapper.text()).toContain('改名后的奖励')
    const official = wrapper.findAll('.rw-item').find((el) => el.text().includes('看一集喜欢的剧'))
    expect(official.findAll('button').map((b) => b.text().trim())).not.toContain('改')
    expect(official.findAll('button').map((b) => b.text().trim())).not.toContain('删')
    const customAfter = wrapper.findAll('.rw-item').find((el) => el.text().includes('改名后的奖励'))
    await findButton(customAfter, '删').trigger('click')
    await flushPromises()
    expect(askConfirm).toHaveBeenCalled()
    expect(http.del).toHaveBeenCalledWith('/v3/rewards/2')
    wrapper.unmount()
  })
})

describe('复试与调剂工作台', () => {
  function mockAdmissionApi() {
    http.get.mockImplementation((url) => {
      if (url === '/v3/admission/profile') {
        return Promise.resolve({
          initial_total: 380,
          initial_full: 500,
          retest_total: 85,
          retest_full: 100,
          initial_weight: 0.6,
          target_total: 390,
        })
      }
      if (url === '/v3/admission/choices') return Promise.resolve(choicesFixture)
      return Promise.reject(new Error(`unexpected GET ${url}`))
    })
    http.post.mockImplementation((url, body) => {
      if (url === '/v3/admission/calc') {
        return Promise.resolve({
          ...body,
          initial_full: 500,
          retest_full: 100,
          initial_weight: 0.6,
          weighted_percent: 76,
          total: 380,
        })
      }
      const lock = url.match(/^\/v3\/admission\/choices\/(\d+)\/(lock|unlock)$/)
      if (lock) {
        const row = choicesFixture.find((c) => c.id === Number(lock[1]))
        row.locked = lock[2] === 'lock'
        row.locked_at = row.locked ? '2026-12-01T00:00:00' : null
        return Promise.resolve({ ...row })
      }
      if (url === '/v3/admission/choices') {
        const created = {
          id: 2,
          school: body.school,
          major: body.major,
          locked: false,
          locked_at: null,
        }
        choicesFixture.push(created)
        return Promise.resolve(created)
      }
      return Promise.reject(new Error(`unexpected POST ${url}`))
    })
    http.put.mockImplementation((url, body) => {
      if (url === '/v3/admission/profile') return Promise.resolve(body)
      return Promise.reject(new Error(`unexpected PUT ${url}`))
    })
    http.del.mockImplementation(() => Promise.resolve({}))
  }

  it('加权换算提交分数并展示折合综合总分与目标对比', async () => {
    mockAdmissionApi()
    const wrapper = mount(AdmissionView, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    const calcGrid = wrapper.findAll('.ad-form-grid')[0]
    const inputs = calcGrid.findAll('input')
    await inputs[0].setValue(380)
    await inputs[1].setValue(85)
    await findButton(wrapper, '换算综合总分').trigger('click')
    await flushPromises()
    expect(http.post).toHaveBeenCalledWith(
      '/v3/admission/calc',
      expect.objectContaining({ initial_score: 380, retest_score: 85 }),
    )
    expect(wrapper.text()).toContain('折合综合总分')
    expect(wrapper.text()).toContain('380')
    expect(wrapper.text()).toContain('76')
    expect(wrapper.text()).toContain('低于目标 10 分')
    wrapper.unmount()
  })

  it('保存档案调 PUT /admission/profile', async () => {
    mockAdmissionApi()
    const wrapper = mount(AdmissionView, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    const profileGrid = wrapper.findAll('.ad-form-grid')[1]
    await profileGrid.findAll('input')[5].setValue(400)
    await findButton(wrapper, '保存档案').trigger('click')
    await flushPromises()
    expect(http.put).toHaveBeenCalledWith(
      '/v3/admission/profile',
      expect.objectContaining({ target_total: 400 }),
    )
    wrapper.unmount()
  })

  it('调剂志愿可锁定与解锁，锁定后显示锁定态', async () => {
    mockAdmissionApi()
    const wrapper = mount(AdmissionView, { global: { stubs: { RouterLink: true } } })
    await flushPromises()
    expect(wrapper.text()).toContain('未锁定')
    await findButton(wrapper, '锁定').trigger('click')
    await flushPromises()
    expect(http.post).toHaveBeenCalledWith('/v3/admission/choices/1/lock', {})
    expect(wrapper.text()).toContain('已锁定')
    await findButton(wrapper, '解锁').trigger('click')
    await flushPromises()
    expect(http.post).toHaveBeenCalledWith('/v3/admission/choices/1/unlock', {})
    expect(wrapper.text()).toContain('未锁定')
    wrapper.unmount()
  })

  it('模拟面试官入口链到 /ai 且写清在 AI 助教里面试', async () => {
    mockAdmissionApi()
    const wrapper = mount(AdmissionView, {
      global: { stubs: { RouterLink: { template: '<a :href="to"><slot /></a>', props: ['to'] } } },
    })
    await flushPromises()
    expect(wrapper.text()).toContain('复试模拟面试官')
    expect(wrapper.text()).toContain('本页不直接面试')
    expect(wrapper.text()).toContain('模拟在 AI 助教里进行')
    expect(wrapper.find('a[href="/ai?scene=interview"]').exists()).toBe(true)
    wrapper.unmount()
  })
})

describe('排程模板（时间节点页）', () => {
  it('展示官方模板，应用后提示生成节点数并刷新节点列表', async () => {
    http.get.mockImplementation((url) => {
      if (url === '/v3/schedule-templates') return Promise.resolve(templatesFixture)
      return Promise.reject(new Error(`unexpected GET ${url}`))
    })
    http.post.mockResolvedValue({
      template: 'foundation',
      exam_date: '2026-12-26',
      created: 5,
      skipped: 2,
      nodes: [],
    })
    const wrapper = mount(TimeNodesView)
    await flushPromises()
    expect(http.get).toHaveBeenCalledWith('/v3/schedule-templates')
    expect(wrapper.text()).toContain('官方节点模板')
    expect(wrapper.text()).toContain('基础版')
    expect(wrapper.text()).toContain('强化版')
    expect(wrapper.text()).toContain('冲刺版')
    await findButton(wrapper, '应用模板').trigger('click')
    await flushPromises()
    expect(http.post).toHaveBeenCalledWith('/v3/schedule-templates/foundation/apply', {})
    expect(mocks.toast).toHaveBeenCalledWith(expect.stringContaining('已按考研日期生成 5 个节点'))
    expect(mocks.toast).toHaveBeenCalledWith(expect.stringContaining('跳过 2 个已建节点'))
    expect(nodes.load).toHaveBeenCalledWith(true)
    wrapper.unmount()
  })
})

it('考试日期变化时展示最新排期，重新点击前不创建节点', async () => {
  const template = (date, target, snapshot) => ({
    ...templatesFixture[0],
    version: 1,
    preview: { exam_date: date, dates: [target], snapshot },
  })
  http.get
    .mockResolvedValueOnce([template('2028-12-23', '2027-12-24', 'first')])
    .mockResolvedValueOnce([template('2029-12-22', '2028-12-22', 'second')])
  http.post.mockRejectedValueOnce({ status: 409, message: '请重新核对' })
  const wrapper = mount(TimeNodesView)
  await flushPromises()
  expect(wrapper.text()).toContain('2028-12-23')
  expect(wrapper.text()).toContain('2027-12-24')
  await findButton(wrapper, '应用模板').trigger('click')
  await flushPromises()
  expect(http.post).toHaveBeenCalledWith('/v3/schedule-templates/foundation/apply', {
    version: 1,
    snapshot: 'first',
    operation_id: expect.any(String),
  })
  expect(http.post).toHaveBeenCalledTimes(1)
  expect(wrapper.text()).toContain('2029-12-22')
  expect(wrapper.text()).toContain('2028-12-22')
  expect(wrapper.text()).not.toContain('2027-12-24')
  wrapper.unmount()
})

it('缺少有效考试日期时保留模板说明并禁用应用', async () => {
  http.get.mockResolvedValueOnce([{ ...templatesFixture[0], version: 1, preview: null }])
  const wrapper = mount(TimeNodesView)
  await flushPromises()
  expect(wrapper.text()).toContain('设置有效的考试日期')
  expect(findButton(wrapper, '应用模板').element.disabled).toBe(true)
  wrapper.unmount()
})

it('排期失效且刷新失败时清除过期预览', async () => {
  http.get
    .mockResolvedValueOnce([
      {
        ...templatesFixture[0],
        version: 1,
        preview: { exam_date: '2029-12-22', dates: ['2028-12-22'], snapshot: 'stale' },
      },
    ])
    .mockRejectedValueOnce(new Error('离线'))
  http.post.mockRejectedValueOnce({ status: 409 })
  const wrapper = mount(TimeNodesView)
  await flushPromises()
  await findButton(wrapper, '应用模板').trigger('click')
  await flushPromises()
  expect(wrapper.text()).not.toContain('2029-12-22')
  expect(wrapper.text()).toContain('官方模板暂不可用')
  expect(wrapper.find('.tn-tpl-apply').exists()).toBe(false)
  wrapper.unmount()
})

it('模板丢回执后刷新沿用原操作，确认后新采纳更换编号', async () => {
  const template = {
    ...templatesFixture[0],
    version: 1,
    preview: { exam_date: '2028-12-23', dates: ['2027-12-24'], snapshot: 'a'.repeat(64) },
  }
  http.get.mockResolvedValue([template])
  http.post
    .mockRejectedValueOnce(new Error('offline'))
    .mockResolvedValueOnce({ replayed: true, created: 5, skipped: 0 })
    .mockResolvedValueOnce({ created: 0, skipped: 5 })
  async function apply() {
    const wrapper = mount(TimeNodesView)
    await flushPromises()
    await findButton(wrapper, '应用模板').trigger('click')
    await flushPromises()
    wrapper.unmount()
    return http.post.mock.calls.at(-1)[1].operation_id
  }
  const first = await apply()
  expect(first).toBeTruthy()
  expect(await apply()).toBe(first)
  expect(mocks.toast).toHaveBeenCalledWith(expect.stringContaining('原申请已确认'))
  expect(await apply()).not.toBe(first)
})

it('浏览器只有 getRandomValues 时也能按本人预览生成重试编号', async () => {
  const snapshot = 'd'.repeat(64)
  const template = { ...templatesFixture[0], version: 1, preview: { dates: [], snapshot } }
  http.get.mockResolvedValueOnce([template])
  http.post.mockResolvedValueOnce({ created: 1, skipped: 0 })
  vi.stubGlobal('crypto', { getRandomValues: (values) => values.fill(13) })
  const wrapper = mount(TimeNodesView)
  try {
    await flushPromises()
    await findButton(wrapper, '应用模板').trigger('click')
    await flushPromises()
    expect(http.post).toHaveBeenCalledWith('/v3/schedule-templates/foundation/apply', {
      version: 1,
      snapshot,
      operation_id: '0d'.repeat(16),
    })
  } finally {
    wrapper.unmount()
    vi.unstubAllGlobals()
  }
})

it('缺少安全随机数时明确提示并且不提交模板', async () => {
  const preview = { dates: [], snapshot: 'e'.repeat(64) }
  http.get.mockResolvedValueOnce([{ ...templatesFixture[0], version: 1, preview }])
  vi.stubGlobal('crypto', undefined)
  const wrapper = mount(TimeNodesView)
  try {
    await flushPromises()
    await findButton(wrapper, '应用模板').trigger('click')
    await flushPromises()
    expect(http.post).not.toHaveBeenCalled()
    expect(mocks.toast).toHaveBeenCalledWith(expect.stringContaining('支持安全随机数'))
  } finally {
    wrapper.unmount()
    vi.unstubAllGlobals()
  }
})

it('在另一台设备按本人服务端现状区分已有、已改和已删除的模板节点', async () => {
  const template = {
    ...templatesFixture[0],
    version: 1,
    items: ['甲', '乙', '丙', '丁'].map((title) => ({ title })),
    preview: {
      dates: ['2028-01-01', '2028-01-02', '2028-01-03', '2028-01-04'],
      exam_date: '2028-12-23',
      snapshot: 'b'.repeat(64),
      states: ['saved', 'different', 'deleted', 'new'],
    },
  }
  http.get.mockResolvedValueOnce([template])
  const wrapper = mount(TimeNodesView)
  await flushPromises()
  expect(wrapper.findAll('.tn-tpl li').map((li) => li.text())).toEqual([
    expect.stringContaining('已保存'),
    expect.stringContaining('保留原安排'),
    expect.stringContaining('已删除，不会恢复'),
    expect.stringContaining('待添加'),
  ])
  expect(http.post).not.toHaveBeenCalled()
  wrapper.unmount()
})
