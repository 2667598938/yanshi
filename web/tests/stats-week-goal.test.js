// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { useAuthStore } from '../src/features/account/stores/auth'
import { useClockStore } from '../src/shared/stores/clock'
import { useTimerStore } from '../src/features/study/stores/timer'
import StatsView from '../src/features/study/pages/StatsView.vue'

it.each([
  { minutes: 0, actual: '0 分钟', rate: 0, fill: 0 },
  { minutes: 210, actual: '3 小时 30 分', rate: 50, fill: 50 },
  { minutes: 420, actual: '7 小时', rate: 100, fill: 100 },
  { minutes: 504, actual: '8 小时 24 分', rate: 120, fill: 100 },
])(
  '本周有效专注 $minutes 分钟，显示 $rate%，图形填充 $fill%',
  async ({ minutes, actual, rate, fill }) => {
    const pinia = createPinia()
    setActivePinia(pinia)
    useClockStore(pinia).today = '2026-12-03'
    useAuthStore(pinia).user = { id: 732, daily_goal_min: 60 }
    const currentWeek = minutes
      ? ['2026-11-30', '2026-12-01', '2026-12-02'].map((date) => ({
          id: date,
          date,
          status: 'done',
          actualSec: (minutes * 60) / 3,
        }))
      : []
    useTimerStore(pinia).sessions = [
      ...currentWeek,
      { id: 'earlier', date: '2026-11-29', status: 'done', actualSec: 1200 },
      { id: 'future', date: '2026-12-04', status: 'done', actualSec: 1800 },
      { id: 'conflict', date: '2026-12-02', status: 'done', actualSec: 3600, conflict_flag: true },
      {
        id: 'invalid',
        date: '2026-12-02',
        status: 'done',
        actualSec: 3600,
        validation_issue: 'invalid',
      },
    ]
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/stats', component: StatsView },
        { path: '/:pathMatch(.*)*', component: { template: '<div />' } },
      ],
    })
    await router.push('/stats')
    const wrapper = mount(StatsView, { global: { plugins: [pinia, router] } })
    try {
      expect(wrapper.get('.goal-num').text()).toBe(`${actual} / 7 小时`)
      expect(wrapper.get('.goal-fill').element.style.width).toBe(`${fill}%`)
      expect(wrapper.get('.goal-ring').element.style.background).toContain(`${fill * 3.6}deg`)
      expect(wrapper.get('.ring-inner').text()).toBe(`${rate}%`)
    } finally {
      wrapper.unmount()
    }
  },
)

it('没有每日目标时继续显示真实本周时长，不推算目标和完成率', async () => {
  const pinia = createPinia()
  setActivePinia(pinia)
  useClockStore(pinia).today = '2026-12-03'
  useAuthStore(pinia).user = { id: 732, daily_goal_min: null }
  useTimerStore(pinia).sessions = [
    { id: 'focus', date: '2026-12-01', status: 'done', actualSec: 1800 },
  ]
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/stats', component: StatsView },
      { path: '/:pathMatch(.*)*', component: { template: '<div />' } },
    ],
  })
  await router.push('/stats')
  const wrapper = mount(StatsView, { global: { plugins: [pinia, router] } })
  try {
    expect(wrapper.get('.goal-num').text()).toBe('30 分钟')
    expect(wrapper.get('.goal-note').text()).toBe('未设置每日目标')
    expect(wrapper.find('.goal-ring').exists()).toBe(false)
  } finally {
    wrapper.unmount()
  }
})
