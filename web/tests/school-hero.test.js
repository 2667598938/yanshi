// @vitest-environment happy-dom
// P1 最终版：首页第一屏最醒目的是自己的梦校风景（只轮当前梦校的图），
// 倒计时在下方 exam-strip 同屏显示；不再跨校切换。
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({ save: vi.fn(), push: vi.fn(), profileValue: {} }))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: mocks.push }), useRoute: () => ({ query: {} }) }))
vi.mock('../src/api', () => ({ schoolApi: { list: vi.fn() } }))
vi.mock('../src/db', () => {
  const db = { kv: { get: vi.fn(), put: vi.fn() } }
  return { db, activeAccountId: () => null, localAccountScope: () => ({ db, isCurrent: () => true, assertCurrent() {} }) }
})
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
vi.mock('../src/stores/profile', () => ({ useProfileStore: () => ({ save: mocks.save, value: mocks.profileValue }) }))
vi.mock('../src/components/SchoolBullets.vue', () => ({ default: { template: '<div />' } }))
vi.mock('../src/components/BlobImage.vue', () => ({
  default: {
    props: ['src'],
    template: '<img class="blob-image" :src="src" />',
  },
}))

import { schoolApi } from '../src/api'
import { db } from '../src/db'
import { useAuthStore } from '../src/stores/auth'
import { useAppStore } from '../src/stores/app'
import SchoolHero from '../src/components/SchoolHero.vue'

let wrapper
let pinia

const ROWS = [
  { key: 'fudan', name: '复旦大学', short: '复旦', logo_key: 'fu-logo', album_keys: ['fu-1', 'fu-2'],
    info: { color: '#0e419c', motto: '博学而笃志，切问而近思', city: '上海' } },
  { key: 'tsinghua', name: '清华大学', short: '清华', logo_key: 'ts-logo', album_keys: ['ts-1', 'ts-2'],
    info: { color: '#7c3aed', motto: '自强不息，厚德载物', city: '北京' } },
]

function setUser(user) {
  useAuthStore().user = user
}

async function render() {
  wrapper = mount(SchoolHero, { global: { plugins: [pinia] } })
  await flushPromises()
  await flushPromises()
}

beforeEach(() => {
  localStorage.clear()
  pinia = createPinia()
  setActivePinia(pinia)
  vi.useFakeTimers()
  vi.setSystemTime(new Date('2026-10-27T12:00:00'))
  schoolApi.list.mockResolvedValue(ROWS)
  db.kv.get.mockResolvedValue(undefined)
  db.kv.put.mockResolvedValue(undefined)
})

afterEach(() => {
  wrapper?.unmount()
  vi.useRealTimers()
})

it('首页主视觉是当前梦校的风景，只在梦校相册内轮播，不切到别的学校', async () => {
  setUser({ id: 1, target_school: 'fudan', exam_date: '2027-12-25' })
  await render()

  expect(wrapper.get('.seal').attributes('src')).toBe('fu-logo')
  expect(wrapper.get('.hero-bg').attributes('src')).toBe('fu-1')
  expect(wrapper.text()).toContain('复旦大学')
  expect(wrapper.text()).not.toContain('清华大学')
  expect(wrapper.find('.school-strip').exists()).toBe(false)
  expect(wrapper.findAll('.album-dot')).toHaveLength(2)
  expect(wrapper.get('.album-count').text()).toBe('校园图 1 / 2')

  await vi.advanceTimersByTimeAsync(5000)
  await flushPromises()
  expect(wrapper.get('.hero-bg').attributes('src')).toBe('fu-2')
  expect(wrapper.get('.album-count').text()).toBe('校园图 2 / 2')
  expect(wrapper.text()).not.toContain('清华大学')

  // 手动切图后暂停自动轮播
  await wrapper.findAll('.album-dot')[0].trigger('click')
  expect(wrapper.get('.hero-bg').attributes('src')).toBe('fu-1')
  await vi.advanceTimersByTimeAsync(5000)
  expect(wrapper.get('.hero-bg').attributes('src')).toBe('fu-1')
})

it('梦校只有一张图时静态展示，不强行轮播', async () => {
  schoolApi.list.mockResolvedValue([
    { key: 'fudan', name: '复旦大学', short: '复旦', logo_key: 'fu-logo', album_keys: ['fu-1'],
      info: { color: '#0e419c', motto: '博学而笃志，切问而近思', city: '上海' } },
  ])
  setUser({ id: 1, target_school: 'fudan', exam_date: '2027-12-25' })
  await render()

  expect(wrapper.get('.hero-bg').attributes('src')).toBe('fu-1')
  expect(wrapper.find('.album-dots').exists()).toBe(false)
  await vi.advanceTimersByTimeAsync(15000)
  await flushPromises()
  expect(wrapper.get('.hero-bg').attributes('src')).toBe('fu-1')
})

it('没选梦校时不默认显示别人的学校，先引导选梦校', async () => {
  setUser({ id: 1, target_school: '', exam_date: '2027-12-25' })
  await render()

  expect(wrapper.text()).toContain('选你的梦校')
  expect(wrapper.text()).not.toContain('复旦大学')
  expect(wrapper.text()).not.toContain('清华大学')
  expect(wrapper.find('.hero-bg').exists()).toBe(false)

  await wrapper.get('.pick-dream-btn').trigger('click')
  expect(mocks.push).toHaveBeenCalledWith('/dream-wall')
})

it('图上不再压弹幕与“我的梦校”标签，信息在图下实底卡片区', async () => {
  setUser({ id: 1, target_school: 'fudan', exam_date: '2027-12-25' })
  await render()

  expect(wrapper.find('.school-bullets').exists()).toBe(false)
  expect(wrapper.find('.dream-tag').exists()).toBe(false)
  expect(wrapper.text()).toContain('复旦大学')
  expect(wrapper.text()).toContain('博学而笃志，切问而近思')
  expect(wrapper.text()).toContain('上海')
})

it('“设为梦校”把当前学校写进个人 target_school', async () => {
  setUser({ id: 1, target_school: 'fudan', exam_date: '2027-12-25' })
  await render()

  await wrapper.get('.hero-primary-btn').trigger('click')
  await flushPromises()
  expect(mocks.save).toHaveBeenCalledExactlyOnceWith({ target_school: 'fudan' })
})

it('“收起梦校”按钮长在梦校卡自身上，点后收起', async () => {
  setUser({ id: 1, target_school: 'fudan', exam_date: '2027-12-25' })
  await render()

  expect(useAppStore().heroCollapsed).toBe(false)
  await wrapper.get('.hero-collapse-btn').trigger('click')
  expect(useAppStore().heroCollapsed).toBe(true)
})
