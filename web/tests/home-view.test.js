// @vitest-environment happy-dom
// P1：首页倒计时更醒目（exam-strip 放大），且日期可在首页改、服务端落库。
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { diffDayKeys } from '../src/shared/utils/date'

const mocks = vi.hoisted(() => ({ save: vi.fn(), push: vi.fn(), user: null }))
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: mocks.push }),
  useRoute: () => ({ query: {} }),
}))
vi.mock('../src/features/account/stores/auth', () => ({ useAuthStore: () => ({ user: mocks.user }) }))
vi.mock('../src/features/account/stores/profile', () => ({ useProfileStore: () => ({ save: mocks.save }) }))
vi.mock('../src/shared/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))

import { useClockStore } from '../src/shared/stores/clock'
import HomeView from '../src/features/study/pages/HomeView.vue'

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

it('T76 首页单独展示本人全局寄语', async () => {
  mocks.user.custom_motto = '把每次复习都写进计划'
  await render()
  expect(wrapper.text()).toContain(mocks.user.custom_motto)
})
