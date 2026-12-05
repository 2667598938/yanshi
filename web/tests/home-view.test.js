// @vitest-environment happy-dom
vi.mock('../src/components/SiteAnnouncements.vue', () => ({ default: { template: '<div />' } }))
// P1：首页倒计时更醒目（exam-strip 放大），且日期可在首页改、服务端落库。
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { diffDayKeys } from '../src/utils/date'

const mocks = vi.hoisted(() => ({ save: vi.fn(), push: vi.fn() }))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: mocks.push }), useRoute: () => ({ query: {} }) }))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ user: { id: 1, nickname: '研友', exam_date: '2026-11-06' } }) }))
vi.mock('../src/stores/profile', () => ({ useProfileStore: () => ({ save: mocks.save }) }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))

import { useClockStore } from '../src/stores/clock'
import HomeView from '../src/views/HomeView.vue'

let wrapper
let pinia

beforeEach(() => {
  pinia = createPinia()
  setActivePinia(pinia)
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(new Date('2026-10-29T15:59:59Z'))
  const clock = useClockStore()
  clock.start()
})

afterEach(() => {
  wrapper?.unmount()
  try { useClockStore().stop() } catch { /* 已卸载 */ }
  vi.useRealTimers()
})

async function render() {
  wrapper = mount(HomeView, { global: { plugins: [pinia], stubs: { SchoolHero: true, RouterLink: { template: '<a><slot/></a>' } } } })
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
