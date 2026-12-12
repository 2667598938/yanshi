// @vitest-environment happy-dom
// P1：首页倒计时更醒目（exam-strip 放大），且日期可在首页改、服务端落库。
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { diffDayKeys } from '../src/utils/date'

const mocks = vi.hoisted(() => ({ save: vi.fn(), push: vi.fn(), user: null }))
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: mocks.push }),
  useRoute: () => ({ query: {} }),
}))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ user: mocks.user }) }))
vi.mock('../src/stores/profile', () => ({ useProfileStore: () => ({ save: mocks.save }) }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))

import { useClockStore } from '../src/stores/clock'
import HomeView from '../src/views/HomeView.vue'

let wrapper
let pinia

beforeEach(() => {
  pinia = createPinia()
  setActivePinia(pinia)
  mocks.user = { id: 1, nickname: '研友', exam_date: '2026-11-06' }
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(new Date('2026-10-29T15:59:59Z'))
  const clock = useClockStore()
  clock.start()
})

afterEach(() => {
  wrapper?.unmount()
  try {
    useClockStore().stop()
  } catch {
    /* 已卸载 */
  }
  vi.useRealTimers()
})

async function render() {
  wrapper = mount(HomeView, {
    global: {
      plugins: [pinia],
      stubs: { SchoolHero: true, RouterLink: { template: '<a><slot/></a>' } },
    },
  })
  await flushPromises()
}

it('首页倒计时醒目显示天数，点修改可改日期并经 profile 保存', async () => {
  await render()
  const strip = wrapper.get('.exam-strip')
  expect(strip.text()).toContain(`还有 ${diffDayKeys('2026-10-29', '2026-11-06')} 天`)
  expect(wrapper.get('.exam-edit-btn').exists()).toBe(true)

  await wrapper.get('.exam-edit-btn').trigger('click')
  const input = wrapper.get('.exam-date-input')
  await input.setValue('2027-06-01')
  await wrapper.get('.exam-save-btn').trigger('click')
  await flushPromises()
  expect(mocks.save).toHaveBeenCalledExactlyOnceWith({ exam_date: '2027-06-01' })
})

it('改日期输入非法值时不保存', async () => {
  await render()
  await wrapper.get('.exam-edit-btn').trigger('click')
  await wrapper.get('.exam-date-input').setValue('2027-13-40')
  await wrapper.get('.exam-save-btn').trigger('click')
  await flushPromises()
  expect(mocks.save).not.toHaveBeenCalled()
})

it('账号日期未知时只显示设置入口，输入框不会预填默认日期', async () => {
  mocks.user.exam_date = null
  await render()
  const strip = wrapper.get('.exam-strip')
  expect(strip.text()).toContain('初试日期未设置')
  expect(strip.find('strong').exists()).toBe(false)
  expect(wrapper.get('.exam-edit-btn').text()).toBe('设置')

  await wrapper.get('.exam-edit-btn').trigger('click')
  expect(wrapper.get('.exam-date-input').element.value).toBe('')
})

it('首页首区与倒计时共用响应式容器，每日任务可直接操作且只有一份', async () => {
  await render()
  const banner = wrapper.get('.home-campus-banner')
  expect(wrapper.get('.home-layout').element.firstElementChild).toBe(banner.element)
  expect(wrapper.findAll('.home-campus-banner')).toHaveLength(1)
  const hero = wrapper.get('.unbound-hero-grid')
  expect(hero.get('.focus-card').element.parentElement).toBe(hero.element)
  expect(hero.get('.exam-strip').element.parentElement).toBe(hero.get('.home-study-side').element)
  const tasks = wrapper.get('.today-tasks')
  expect(tasks.element.closest('details')).toBeNull()
  expect(tasks.element.parentElement).toBe(hero.element)
  expect(hero.element.children[0]).toBe(hero.get('.focus-card').element)
  expect(hero.element.children[1]).toBe(tasks.element)
  expect(wrapper.findAll('input[aria-label="新任务"]')).toHaveLength(1)
  expect(tasks.get('form').exists()).toBe(true)
})

it('今日任务入口有独立的可访问名称，仍指向完整任务页', async () => {
  await render()
  const all = wrapper.get('.today-tasks a[to="/tasks"]')
  expect(all.attributes('aria-label')).toMatch(/^查看全部任务（\d+ 项）$/)
  expect(all.element.closest('details:not([open])')).toBeNull()
})
