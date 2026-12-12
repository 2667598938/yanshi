// @vitest-environment happy-dom
// P1：梦校墙是放自己梦校的地方——墙上有倒计时；风景轮播只转当前梦校的图。
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { diffDayKeys } from '../src/utils/date'

const mocks = vi.hoisted(() => ({ push: vi.fn(), back: vi.fn() }))
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: mocks.push, back: mocks.back }),
  useRoute: () => ({ query: {} }),
}))
vi.mock('../src/api', () => ({
  schoolApi: { list: vi.fn() },
  inspirationApi: { bullets: vi.fn() },
}))
vi.mock('../src/db', () => {
  const db = { kv: { get: vi.fn(), put: vi.fn() } }
  return {
    db,
    activeAccountId: () => null,
    localAccountScope: () => ({ db, isCurrent: () => true, assertCurrent() {} }),
  }
})
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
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
import DreamWallView from '../src/views/DreamWallView.vue'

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

async function render() {
  wrapper = mount(DreamWallView, {
    attachTo: document.body,
    global: { plugins: [pinia], stubs: { Teleport: true } },
  })
  await flushPromises()
  await flushPromises()
}

function openSheet(schoolName) {
  const card = wrapper.findAll('.school-card').find((c) => c.text().includes(schoolName))
  return card.trigger('click')
}

beforeEach(() => {
  pinia = createPinia()
  setActivePinia(pinia)
  vi.useFakeTimers()
  vi.setSystemTime(new Date('2026-10-27T12:00:00+08:00'))
  schoolApi.list.mockResolvedValue(ROWS)
  db.kv.get.mockResolvedValue(undefined)
  db.kv.put.mockResolvedValue(undefined)
  useAuthStore().user = { id: 1, target_school: 'fudan', exam_date: '2026-11-06' }
})

afterEach(() => {
  wrapper?.unmount()
  vi.useRealTimers()
})

it('梦校墙上有倒计时，和首页同一天数', async () => {
  await render()
  const days = diffDayKeys('2026-10-27', '2026-11-06')
  expect(wrapper.get('.wh-countdown').text()).toContain(`还有 ${days} 天`)
  expect(wrapper.get('.wh-countdown').text()).toContain('2026-11-06')
})

it('已选梦校但日期未知时，梦校墙提示待设置且不展示倒计时', async () => {
  useAuthStore().user.exam_date = ''
  await render()
  const countdown = wrapper.get('.wh-countdown')
  expect(countdown.text()).toBe('初试日期未设置')
  expect(countdown.find('strong').exists()).toBe(false)
  expect(wrapper.get('.wh-meta').text()).toContain('复旦大学')
})

it('梦校卡片标出我的梦校；点开梦校相册自动轮播，点开别的学校不自动轮播', async () => {
  await render()
  const fudanCard = wrapper.findAll('.school-card').find((c) => c.text().includes('复旦大学'))
  const tsinghuaCard = wrapper.findAll('.school-card').find((c) => c.text().includes('清华大学'))
  expect(fudanCard.text()).toContain('我的梦校')
  expect(tsinghuaCard.text()).not.toContain('我的梦校')

  await openSheet('复旦大学')
  await flushPromises()
  expect(wrapper.get('.campus-photo').attributes('src')).toBe('fu-1')
  // 点开后 10 秒内不自动切（手动操作冷却），10 秒后开始轮播
  await vi.advanceTimersByTimeAsync(10000)
  await flushPromises()
  expect(wrapper.get('.campus-photo').attributes('src')).toBe('fu-2')
  await wrapper.get('button[aria-label="关闭相册"]').trigger('click')
  await flushPromises()

  await openSheet('清华大学')
  await flushPromises()
  expect(wrapper.get('.campus-photo').attributes('src')).toBe('ts-1')
  await vi.advanceTimersByTimeAsync(10000)
  await flushPromises()
  expect(wrapper.get('.campus-photo').attributes('src')).toBe('ts-1')
  // 手动切图仍可用
  await wrapper.get('button[aria-label="下一张照片"]').trigger('click')
  expect(wrapper.get('.campus-photo').attributes('src')).toBe('ts-2')
})

it('没选梦校时不自动轮播，先引导选梦校', async () => {
  useAuthStore().user = { id: 1, target_school: '', exam_date: '2026-11-06' }
  await render()
  expect(wrapper.text()).toContain('还没有选定梦校')
  await openSheet('复旦大学')
  await flushPromises()
  expect(wrapper.get('.campus-photo').attributes('src')).toBe('fu-1')
  await vi.advanceTimersByTimeAsync(5000)
  await flushPromises()
  expect(wrapper.get('.campus-photo').attributes('src')).toBe('fu-1')
})

it.each([
  ['2026-10-27T23:59:59.999+08:00', 10],
  ['2026-10-28T00:00:00.000+08:00', 9],
])('梦校倒计时以 UTC+8 自然日换日：%s', async (instant, days) => {
  vi.setSystemTime(new Date(instant))
  await render()
  expect(wrapper.get('.wh-countdown').text()).toContain(`还有 ${days} 天`)
})

it.each([
  ['njust', []],
  ['qqu', []],
  ['csu', []],
  ['seu', []],
  ['buaa', []],
  ['njust', ['logo-only']],
])('缺实景的 %s 不把纹章或校徽当成第一张照片', async (key, album_keys) => {
  schoolApi.list.mockResolvedValue([
    { key, name: '合成院校', short: '合成', logo_key: 'logo-only', album_keys },
  ])
  await render()
  expect(wrapper.get('.school-card').text()).toContain('照片待补')
  await openSheet('合成院校')
  expect(wrapper.text()).toContain('相册暂无照片')
  expect(wrapper.find('.campus-photo').exists()).toBe(false)
  expect(wrapper.find('[aria-label="全屏查看"]').exists()).toBe(false)
})
it('原本缺图的学校添加相册后不再标为待补', async () => {
  schoolApi.list.mockResolvedValue([
    { key: 'njust', name: '合成院校', short: '合成', album_keys: ['own-campus'] },
  ])
  await render()
  expect(wrapper.find('.pending-badge').exists()).toBe(false)
  await openSheet('合成院校')
  expect(wrapper.get('.campus-photo').attributes('src')).toBe('own-campus')
})
