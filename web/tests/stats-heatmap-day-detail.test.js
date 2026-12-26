// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { useClockStore } from '../src/shared/stores/clock'
import { useMistakesStore } from '../src/features/study/stores/mistakes'
import { useTasksStore } from '../src/features/study/stores/tasks'
import { useTimerStore } from '../src/features/study/stores/timer'
import StatsView from '../src/features/study/pages/StatsView.vue'

it('点击周热力图日期会切换当天的专注、任务和错题详情', async () => {
  const today = '2026-10-29'
  const yesterday = '2026-10-28'
  const earlier = '2026-10-27'
  const pinia = createPinia()
  setActivePinia(pinia)
  useClockStore(pinia).today = today

  // These fixtures already carry their learning dates; the test exercises day selection.
  useTimerStore(pinia).sessions = [
    { id: 'focus-today', date: today, actualSec: 2400, status: 'done', subjectId: 'math' },
    { id: 'focus-yesterday-1', date: yesterday, actualSec: 600, status: 'done', subjectId: 'math' },
    { id: 'focus-yesterday-2', date: yesterday, actualSec: 900, status: 'quit', subjectId: 'math' },
    { id: 'focus-earlier', date: earlier, actualSec: 3000, status: 'done', subjectId: 'math' },
  ]
  useTasksStore(pinia).list = [
    { id: 'task-today', dueDate: today, scheduledDay: yesterday, done: 0 },
    { id: 'task-yesterday-1', dueDate: yesterday, done: 1 },
    { id: 'task-yesterday-2', dueDate: yesterday, scheduledDay: today, done: 1 },
    { id: 'task-yesterday-3', dueDate: yesterday, done: 0 },
    { id: 'task-earlier', dueDate: earlier, done: 1 },
  ]
  useMistakesStore(pinia).list = [
    { id: 'mistake-today-1', sourceDate: today },
    { id: 'mistake-today-2', sourceDate: today },
    { id: 'mistake-yesterday', sourceDate: yesterday },
    { id: 'mistake-earlier', sourceDate: earlier },
  ]

  const linkDestination = { render: () => null }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/stats', component: StatsView },
      { path: '/tasks', component: linkDestination },
      { path: '/mistakes', component: linkDestination },
    ],
  })
  await router.push('/stats')
  const wrapper = mount(StatsView, { global: { plugins: [pinia, router] } })

  function expectDay(dateLabel, focus, tasks, mistakes) {
    const details = wrapper.get('.day-detail')
    expect(details.get('.dd-date').text()).toContain(dateLabel)
    expect(details.get('.dd-sum').text()).toBe(focus)
    expect(
      details.findAll('.dd-link').map((link) => link.text().replace(/\s+/g, ' ').trim()),
    ).toEqual([mistakes, tasks, '当天排期 1 项'])
  }

  function dayCell(label) {
    const cell = wrapper
      .findAll('.hm-week .wk-cell')
      .find((day) => day.get('.wk-date').text() === label)
    expect(cell).toBeDefined()
    return cell
  }

  try {
    const week = wrapper
      .findAll('#stats-heatmap .seg button')
      .find((button) => button.text() === '周')
    await week.trigger('click')
    expectDay(
      '2026/10/29',
      '40 分钟 · 1 次专注',
      '当天截止 1 项（0 项已完成）',
      '当天收录 2 道错题',
    )
    expect(wrapper.get('a[href="/tasks?schedule=2026-10-29"]').exists()).toBe(true)

    await dayCell('10/28').trigger('click')
    expectDay(
      '2026/10/28',
      '25 分钟 · 2 次专注',
      '当天截止 3 项（2 项已完成）',
      '当天收录 1 道错题',
    )
    expect(wrapper.get('a[href="/tasks?schedule=2026-10-28"]').exists()).toBe(true)

    await dayCell('10/29').trigger('click')
    expectDay(
      '2026/10/29',
      '40 分钟 · 1 次专注',
      '当天截止 1 项（0 项已完成）',
      '当天收录 2 道错题',
    )
  } finally {
    wrapper.unmount()
  }
})
