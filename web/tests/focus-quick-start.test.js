// @vitest-environment happy-dom
// 番茄页保留两步开始计时；科目、活动和时长可在「更多设置」调整。
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi, beforeEach } from 'vitest'
import FocusView from '../src/features/study/pages/FocusView.vue'
import SubjectManageView from '../src/features/study/pages/SubjectManageView.vue'
import { localAccountScope } from '../src/platform/db'
import { useLearningSettingsStore } from '../src/features/study/stores/learningSettings'
import { useSubjectsStore } from '../src/features/study/stores/subjects'
import { useTimerStore } from '../src/features/study/stores/timer'

const mocks = vi.hoisted(() => ({ save: vi.fn(), push: vi.fn(), query: {} }))
vi.mock('../src/features/account/stores/profile', () => ({ useProfileStore: () => ({ save: mocks.save }) }))
vi.mock('vue-router', () => ({
  useRoute: () => ({ query: mocks.query }),
  useRouter: () => ({ push: mocks.push }),
}))

beforeEach(() => {
  mocks.query = {}
})

function setupSubjects() {
  const subjects = useSubjectsStore()
  subjects.list = [
    { id: 's1', name: '数学', color: '#6366f1', icon: 'book', order: 0 },
    { id: 's2', name: '英语', color: '#10b981', icon: 'book', order: 1 },
  ]
  subjects.loaded = true
  return subjects
}

function setupLastSession() {
  const timer = useTimerStore()
  timer.sessions = [
    {
      id: 'old',
      subjectId: 's2',
      activityType: 'reading',
      learningContent: '背单词',
      plannedMin: 25,
      status: 'done',
    },
  ]
  return timer
}

it('可直接填写学习内容并开始，次要选项收进“更多设置”', async () => {
  setupSubjects()
  const wrapper = mount(FocusView)
  try {
    expect(wrapper.get('#learning-content').exists()).toBe(true)
    expect(wrapper.get('.start-btn').exists()).toBe(true)
    expect(wrapper.find('.track-select').exists()).toBe(false)
    expect(wrapper.get('.mode-switch').findAll('button')).toHaveLength(5)
    expect(wrapper.get('.mode-switch [aria-pressed=true]').text()).toBe('番茄钟')
    expect(wrapper.find('.pill-row').exists()).toBe(false)
    expect(wrapper.get('.more-toggle').text()).toContain('更多设置')

    await wrapper.get('.more-toggle').trigger('click')
    expect(wrapper.get('.track-select').findAll('button')).toHaveLength(5)
    expect(wrapper.findAll('.pill').length).toBeGreaterThan(0)
    expect(wrapper.text()).toContain('专注时长')
  } finally {
    wrapper.unmount()
  }
})

it('最近一次科目已归档时，新计时默认使用仍启用的科目', async () => {
  const subjects = setupSubjects()
  subjects.list[1].archived = 1
  const timer = setupLastSession()
  const start = vi.spyOn(timer, 'start').mockResolvedValue(true)
  const wrapper = mount(FocusView)
  try {
    await wrapper.get('.more-toggle').trigger('click')
    expect(wrapper.get('.pill.active').text()).toBe('数学')
    await wrapper.get('.start-btn').trigger('click')
    await flushPromises()
    expect(start).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ subjectId: 's1' }))
  } finally {
    wrapper.unmount()
  }
})

it('休息期间旧科目被归档时，下一个番茄使用仍启用的科目', async () => {
  const subjects = setupSubjects()
  subjects.list[1].archived = 1
  const timer = setupLastSession()
  timer.rest = { finished: true, kind: 'short', plannedSec: 300, nextFocus: { subjectId: 's2' } }
  const start = vi.spyOn(timer, 'start').mockResolvedValue(true)
  const wrapper = mount(FocusView)
  try {
    await wrapper.get('.ctl-main').trigger('click')
    expect(start).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ subjectId: 's1' }))
  } finally {
    wrapper.unmount()
  }
})

it('两步开始计时：输内容 → 点开始，默认沿用上次科目/活动与 25 分钟', async () => {
  setupSubjects()
  const timer = setupLastSession()
  const start = vi.spyOn(timer, 'start').mockResolvedValue(true)
  const wrapper = mount(FocusView)
  try {
    // 第 1 步：输学什么
    await wrapper.get('#learning-content').setValue('高数第三章课后题')
    // 第 2 步：点开始（无需再碰科目/时长/活动）
    await wrapper.get('.start-btn').trigger('click')
    await flushPromises()
    expect(start).toHaveBeenCalledExactlyOnceWith(
      expect.objectContaining({
        subjectId: 's2',
        mode: 'timer',
        plannedMin: 25,
        activityType: 'reading',
        learningContent: '高数第三章课后题',
      }),
    )
  } finally {
    wrapper.unmount()
  }
})

