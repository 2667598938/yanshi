// @vitest-environment happy-dom
// P1 最终版：首页第一屏最醒目的是自己的梦校风景（只轮当前梦校的图），
// 倒计时在下方 exam-strip 同屏显示；不再跨校切换。
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({ save: vi.fn(), push: vi.fn(), profileValue: {} }))
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: mocks.push }),
  useRoute: () => ({ query: {} }),
}))
vi.mock('../src/api', () => ({ schoolApi: { list: vi.fn() } }))
vi.mock('../src/db', () => {
  const db = { kv: { get: vi.fn(), put: vi.fn() } }
  return {
    db,
    activeAccountId: () => null,
    localAccountScope: () => ({ db, isCurrent: () => true, assertCurrent() {} }),
  }
})
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
vi.mock('../src/stores/profile', () => ({
  useProfileStore: () => ({ save: mocks.save, value: mocks.profileValue }),
}))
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
import { useSchoolsStore } from '../src/stores/schools'
import SchoolHero from '../src/components/SchoolHero.vue'

let wrapper
let pinia

const ROWS = [
  {
    key: 'fudan',
    name: '复旦大学',
    short: '复旦',
    logo_key: 'fu-logo',
    album_keys: ['fu-1', 'fu-2'],
    info: { color: '#0e419c', motto: '博学而笃志，切问而近思', city: '上海' },
  },
  {
    key: 'tsinghua',
    name: '清华大学',
    short: '清华',
    logo_key: 'ts-logo',
    album_keys: ['ts-1', 'ts-2'],
    info: { color: '#7c3aed', motto: '自强不息，厚德载物', city: '北京' },
  },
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
    {
      key: 'fudan',
      name: '复旦大学',
      short: '复旦',
      logo_key: 'fu-logo',
      album_keys: ['fu-1'],
      info: { color: '#0e419c', motto: '博学而笃志，切问而近思', city: '上海' },
    },
  ])
  setUser({ id: 1, target_school: 'fudan', exam_date: '2027-12-25' })
  await render()

  expect(wrapper.get('.hero-bg').attributes('src')).toBe('fu-1')
  expect(wrapper.find('.album-dots').exists()).toBe(false)
  await vi.advanceTimersByTimeAsync(15000)
  await flushPromises()
  expect(wrapper.get('.hero-bg').attributes('src')).toBe('fu-1')
})

it('初试日期未知时仍展示梦校相册，不显示默认初试倒计时', async () => {
  setUser({ id: 1, target_school: 'fudan', exam_date: null })
  await render()
  expect(wrapper.get('.hero-bg').attributes('src')).toBe('fu-1')
  expect(wrapper.find('.hero-count-main').exists()).toBe(false)
})

it('没选梦校时可直接选择并确认，保存到本人资料', async () => {
  setUser({ id: 1, target_school: '', exam_date: '2027-12-25' })
  await render()

  expect(wrapper.text()).toContain('选你的梦校')
  expect(wrapper.text()).not.toContain('复旦大学')
  expect(wrapper.text()).not.toContain('清华大学')
  expect(wrapper.find('.hero-bg').exists()).toBe(false)

  await wrapper.get('.pick-dream-btn').trigger('click')
  await wrapper.get('select').setValue('tsinghua')
  expect(mocks.save).not.toHaveBeenCalled()
  mocks.save.mockImplementationOnce(async (patch) => Object.assign(useAuthStore().user, patch))
  await wrapper.get('.hero-dream-picker').trigger('submit')
  await flushPromises()
  expect(mocks.save).toHaveBeenCalledWith({ target_school: 'tsinghua' })
  expect(wrapper.get('.hero-bg').attributes('src')).toBe('ts-1')
})

it('缺少校园照的梦校不显示插画、校徽或其他院校的照片', async () => {
  setUser({ id: 1, target_school: 'njust' })
  schoolApi.list.mockResolvedValue([
    ...ROWS,
    {
      key: 'njust',
      name: '南京理工大学',
      logo_key: 'seal-only',
      album_keys: ['seal-only', 'data:image/svg+xml;utf8,old', 'placeholder.svg'],
    },
  ])
  await render()
  expect(wrapper.find('.hero-bg').exists()).toBe(false)
  expect(wrapper.find('.album-dots').exists()).toBe(false)
  expect(wrapper.text()).toContain('相册暂无照片')
  await wrapper.get('.school-name').trigger('click')
  expect(mocks.push).toHaveBeenCalledWith('/dream-wall')
})

