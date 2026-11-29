// @vitest-environment happy-dom
// P1：番茄页一键开始——开始前只留“学什么”输入 + 大开始按钮，科目/活动/时长
// 收进“更多设置”，默认沿用上次（25 分钟、上次科目）；新用户 2 步内开始计时。
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi } from 'vitest'
import FocusView from '../src/views/FocusView.vue'
import { useSubjectsStore } from '../src/stores/subjects'
import { useTimerStore } from '../src/stores/timer'
import { todayKey } from '../src/utils/date'

const mocks = vi.hoisted(() => ({ save: vi.fn() }))
vi.mock('../src/stores/profile', () => ({ useProfileStore: () => ({ save: mocks.save }) }))
vi.mock('vue-router', () => ({ useRoute: () => ({ query: {} }), useRouter: () => ({ push: vi.fn() }) }))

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
    { id: 'old', subjectId: 's2', activityType: 'reading', learningContent: '背单词', plannedMin: 25, status: 'done' },
  ]
  return timer
}

it('开始前只留“学什么”输入和大开始按钮，次要选项收进“更多设置”', async () => {
  setupSubjects()
  const wrapper = mount(FocusView)
  try {
    expect(wrapper.get('#learning-content').exists()).toBe(true)
    expect(wrapper.get('.start-btn').exists()).toBe(true)
    expect(wrapper.find('.mode-switch').exists()).toBe(false)
    expect(wrapper.find('.pill-row').exists()).toBe(false)
    expect(wrapper.get('.more-toggle').text()).toContain('更多设置')

    await wrapper.get('.more-toggle').trigger('click')
    expect(wrapper.find('.mode-switch').exists()).toBe(true)
    expect(wrapper.findAll('.pill').length).toBeGreaterThan(0)
    expect(wrapper.text()).toContain('专注时长')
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
    expect(start).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({
      subjectId: 's2',
      mode: 'timer',
      plannedMin: 25,
      activityType: 'reading',
      learningContent: '高数第三章课后题',
    }))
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
    expect(start).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({
      subjectId: 's1',
      plannedMin: 25,
    }))
  } finally {
    wrapper.unmount()
  }
})

it('开始按钮只写“开始专注”，不重复圆环上已显示的时长', async () => {
  setupSubjects()
  const wrapper = mount(FocusView)
  try {
    const text = wrapper.get('.start-btn').text()
    expect(text).toContain('开始专注')
    expect(text).not.toContain('25 分钟')
  } finally {
    wrapper.unmount()
  }
})

it('下半屏有今日/本周小结与最近记录，走 timer store 真实数据', async () => {
  setupSubjects()
  const timer = useTimerStore()
  timer.sessions = [
    { id: 'today-1', date: todayKey(), status: 'done', actualSec: 1500, subjectId: 's2', activityType: 'reading', learningContent: '背单词', plannedMin: 25, startedAt: Date.now() },
  ]
  const wrapper = mount(FocusView)
  try {
    expect(wrapper.find('.focus-summary').exists()).toBe(true)
    expect(wrapper.text()).toContain('今日累计')
    expect(wrapper.text()).toContain('本周专注')
    expect(wrapper.text()).toContain('最近记录')
    expect(wrapper.text()).toContain('背单词')
    expect(wrapper.text()).toContain('25 分钟')
  } finally {
    wrapper.unmount()
  }
})
