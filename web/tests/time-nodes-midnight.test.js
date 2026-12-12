// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi } from 'vitest'
import TimeNodesHome from '../src/components/TimeNodesHome.vue'
import { useClockStore } from '../src/stores/clock'
import { useTimerStore } from '../src/stores/timer'
import { dayKey, diffDayKeys } from '../src/utils/date'
import HomeView from '../src/views/HomeView.vue'
vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))
vi.mock('../src/stores/auth', () => ({
  useAuthStore: () => ({ user: { exam_date: '2026-10-30' } }),
}))
vi.mock('../src/stores/timeNodes', () => ({
  useTimeNodesStore: () => ({
    load: vi.fn().mockResolvedValue(),
    list: [
      {
        id: 'exam',
        value: {
          node_name: '模拟考试',
          target_date: '2026-10-30',
          show_on_home: true,
          custom_msg: '',
        },
      },
      {
        id: 'duplicate',
        value: {
          node_name: '考研初试',
          target_date: '2026-10-30',
          show_on_home: true,
          custom_msg: '',
        },
      },
      {
        id: 'hidden',
        value: {
          node_name: '内部提醒',
          target_date: '2026-10-30',
          show_on_home: false,
          custom_msg: '',
        },
      },
    ],
  }),
}))
it('跨北京时间午夜刷新倒计时与今日专注，首页只展示选中的附加节点', async () => {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(new Date('2026-10-29T15:59:59Z'))
  const clock = useClockStore()
  clock.start()
  const timer = useTimerStore()
  timer.loaded = true
  timer.sessions = [{ id: 'session', date: '2026-10-29', status: 'done', actualSec: 1500 }]
  const home = mount(HomeView, {
    global: { stubs: { SchoolHero: true, RouterLink: { template: '<a><slot/></a>' } } },
  })
  try {
    await flushPromises()
    function expectPrimaryHome() {
      expect(home.element.firstElementChild.getAttribute('aria-label')).toBe('校园风景轮播')
      const tasks = home.get('section[aria-label="今日任务"]')
      expect(tasks.get('h2').text()).toBe('今日任务')
      expect(tasks.get('a[to="/tasks"]').text()).toContain('全部')
      expect(tasks.element.closest('details:not([open]),[hidden],[inert]')).toBeNull()
      expect(tasks.isVisible()).toBe(true)
    }
    expectPrimaryHome()
    const nodes = home.getComponent(TimeNodesHome)
    expect(nodes.get('strong').text()).toBe('还有 1 天')
    expect(home.get('.today-overview').get('strong').text()).toBe('25')
    await vi.advanceTimersByTimeAsync(16000)
    await flushPromises()
    expect(nodes.get('strong').text()).toBe('还有 0 天')
    expect(nodes.text()).toContain('模拟考试')
    expect(nodes.text()).not.toMatch(/考研初试|内部提醒/)
    expect(home.get('.exam-strip').text()).toContain('还有 0 天')
    expect(home.get('.today-overview').get('strong').text()).toBe('0')
    expect(home.get('.home-week').text()).toContain('近 7 天专注')
    expectPrimaryHome()
  } finally {
    home.unmount()
    clock.stop()
    vi.useRealTimers()
  }
})
it('业务归日按北京时间，日期差不受设备夏令时影响', () => {
  expect(dayKey(new Date('2026-10-29T16:01:00Z'))).toBe('2026-10-30')
  expect(diffDayKeys('2026-03-08', '2026-03-09')).toBe(1)
})