it('补齐照片后只展示本校相册，去掉校徽和重复项', async () => {
  setUser({ id: 1, target_school: 'njust' })
  schoolApi.list.mockResolvedValue([
    ...ROWS,
    {
      key: 'njust',
      name: '南京理工大学',
      logo_key: 'nj-seal',
      album_keys: ['nj-seal', 'nj-1', 'nj-1', 'nj-2'],
    },
  ])
  await render()
  expect(wrapper.get('.hero-bg').attributes('src')).toBe('nj-1')
  expect(wrapper.findAll('.album-dot')).toHaveLength(2)
  expect(wrapper.text()).not.toContain('照片待补')
  await wrapper.get('[aria-label="下一张校园图"]').trigger('click')
  expect(wrapper.get('.hero-bg').attributes('src')).toBe('nj-2')
})

it('内置学校仅回退到本校原有照片，断网时不生成缺失图片', async () => {
  schoolApi.list.mockResolvedValue([])
  setUser({ id: 1, target_school: 'fudan' })
  await render()
  expect(wrapper.get('.hero-bg').attributes('src')).toContain('view-fudan')
  setUser({ id: 1, target_school: 'njust' })
  await flushPromises()
  expect(wrapper.find('.hero-bg').exists()).toBe(false)
  expect(wrapper.find('.seal').exists()).toBe(false)
})

it('同校撤图即移除可见层，即使正在加载的下一张没有变化且最终失败', async () => {
  setUser({ id: 1, target_school: 'fudan' })
  await render()
  const old = wrapper.get('.hero-bg')
  await old.trigger('load')
  await wrapper.findAll('.album-dot')[1].trigger('click')
  expect(wrapper.get('.is-shown img').attributes('src')).toBe('fu-1')
  useSchoolsStore().setRows([{ ...ROWS[0], album_keys: ['fu-3', 'fu-2'] }])
  await flushPromises()
  await wrapper.get('img[src="fu-2"]').trigger('error')
  await old.trigger('load')
  expect(wrapper.find('.hero-bg').exists()).toBe(false)
  await wrapper.get('.retry-photo').trigger('click')
  expect(wrapper.get('.hero-bg').attributes('src')).toBe('fu-2')
})

it('撤下正在加载的照片后忽略迟到事件，仍在相册的可见图保留', async () => {
  setUser({ id: 1, target_school: 'fudan' })
  await render()
  await wrapper.get('.hero-bg').trigger('load')
  await wrapper.findAll('.album-dot')[1].trigger('click')
  const pending = wrapper.get('img[src="fu-2"]')
  useSchoolsStore().setRows([{ ...ROWS[0], album_keys: ['fu-1'] }])
  await flushPromises()
  await pending.trigger('load')
  await pending.trigger('error')
  expect(wrapper.get('.is-shown img').attributes('src')).toBe('fu-1')
  expect(wrapper.find('.retry-photo').exists()).toBe(false)
})

it('同校相册从两张缩至一张时，撤图后加载失败也不复活旧图', async () => {
  setUser({ id: 1, target_school: 'fudan' })
  await render()
  await wrapper.get('.hero-bg').trigger('load')
  await wrapper.findAll('.album-dot')[1].trigger('click')
  useSchoolsStore().setRows([{ ...ROWS[0], album_keys: ['fu-2'] }])
  await flushPromises()
  expect(wrapper.find('img[src="fu-1"]').exists()).toBe(false)
  await wrapper.get('img[src="fu-2"]').trigger('error')
  expect(wrapper.find('.hero-bg').exists()).toBe(false)
  await wrapper.get('.retry-photo').trigger('click')
  await wrapper.get('img[src="fu-2"]').trigger('load')
  expect(wrapper.get('.is-shown img').attributes('src')).toBe('fu-2')
  expect(wrapper.find('.album-dots').exists()).toBe(false)
})
