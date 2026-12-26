// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { afterEach, expect, it, vi } from 'vitest'
import { activateAccount, activeAccountId, db } from '../src/platform/db'
import { useAppStore } from '../src/app/stores/app'
import { useAuthStore } from '../src/features/account/stores/auth'
import { useTimerStore } from '../src/features/study/stores/timer'
import MeView from '../src/features/account/pages/MeView.vue'
import SettingsCategoryView from '../src/features/account/pages/SettingsCategoryView.vue'

const userId = 734
const today = '2026-12-06'
let wrapper

async function openProfile(path) {
  wrapper?.unmount()
  const pinia = createPinia()
  setActivePinia(pinia)
  useAuthStore(pinia).user = { id: userId, daily_goal_min: 60, nickname: '测试账号' }
  await useTimerStore(pinia).load()

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/me', component: MeView },
      { path: '/me/:category', component: SettingsCategoryView },
      { path: '/:pathMatch(.*)*', component: { template: '<div />' } },
    ],
  })
  await router.push(path)
  wrapper = mount(RouterView, { global: { plugins: [pinia, router] } })
  await flushPromises()
  return router
}

function expectGoal(rate, fill) {
  const goal = wrapper.get('.profile-card .today-goal')
  expect(goal.get('small').text()).toBe(`${rate}% · 目标 1 小时`)
  const track = goal.get('[role="progressbar"]')
  expect(track.attributes('aria-label')).toBe('今日专注目标完成进度')
  expect(track.attributes('aria-valuemin')).toBe('0')
  expect(track.attributes('aria-valuemax')).toBe('100')
  expect(track.attributes('aria-valuenow')).toBe(String(fill))
  expect(track.get('span').element.style.width).toBe(`${fill}%`)
  if (rate > 100) expect(track.attributes('aria-valuetext')).toBe(`${rate}%`)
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

it('当前账号未选梦校时，名片与设置不显示设备上旧账号的记录', async () => {
  await activateAccount(userId)
  const router = await openProfile('/me')
  const auth = useAuthStore()
  const app = useAppStore()
  app.dreamSchool = 'pku'
  await flushPromises()
  expect(wrapper.get('.school-chip').text()).toBe('选择你的梦校')

  await router.push('/me/content')
  await flushPromises()
  const schoolRow = wrapper.findAll('button.row').find((row) => row.text().includes('我的梦校'))
  expect(schoolRow.get('.row-val').text()).toBe('尚未选择梦校')

  auth.user = { ...auth.user, target_school: 'tsinghua' }
  await flushPromises()
  expect(schoolRow.get('.row-val').text()).toBe('清华')
  await router.push('/me/account')
  await flushPromises()
  expect(wrapper.get('.school-chip').text()).toContain('清华大学')
})

it.each([
  { minutes: 0, rate: 0, fill: 0 },
  { minutes: 29 / 60, rate: 1, fill: 1 },
  { minutes: 30, rate: 50, fill: 50 },
  { minutes: 60, rate: 100, fill: 100 },
  { minutes: 72, rate: 120, fill: 100 },
])(
  '两处名片重开前后，今日 $minutes 分钟显示 $rate%、填充 $fill%',
  async ({ minutes, rate, fill }) => {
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

    const router = await openProfile('/me')
    expect(useTimerStore().todayMin).toBe(minutes)
    expectGoal(rate, fill)
    await router.push('/me/account')
    await flushPromises()
    expectGoal(rate, fill)

    await openProfile('/me/account')
    expect(useTimerStore().todayMin).toBe(minutes)
    expectGoal(rate, fill)
    expect(await db.sessions.orderBy('id').toArray()).toEqual(before)
    expect(await db.outbox.count()).toBe(0)
  },
)
