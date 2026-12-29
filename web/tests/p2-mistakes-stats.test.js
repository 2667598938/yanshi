// @vitest-environment happy-dom
// P2 回归：错题手工收录、统计口径写死、首页到期提醒、梦校不默认复旦。
// 先写测试再改代码：本文件在改动前应为红（除口径纯函数部分）。
import { Blob as NativeBlob } from 'node:buffer'
import Dexie from 'dexie'
import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { getActivePinia } from 'pinia'

const mocks = vi.hoisted(() => ({
  push: vi.fn(),
  back: vi.fn(),
  toast: vi.fn(),
  saveProfile: vi.fn(),
  query: {},
  auth: { user: { id: 1, nickname: '研友', exam_date: '2027-12-25' } },
}))
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: mocks.push, back: mocks.back }),
  useRoute: () => ({ query: mocks.query }),
}))
vi.mock('../src/api', () => ({
  errorTypeApi: { list: vi.fn().mockResolvedValue({ custom: [] }) },
  attachmentApi: { uploadImage: vi.fn(), uploadAvatar: vi.fn() },
  schoolApi: { list: vi.fn().mockResolvedValue([]), update: vi.fn() },
  inspirationApi: { bullets: vi.fn().mockResolvedValue([]) },
}))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => mocks.auth }))
vi.mock('../src/stores/profile', () => ({ useProfileStore: () => ({ save: mocks.saveProfile }) }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: mocks.toast }) }))
vi.mock('../src/utils/image', () => ({
  compressImage: vi.fn(async (file) => new Blob([file.name], { type: 'image/jpeg' })),
}))
vi.mock('../src/sync/engine', () => ({ enqueueRecord: vi.fn(), enqueueDelete: vi.fn() }))
vi.mock('../src/components/SchoolBullets.vue', () => ({ default: { template: '<div />' } }))
vi.mock('../src/components/BlobImage.vue', () => ({
  default: { props: ['src'], template: '<img class="blob-image" :src="src" />' },
}))

import { db, activateAccount } from '../src/db'
import { useSubjectsStore } from '../src/stores/subjects'
import { useMistakesStore } from '../src/stores/mistakes'
import { useTimerStore } from '../src/stores/timer'
import { useTasksStore } from '../src/stores/tasks'
import { useClockStore } from '../src/stores/clock'
import { useAppStore } from '../src/stores/app'
import { todayKey, addDaysKey, calcStreak } from '../src/utils/date'
import { STATS_GLOSSARY, filterSessions, dayCount } from '../src/utils/stats'
import MistakeEditView from '../src/views/MistakeEditView.vue'
import StatsView from '../src/views/StatsView.vue'
import HomeView from '../src/views/HomeView.vue'
import ProfileCard from '../src/components/ProfileCard.vue'

let wrapper
beforeEach(async () => {
  vi.stubGlobal('Blob', NativeBlob)
  await activateAccount(null)
  mocks.query = {}
  mocks.auth.user = { id: 1, nickname: '研友', exam_date: '2027-12-25' }
  useSubjectsStore().list = [{ id: 'math', name: '数学', archived: 0, order: 0 }]
})
afterEach(async () => {
  wrapper?.unmount()
  wrapper = undefined
  db.close()
  for (const name of await Dexie.getDatabaseNames()) await Dexie.delete(name)
  await activateAccount(null)
})

describe('REV-D01 错题：手工收录不依赖 AI', () => {
  function renderEdit() {
    wrapper = mount(MistakeEditView, {
      global: { plugins: [getActivePinia()], stubs: { BlobImage: true } },
    })
    return wrapper
  }

  it('没有视觉模型时仍可分组选择题图和解析图，不显示 AI 识别', async () => {
    renderEdit()
    await flushPromises()
    expect(wrapper.findAll('input[type="file"][multiple]')).toHaveLength(2)
    expect(wrapper.findAll('input[capture="environment"]')).toHaveLength(2)
    expect(wrapper.text()).not.toContain('上传一张题目截图')
    expect(wrapper.text()).toContain('文字')
  })

  it('无文字且无题目图时收录被拦住，不写库、不跳转', async () => {
    renderEdit()
    await flushPromises()
    await wrapper.get('button.btn-tomato').trigger('click')
    await flushPromises()
    expect(mocks.toast).toHaveBeenCalledWith(expect.stringContaining('题干'))
    expect(mocks.push).not.toHaveBeenCalled()
    expect(await db.mistakes.toArray()).toHaveLength(0)
  })

  it('原有两组图片可查看并可继续添加', async () => {
    const blob = new Blob(['x'], { type: 'image/jpeg' })
    useMistakesStore().list = [
      {
        id: 'mk_1',
        subjectId: 'math',
        chapter: '极限',
        reason: 'concept',
        tags: [],
        images: [blob, blob],
        answerImages: [blob],
        content: '旧题干',
        idea: '',
        analysis: '',
        sourceDate: todayKey(),
        sessionId: null,
      },
    ]
    mocks.query = { id: 'mk_1' }
    renderEdit()
    await flushPromises()
    expect(wrapper.findAll('.img-cell')).toHaveLength(3)
    expect(wrapper.findAll('input[type="file"][multiple]')).toHaveLength(2)
  })
})

