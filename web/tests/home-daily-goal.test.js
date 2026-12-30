// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { afterEach, expect, it, vi } from 'vitest'
import { activateAccount, activeAccountId, db } from '../src/db'
import { useAuthStore } from '../src/stores/auth'
import { useTimerStore } from '../src/stores/timer'
import DesktopNav from '../src/components/DesktopNav.vue'
import HomeView from '../src/views/HomeView.vue'

const userId = 733
const today = '2026-12-06'
let wrapper

async function openHome(goalMinutes = 60) {
  wrapper?.unmount()
  const pinia = createPinia()
  setActivePinia(pinia)
  useAuthStore(pinia).user = { id: userId, daily_goal_min: goalMinutes }
  await useTimerStore(pinia).load()

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: HomeView },
      { path: '/:pathMatch(.*)*', component: { template: '<div />' } },
    ],
  })
  await router.push('/')
  wrapper = mount(
    { components: { DesktopNav, RouterView }, template: '<DesktopNav /><RouterView />' },
    {
      global: { plugins: [pinia, router], stubs: { SchoolHero: true, TimeNodesHome: true } },
    },
  )
  await flushPromises()
}

function expectDailyGoal(rate, fill) {
  expect(wrapper.get('.goal-card').text()).toContain(`(${rate}%)`)
  const track = wrapper.get('.goal-card [role="progressbar"][aria-label="今日目标完成进度"]')
  expect(track.attributes('aria-valuemin')).toBe('0')
  expect(track.attributes('aria-valuemax')).toBe('100')
  expect(track.attributes('aria-valuenow')).toBe(String(fill))
  expect(track.get('span').element.style.width).toBe(`${fill}%`)
  if (rate > 100) expect(track.attributes('aria-valuetext')).toBe(`${rate}%`)
  const sidebar = wrapper.get('.desktop-progress-card')
  expect(sidebar.get('strong').text()).toBe(`${rate}%`)
  expect(sidebar.get('[role="progressbar"]').attributes('aria-valuenow')).toBe(String(fill))
}

afterEach(async () => {
  wrapper?.unmount()
  wrapper = undefined
  if (activeAccountId() === userId) {
    await db.delete()
    await activateAccount(null)
  }
  vi.useRealTimers()
})

it.each([
  { goal: null, label: '目标待设置' },
  { goal: 0, label: '休息日' },
])('首页区分 $label，不制造进度百分比', async ({ goal, label }) => {
  await activateAccount(userId)
  await openHome(goal)

  const card = wrapper.get('.goal-card')
  expect(card.text()).toContain(label)
  expect(card.find('[role="progressbar"]').exists()).toBe(false)
  const sidebar = wrapper.get('.desktop-progress-card')
  expect(sidebar.text()).toContain(label)
  expect(sidebar.find('[role="progressbar"]').exists()).toBe(false)
})

it.each([
  { minutes: 0, rate: 0, fill: 0 },
  { minutes: 30, rate: 50, fill: 50 },
  { minutes: 60, rate: 100, fill: 100 },
  { minutes: 72, rate: 120, fill: 100 },
])('首页重开前后，今日 $minutes 分钟显示 $rate%、填充 $fill%', async ({ minutes, rate, fill }) => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(`${today}T12:00:00+08:00`))
  await activateAccount(userId)
  const valid = minutes
    ? [
        {
          id: 'valid',
          date: today,
          mode: 'timer',
          plannedMin: minutes,
          actualSec: minutes * 60,
          status: 'done',
        },
      ]
    : []
  await db.sessions.bulkAdd([
    ...valid,
    { id: 'conflict', date: today, actualSec: 1200, status: 'done', conflict_flag: true },
    { id: 'invalid', date: today, actualSec: 1800, status: 'done', validation_issue: 'invalid' },
    { id: 'yesterday', date: '2026-12-05', actualSec: 3600, status: 'done' },
  ])
  const before = await db.sessions.orderBy('id').toArray()

  await openHome()
  expect(useTimerStore().todayMin).toBe(minutes)
  expectDailyGoal(rate, fill)

  await openHome()
  expect(useTimerStore().todayMin).toBe(minutes)
  expectDailyGoal(rate, fill)
  expect(await db.sessions.orderBy('id').toArray()).toEqual(before)
  expect(await db.outbox.count()).toBe(0)
})

it.each([
  [1, '1 分钟'],
  [95, '1 小时 35 分'],
  [1440, '24 小时'],
])('首页按分钟显示 %i 分钟目标', async (minutes, label) => {
  await activateAccount(userId)
  await openHome(minutes)
  expect(wrapper.get('.goal-card').text()).toContain(`0 分钟 / ${label} (0%)`)
  expectDailyGoal(0, 0)
  expect(await db.outbox.count()).toBe(0)
})