it('新用户无上次记录时默认用第一个科目、25 分钟', async () => {
  setupSubjects()
  const timer = useTimerStore()
  timer.sessions = []
  timer.lastFinished = null
  const start = vi.spyOn(timer, 'start').mockResolvedValue(true)
  const wrapper = mount(FocusView)
  try {
    await wrapper.get('.start-btn').trigger('click')
    await flushPromises()
    expect(start).toHaveBeenCalledExactlyOnceWith(
      expect.objectContaining({
        subjectId: 's1',
        plannedMin: 25,
      }),
    )
  } finally {
    wrapper.unmount()
  }
})

it('切换方向只保存偏好，按需添加推荐科目并保留原有科目 ID', async () => {
  const subjects = setupSubjects()
  const settings = useLearningSettingsStore()
  const { db } = localAccountScope()
  await settings.load()
  const wrapper = mount(SubjectManageView)
  try {
    await wrapper.get('.track-select select').setValue('cs408')
    await vi.waitFor(() => expect(settings.value.majorTrack).toBe('cs408'))
    expect((await db.kv.get('learning-settings')).value.majorTrack).toBe('cs408')
    expect(subjects.active.map((subject) => subject.id)).toEqual(['s1', 's2'])

    const recommendation = wrapper
      .findAll('.recommendations button')
      .find((button) => button.text().includes('数学一'))
    await recommendation.trigger('click')
    await vi.waitFor(() =>
      expect(subjects.active.map((subject) => subject.id)).toEqual([
        's1',
        's2',
        'preset-subject:数学一',
      ]),
    )
    expect(recommendation.attributes('disabled')).toBeDefined()
  } finally {
    wrapper.unmount()
  }
})

it('AI 预填进入专注页：科目/方式/时长按查询参数预填，不自动开始计时', async () => {
  mocks.query = { subjectId: 's2', mode: 'stopwatch', minutes: '45' }
  setupSubjects()
  const timer = useTimerStore()
  const start = vi.spyOn(timer, 'start').mockResolvedValue(true)
  const wrapper = mount(FocusView)
  try {
    expect(wrapper.get('.clock.tnum').text()).toBe('00:00')
    expect(wrapper.get('.clock-phase').text()).toContain('英语')
    expect(start).not.toHaveBeenCalled()
    await wrapper.get('.start-btn').trigger('click')
    expect(start).toHaveBeenCalledWith(
      expect.objectContaining({ subjectId: 's2', mode: 'stopwatch', plannedMin: 45 }),
    )
  } finally {
    wrapper.unmount()
  }
})

it('AI 预填番茄时长：45 分钟显示 45:00，超上限 300 分钟夹取到 180 分钟', async () => {
  mocks.query = { minutes: '45' }
  setupSubjects()
  const wrapper = mount(FocusView)
  try {
    expect(wrapper.get('.clock.tnum').text()).toBe('45:00')
  } finally {
    wrapper.unmount()
  }
  mocks.query = { minutes: '300' }
  const wrapper2 = mount(FocusView)
  try {
    expect(wrapper2.get('.clock.tnum').text()).toBe('3:00:00')
  } finally {
    wrapper2.unmount()
  }
})

it('真题入口按选定科目预填三小时模考，手动开始后按刷题统计', async () => {
  mocks.query = { mode: 'mock', subjectId: 's2', content: '2025 年真题模考' }
  setupSubjects()
  const start = vi.spyOn(useTimerStore(), 'start').mockResolvedValue(true)
  const wrapper = mount(FocusView)
  try {
    expect(wrapper.get('.clock.tnum').text()).toBe('3:00:00')
    expect(start).not.toHaveBeenCalled()
    await wrapper.get('.start-btn').trigger('click')
    expect(start).toHaveBeenCalledWith(expect.objectContaining({
      subjectId: 's2', plannedMin: 180, visualMode: 'mock', activityType: 'practice',
      learningContent: '2025 年真题模考',
    }))
  } finally {
    wrapper.unmount()
  }
})

it('完成模考后将本次计时编号带到录分页', async () => {
  setupSubjects()
  const timer = useTimerStore()
  timer.lastFinished = {
    visualMode: 'mock',
    session: {
      id: 'test-session', subjectId: 's1', status: 'done', mode: 'timer', plannedMin: 180,
      actualSec: 9300, learningContent: '2025 年真题模考',
    },
  }
  const view = mount(FocusView)
  try {
    await view.findAll('button').find((b) => b.text().includes('录入本次模考成绩')).trigger('click')
    expect(mocks.push).toHaveBeenCalledWith({
      path: '/papers',
      query: expect.objectContaining({ mockSessionId: 'test-session', elapsed: '155' }),
    })
  } finally {
    view.unmount()
  }
})