describe('P2 统计口径：规则写死、可查', () => {
  it('口径说明覆盖每个页面数字：今日/本周/连续天数/每周目标/累计/最长单次/无效计时', () => {
    for (const key of [
      '今日',
      '本周',
      '连续天数',
      '每周目标',
      '累计专注',
      '最长单次',
      '无效计时',
    ]) {
      expect(STATS_GLOSSARY[key], `缺口径：${key}`).toBeTruthy()
    }
    expect(STATS_GLOSSARY['每周目标']).toContain('300')
    expect(STATS_GLOSSARY['每周目标']).toContain('35 小时')
    expect(STATS_GLOSSARY['连续天数']).toContain('done')
    expect(STATS_GLOSSARY['连续天数']).toContain('1 天')
    expect(STATS_GLOSSARY['无效计时']).toContain('不计入')
  })

  it('连续天数只宽限 1 天：今天没练、昨天练了不断；断两天归零', () => {
    const today = todayKey()
    expect(calcStreak(new Set([addDaysKey(today, -1)]))).toBe(1)
    expect(calcStreak(new Set([addDaysKey(today, -2)]))).toBe(0)
    expect(calcStreak(new Set([today, addDaysKey(today, -1), addDaysKey(today, -2)]))).toBe(3)
  })

  it('时长统计含 done 与 quit，但冲突/校验异常的计时排除在外；番茄颗数只计 done', () => {
    const rows = [
      { status: 'done', actualSec: 1500, date: todayKey() },
      { status: 'quit', actualSec: 600, date: todayKey() },
      { status: 'done', actualSec: 1800, date: todayKey(), conflict_flag: 1 },
      { status: 'done', actualSec: 900, date: todayKey(), validation_issue: 'overlap' },
    ]
    expect(filterSessions(rows)).toHaveLength(2)
    expect(dayCount(rows, todayKey())).toBe(1)
  })

  it('统计页展示口径说明，且无效计时显示条数与被排除的分钟数、不再静默', async () => {
    const today = todayKey()
    const timer = useTimerStore()
    timer.sessions = [
      { id: 's1', date: today, status: 'done', actualSec: 3600, subjectId: 'math' },
      {
        id: 's2',
        date: today,
        status: 'done',
        actualSec: 1800,
        subjectId: 'math',
        conflict_flag: 1,
      },
    ]
    wrapper = mount(StatsView, {
      global: { plugins: [getActivePinia()], stubs: { Heatmap: true, SubjectIcon: true } },
    })
    await flushPromises()
    const glossary = wrapper.get('.stats-glossary')
    expect(glossary.text()).toContain('每周目标')
    expect(glossary.text()).toContain('每日目标 × 7')
    expect(glossary.text()).toContain('35 小时')
    expect(glossary.text()).toContain('连续天数')
    const note = wrapper.get('.invalid-sessions-note')
    expect(note.text()).toContain('1 条')
    expect(note.text()).toContain('30 分钟')
    timer.sessions.push(
      { id: 's3', date: today, actualSec: 0, conflict_duration_sec: 600, conflict_flag: true },
      { id: 's4', date: today, actualSec: 0, conflict_duration_sec: 300, validation_issue: '异常' },
    )
    await flushPromises()
    expect(note.text()).toContain('3 条')
    expect(note.text()).toContain('45 分钟')
    expect(wrapper.text()).not.toContain('本周期')
  })

  it('统计随今日跨天，选定历史日期后保留该日，切换范围时标题和中心合计一致', async () => {
    const clock = useClockStore()
    clock.today = '2026-01-01'
    useTimerStore().sessions = [
      { id: 'jan', date: '2026-01-01', status: 'done', actualSec: 300, learningContent: '高数' },
      { id: 'mar', date: '2025-03-31', status: 'done', actualSec: 600, learningContent: '高数' },
      { id: 'apr', date: '2025-04-01', status: 'quit', actualSec: 900, learningContent: '英语' },
    ]
    wrapper = mount(StatsView, {
      global: { plugins: [getActivePinia()], stubs: { Heatmap: true, SubjectIcon: true } },
    })
    const chart = wrapper.get('#stats-content')
    const date = chart.get('input[type="date"]')
    const label = () => chart.get('.content-pie').attributes('aria-label')
    expect(label()).toBe('今日专注5分钟')
    clock.today = '2026-01-02'
    await flushPromises()
    expect(date.element.value).toBe(clock.today)
    expect(label()).toBe('今日专注0分钟')
    await date.setValue('2025-03-31')
    expect(label()).toBe('2025-03-31专注10分钟')
    await chart.get('.legend-row').trigger('click')
    clock.today = '2026-01-03'
    const [, week, month, year] = chart.findAll('.pill')
    await week.trigger('click')
    expect(label()).toBe('2025-03-31 至 2025-04-06专注25分钟')
    expect(chart.get('.content-pie-center strong').text()).toBe('25 分钟')
    await month.trigger('click')
    expect(label()).toBe('2025年3月专注10分钟')
    await year.trigger('click')
    expect(label()).toBe('2025年专注25分钟')
    await chart.get('.date-today').trigger('click')
    expect(label()).toBe('今年专注5分钟')
    expect(date.element.value).toBe(clock.today)
  })

  it('没有专注记录时，仍能独立看到任务完成与错题掌握情况', () => {
    const today = useClockStore().today
    useTasksStore().list = [{ id: 'task', dueDate: today, done: 1 }]
    useMistakesStore().list = [
      { id: 'one', sourceDate: today, mastered: 1 },
      { id: 'two', sourceDate: today, mastered: 0 },
    ]
    wrapper = mount(StatsView, {
      global: {
        plugins: [getActivePinia()],
        stubs: { Heatmap: true, RouterLink: { template: '<a><slot /></a>' } },
      },
    })
    expect(wrapper.text()).toContain('还没有专注记录')
    expect(wrapper.get('#stats-overview').text()).toContain('100%')
    expect(wrapper.get('#stats-overview').text()).toContain('1 / 2')
  })
})

