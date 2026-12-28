// @vitest-environment happy-dom
import { afterEach, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { activateAccount, db } from '../src/platform/db'
import { http } from '../src/platform/http/client'
import { resetSyncRuntime } from '../src/platform/sync/engine'
import { useTasksStore } from '../src/features/study/stores/tasks'
import { useSubjectsStore } from '../src/features/study/stores/subjects'
import { useAuthStore } from '../src/features/account/stores/auth'
import { useLearningSettingsStore } from '../src/features/study/stores/learningSettings'
import { todayKey } from '../src/shared/utils/date'
import { useClockStore } from '../src/shared/stores/clock'
import {
  assessSubjects,
  taskSnapshot,
  validateExamPlan,
  weeklyPlan,
  weakChapters,
} from '../src/features/study/utils/weeklyPlan'
import ExamPlanView from '../src/features/study/pages/ExamPlanView.vue'

const active = [
  { id: 'm', name: '数学' },
  { id: 'e', name: '英语' },
]
const targets = [
  { id: 'm', total: 150, target: 120 },
  { id: 'e', total: 100, target: 85 },
]
const mistakes = [
  { subjectId: 'e', chapter: '阅读', nextReviewAt: 30, history: [{ remembered: false }] },
  { subjectId: 'e', chapter: '阅读', nextReviewAt: 1, mastered: true },
  { subjectId: 'm', chapter: '极限', nextReviewAt: 300 },
]
const papers = [
  { id: 1, subject: '数学', score: 60, total_score: 150 },
  { id: 2, subject: '数学', score: 120, total_score: 150 },
  { id: 3, subject: '英语', score: 55, total_score: 100 },
  { id: 4, subject: '英语', score: 40 },
  { id: 5, subject: '英语', score: 75, total_score: 150 },
]
const subjects = assessSubjects(targets, active, mistakes, papers, 100)
const options = {
  today: '2026-12-29',
  budget: 25,
  block: 25,
  todayMinutes: 0,
  minutesLeft: 500,
  subjects,
  tasks: [],
}

it('只用同科同满分的最近录分，优先处理未掌握、已到期的章节', () => {
  expect(weakChapters(mistakes, 100)[0]).toMatchObject({
    name: '阅读',
    due: 1,
    count: 1,
    failed: 1,
  })
  expect(subjects.map((s) => s.gap)).toEqual([0, 30])
  expect(
    assessSubjects(targets, [...active, { id: 'x', name: '英语' }], mistakes, papers, 100)[1]
      .latest,
  ).toBeNull()
  expect(assessSubjects(targets, [active[0]], mistakes, papers, 100)).toHaveLength(1)
  expect(() =>
    validateExamPlan({ schoolKey: '', major: '', subjects: [targets[0], targets[0]] }),
  ).toThrow()
  expect(() =>
    validateExamPlan({
      schoolKey: '',
      major: '',
      subjects: [{ id: 'm', target: 151, total: 150 }],
    }),
  ).toThrow()
})

it('跨年分科轮换，薄弱科获得更多时间，考试日、休息和午夜剩余不足时不生成', () => {
  const plan = weeklyPlan(options)
  expect(plan).toHaveLength(7)
  const ids = plan.flatMap((day) => day.items.map((item) => item.subjectId))
  expect(ids[0]).toBe('e')
  expect(ids).toContain('m')
  expect(ids.filter((id) => id === 'e').length).toBeGreaterThan(3)
  expect(plan[0].items[0].acceptCriteria).toContain('阅读')
  expect(weeklyPlan({ ...options, examDate: '2027-01-01' })).toHaveLength(3)
  expect(weeklyPlan({ ...options, examDate: options.today })).toHaveLength(0)
  expect(weeklyPlan({ ...options, minutesLeft: 4 })[0].items).toHaveLength(0)
  expect(weeklyPlan({ ...options, budget: 0 })).toHaveLength(0)
})

it('执行日优先，去除已投入时间，未估时预留一段，不重复安排同科', () => {
  const tasks = [
    {
      id: 'a',
      subjectId: 'e',
      dueDate: '2027-01-03',
      scheduledDay: options.today,
      estimatedMin: 30,
    },
    { id: 'b', subjectId: 'x', dueDate: options.today },
  ]
  const first = weeklyPlan({
    ...options,
    budget: 70,
    todayMinutes: 10,
    seconds: { a: 600 },
    tasks,
  })[0]
  expect(first.free).toBe(15)
  expect(first.items).toMatchObject([{ subjectId: 'm', estimatedMin: 15 }])
})

let wrapper
afterEach(async () => {
  wrapper?.unmount()
  resetSyncRuntime()
  if (wrapper) {
    await db.delete()
    await activateAccount(null)
    wrapper = null
  }
  vi.restoreAllMocks()
})

it('预览不写入，选中项与同步草稿原子保存，另一个标签的旧预览无法重复写入', async () => {
  await activateAccount(6811)
  const clock = useClockStore()
  clock.tick()
  useAuthStore().user = { id: 6811, target_school: 'my-school', daily_goal_min: 60 }
  useSubjectsStore().list = active
  vi.spyOn(http, 'get').mockResolvedValue(papers)
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
  const settings = useLearningSettingsStore()
  settings.value.planningBudgetMin = 60
  settings.value.examPlan = { schoolKey: 'my-school', major: '计算机', subjects: targets }
  const tasks = useTasksStore()
  wrapper = mount(ExamPlanView, { global: { stubs: { RouterLink: true } } })
  await flushPromises()
  const button = (label) => wrapper.findAll('button').find((b) => b.text().includes(label))
  await button('保存目标').trigger('click')
  await vi.waitFor(() => expect(wrapper.text()).toContain('目标已保存'))
  expect((await db.kv.get('learning-settings')).value.examPlan.subjects).toEqual(targets)
  await button('预览分科任务').trigger('click')
  expect(await db.tasks.count()).toBe(0)
  const choices = wrapper.findAll('.proposal input')
  expect(wrapper.findAll('.subject-coverage')).toHaveLength(2)
  const count = choices.length - 1
  expect(count).toBeGreaterThan(0)
  await choices[0].setValue(false)
  await button('添加选中').trigger('click')
  await vi.waitFor(() => expect(tasks.list).toHaveLength(count))
  expect(await db.tasks.count()).toBe(count)
  expect(await db.outbox.count()).toBe(count + 1)
  await expect(tasks.addWeeklyPlan([tasks.list[0]], taskSnapshot([]), todayKey())).rejects.toThrow(
    '已变化',
  )
  const duplicate = { subjectId: 'x', scheduledDay: todayKey(), title: '重复' }
  await expect(
    tasks.addWeeklyPlan([duplicate, duplicate], taskSnapshot(tasks.list), todayKey()),
  ).rejects.toThrow('同科')
  expect(await db.tasks.count()).toBe(count)
  expect(await db.outbox.count()).toBe(count + 1)
})

it('切换目标院校后核对旧分数，保存的零预算不回填为每日目标', async () => {
  await activateAccount(6812)
  useAuthStore().user = { id: 6812, target_school: 'new', daily_goal_min: 90 }
  useSubjectsStore().list = active
  vi.spyOn(http, 'get').mockResolvedValue(papers)
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
  const settings = useLearningSettingsStore()
  settings.value.examPlan = { schoolKey: 'old', major: '计算机', subjects: targets }
  wrapper = mount(ExamPlanView, { global: { stubs: { RouterLink: true } } })
  await flushPromises()
  const button = (label) => wrapper.findAll('button').find((b) => b.text().includes(label))
  expect(wrapper.get('.control input[type=number]').element.value).toBe('0')
  await button('预览分科任务').trigger('click')
  expect(wrapper.get('[role=alert]').text()).toContain('院校已更换')
  await button('保存目标').trigger('click')
  await vi.waitFor(() => expect(wrapper.text()).toContain('目标已保存'))
  expect(settings.value.examPlan.schoolKey).toBe('new')
  await button('预览分科任务').trigger('click')
  expect(wrapper.get('[role=alert]').text()).toContain('可用的学习时间')
  expect(await db.tasks.count()).toBe(0)
})

it('同科同章掌握后不再推荐旧失分，后续新失分重新纳入', () => {
  const time = Date.parse('2026-12-01T12:00:00Z')
  const known = [{ subjectId: 'm', chapter: '极限', mastered: 1, history: [{ at: time }] }]
  const paper = { ...papers[1], weak_point: '极限' }
  const topic = (ms) =>
    assessSubjects(
      targets,
      active,
      known,
      [{ ...paper, created_at: new Date(ms).toISOString() }],
      time + 100,
    )[0].topic
  expect(topic(time)).toBe('')
  expect(topic(time + 1)).toBe('极限')
})

it('周计划逐科解释已有任务、原排期、剩余时间与每日三项上限', () => {
  const extra = ['a', 'b', 'c', 'd'].map((id) => ({ id, name: id, weight: 1 }))
  const rows = [
    { subjectId: 'm', dueDate: options.today, done: true },
    { subjectId: 'e', originalScheduledDay: options.today, weeklyPractice: true },
  ]
  const first = (budget) =>
    weeklyPlan({
      ...options,
      budget,
      subjects: [...subjects, ...extra],
      tasks: rows,
    })[0]
  expect(first(120).coverage.map((s) => s.reason)).toEqual([
    'existing_task',
    'original_slot',
    'suggested',
    'suggested',
    'suggested',
    'daily_limit',
  ])
  expect(first(5).coverage.at(-1).reason).toBe('insufficient_time')
})

it('另一标签完成计时后旧预览不得写入任务或同步队列', async () => {
  await activateAccount(6820)
  try {
    const today = todayKey()
    const snapshot = taskSnapshot([], [], today)
    await db.sessions.add({
      id: 'worked',
      status: 'done',
      date: today,
      subjectId: 'm',
      actualSec: 600,
    })
    const item = { title: '阅读', subjectId: 'e', scheduledDay: today, estimatedMin: 15 }
    await expect(useTasksStore().addWeeklyPlan([item], snapshot, today)).rejects.toThrow('重新预览')
    expect(await db.tasks.count()).toBe(0)
    expect(await db.outbox.count()).toBe(0)
  } finally {
    await db.delete()
    await activateAccount(null)
  }
})

it('旧任务成果确认不能覆盖其他标签刚保存的标准或完成时间', async () => {
  await activateAccount(6821)
  try {
    const tasks = useTasksStore()
    const item = await tasks.add({ title: '错题重做', subjectId: 'm', acceptCriteria: '写步骤' })
    await db.tasks.update(item.id, { acceptCriteria: '写步骤并复核' })
    const before = await db.outbox.toArray()
    await expect(tasks.toggle(item.id)).rejects.toThrow('已变化')
    expect((await db.tasks.get(item.id)).done).toBe(0)
    await db.tasks.update(item.id, { done: 1, doneAt: 1234 })
    await expect(tasks.toggle(item.id)).rejects.toThrow('已变化')
    expect((await db.tasks.get(item.id)).doneAt).toBe(1234)
    expect(await db.outbox.toArray()).toEqual(before)
  } finally {
    await db.delete()
    await activateAccount(null)
  }
})

it('跨科计时保留今日投入，不抵扣其他科目任务', async () => {
  const { useTimerStore } = await import('../src/features/study/stores/timer')
  const timer = useTimerStore()
  const tasks = useTasksStore()
  tasks.list = [{ id: 'lang', subjectId: 'e', estimatedMin: 20 }]
  timer.sessions = [
    {
      id: 'math',
      taskId: 'lang',
      status: 'done',
      subjectId: 'm',
      date: useClockStore().today,
      actualSec: 600,
    },
  ]
  expect(timer.todayMin).toBe(10)
  expect(timer.taskSeconds.lang || 0).toBe(0)
})
