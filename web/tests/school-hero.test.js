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

async function render(props = {}, attachTo) {
  wrapper = mount(SchoolHero, { props, attachTo, global: { plugins: [pinia] } })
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

it.each(['escape', 'cancel'])('首页选校 %s 返回打开按钮且不保存', async (action) => {
  setUser({ id: 5, target_school: '' })
  await render({ compact: true, banner: true }, document.body)
  const trigger = () => wrapper.get('.campus-pick-link')
  await trigger().trigger('click')
  await flushPromises()
  const picker = wrapper.get('.hero-dream-picker')
  expect(document.activeElement).toBe(picker.get('select').element)
  if (action === 'escape') await picker.trigger('keydown', { key: 'Escape' })
  else await picker.get('button[type="button"]').trigger('click')
  await flushPromises()
  expect(document.activeElement).toBe(trigger().element)
  expect(mocks.save).not.toHaveBeenCalled()
})

it('置顶横幅在未选梦校时标注示例，可切换照片但不设置个人梦校', async () => {
  setUser({ id: 1, target_school: '', exam_date: null })
  mocks.save.mockClear()
  await render({ compact: true, banner: true })
  expect(wrapper.text()).toContain('校园风景示例')
  expect(wrapper.get('.hero').text()).not.toContain('选你的梦校')
  expect(wrapper.get('.campus-actions-below').text()).toContain('选你的梦校')
  await wrapper.get('.campus-pick-link').trigger('click')
  expect(wrapper.get('.campus-actions-below select').exists()).toBe(true)
  const first = wrapper.get('.hero-bg').attributes('src')
  await wrapper.get('[aria-label="下一张校园图"]').trigger('click')
  expect(wrapper.get('.hero-bg').attributes('src')).not.toBe(first)
  expect(wrapper.get('.album-count').text()).toContain('校园图 2 /')
  expect(mocks.save).not.toHaveBeenCalled()
})

it('缺照片的已选学校不使用纹章或其他校园图充作实景', async () => {
  schoolApi.list.mockResolvedValue([
    {
      key: 'local',
      name: '合成院校',
      logo_key: 'crest',
      album_keys: [],
      info: { assetsPending: true },
    },
  ])
  setUser({ id: 1, target_school: 'local' })
  await render({ compact: true, banner: true })
  expect(wrapper.text()).toContain('暂无校园照片')
  expect(wrapper.find('.hero-photo').exists()).toBe(false)
  expect(wrapper.find('[aria-label="下一张校园图"]').exists()).toBe(false)
})

it('跟随减少动效的实时变化，无虚假播放按钮，仍可手动切换', async () => {
  const media = new EventTarget()
  media.matches = true
  const spy = vi.spyOn(window, 'matchMedia').mockReturnValue(media)
  try {
    setUser({ id: 1, target_school: 'fudan' })
    await render({ banner: true })
    const control = wrapper.get('[aria-label*="减少动效"]')
    expect(control.element.disabled).toBe(true)
    await vi.advanceTimersByTimeAsync(10000)
    expect(wrapper.get('.album-count').text()).toContain('1 / 2')
    await wrapper.get('[aria-label="下一张校园图"]').trigger('click')
    expect(wrapper.get('.album-count').text()).toContain('2 / 2')
    media.matches = false
    media.dispatchEvent(new Event('change'))
    await flushPromises()
    expect(wrapper.find('[aria-label*="减少动效"]').exists()).toBe(false)
    expect(control.element.disabled).toBe(false)
  } finally {
    spy.mockRestore()
  }
})