describe('P2 首页到期提醒', () => {
  function renderHome() {
    wrapper = mount(HomeView, {
      global: {
        plugins: [getActivePinia()],
        stubs: {
          SchoolHero: true,
          RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
        },
      },
    })
    return wrapper
  }

  it('有错题到期当天，首页置顶出现提醒并指向错题本', async () => {
    useClockStore().now = Date.now()
    useMistakesStore().list = [
      {
        id: 'mk_1',
        subjectId: 'math',
        chapter: '',
        reason: 'concept',
        tags: [],
        content: '到期题',
        idea: '',
        analysis: '',
        images: [],
        answerImages: [],
        mastered: 0,
        nextReviewAt: Date.now() - 60000,
        stage: 0,
        history: [],
        createdAt: Date.now(),
        updatedAt: Date.now(),
        sourceDate: todayKey(),
        sessionId: null,
      },
    ]
    renderHome()
    await flushPromises()
    const banner = wrapper.get('.due-review-banner')
    expect(banner.text()).toContain('1 道')
    expect(banner.text()).toContain('到期')
    expect(banner.attributes('href')).toBe('/mistakes')
  })

  it('没有到期错题时首页不出现提醒横条', async () => {
    useClockStore().now = Date.now()
    useMistakesStore().list = []
    renderHome()
    await flushPromises()
    expect(wrapper.find('.due-review-banner').exists()).toBe(false)
  })
})

describe('P2 梦校不默认复旦', () => {
  it('未选梦校时 app 默认不带任何学校', () => {
    expect(useAppStore().dreamSchool).toBe('')
  })

  it('个人名片在未选梦校时引导去选，不显示复旦', async () => {
    mocks.auth.user = { id: 1, nickname: '研友', target_school: '', email: 'a@b.c' }
    wrapper = mount(ProfileCard, { global: { plugins: [getActivePinia()] } })
    await flushPromises()
    expect(wrapper.text()).toContain('选择你的梦校')
    expect(wrapper.text()).not.toContain('复旦')
  })
})
