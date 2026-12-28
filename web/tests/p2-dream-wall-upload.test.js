// @vitest-environment happy-dom
// P2 回归：梦校墙上直接上传自己的梦校图（3 步内完成并显示在墙上）；没选梦校时先引导去选。
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({ push: vi.fn(), back: vi.fn(), toast: vi.fn() }))
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: mocks.push, back: mocks.back }),
  useRoute: () => ({ query: {} }),
}))
vi.mock('../src/api', () => ({
  schoolApi: { list: vi.fn(), appendAlbum: vi.fn() },
  attachmentApi: { uploadImage: vi.fn() },
  inspirationApi: { bullets: vi.fn() },
}))
vi.mock('../src/platform/db', () => {
  const db = { kv: { get: vi.fn(), put: vi.fn() } }
  return {
    db,
    activeAccountId: () => null,
    localAccountScope: () => ({ db, isCurrent: () => true, assertCurrent() {} }),
  }
})
vi.mock('../src/shared/composables/useToast', () => ({ useToast: () => ({ toast: mocks.toast }) }))
vi.mock('../src/features/schools/components/SchoolBullets.vue', () => ({ default: { template: '<div />' } }))
vi.mock('../src/shared/ui/BlobImage.vue', () => ({
  default: { props: ['src'], template: '<img class="blob-image" :src="src" />' },
}))

import { schoolApi, attachmentApi } from '../src/api'
import { db } from '../src/platform/db'
import { useAuthStore } from '../src/features/account/stores/auth'
import DreamWallView from '../src/features/schools/pages/DreamWallView.vue'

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
const ROWS_AFTER_UPLOAD = [{ ...ROWS[0], album_keys: ['fu-1', 'fu-2', 'new-key'] }, ROWS[1]]

async function render() {
  wrapper = mount(DreamWallView, { global: { plugins: [pinia] } })
  await flushPromises()
  await flushPromises()
}

beforeEach(() => {
  pinia = createPinia()
  setActivePinia(pinia)
  vi.useFakeTimers()
  vi.setSystemTime(new Date('2026-10-27T12:00:00'))
  db.kv.get.mockResolvedValue(undefined)
  db.kv.put.mockResolvedValue(undefined)
  schoolApi.list.mockReset().mockResolvedValue(ROWS)
  schoolApi.appendAlbum.mockReset().mockResolvedValue(ROWS_AFTER_UPLOAD[0])
  attachmentApi.uploadImage.mockResolvedValue({ key: 'new-key' })
  useAuthStore().user = { id: 1, target_school: 'fudan', exam_date: '2026-11-06' }
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  vi.useRealTimers()
})

describe('P2 梦校墙上传', () => {
  it('已选梦校时墙上有上传入口：选图即上传并追加到梦校相册，墙上可见', async () => {
    await render()
    const input = wrapper.find('.dream-upload-input')
    expect(input.exists()).toBe(true)
    const file = new File(['image'], 'campus.jpg', { type: 'image/jpeg' })
    Object.defineProperty(input.element, 'files', { configurable: true, value: [file] })
    await input.trigger('change')
    await flushPromises()
    await flushPromises()
    expect(attachmentApi.uploadImage).toHaveBeenCalledWith(file, 'school')
    expect(schoolApi.appendAlbum).toHaveBeenCalledWith('fudan', ['new-key'])
    // 追加接口返回的相册立即可见。
    const card = wrapper.findAll('.school-card').find((c) => c.text().includes('复旦大学'))
    await card.trigger('click')
    await flushPromises()
    const pages = Array.from(document.querySelectorAll('.campus-index button'))
    expect(pages.map((button) => button.getAttribute('aria-label'))).toEqual([
      '查看第 1 张照片',
      '查看第 2 张照片',
      '查看第 3 张照片',
    ])
  })

  it('上传过程中切换梦校，图片仍追加到开始上传时选定的学校', async () => {
    let finishUpload
    attachmentApi.uploadImage.mockReturnValueOnce(
      new Promise((resolve) => {
        finishUpload = resolve
      }),
    )
    await render()
    const input = wrapper.get('.dream-upload-input')
    const file = new File(['image'], 'campus.jpg', { type: 'image/jpeg' })
    Object.defineProperty(input.element, 'files', { configurable: true, value: [file] })
    await input.trigger('change')
    useAuthStore().user = { ...useAuthStore().user, target_school: 'tsinghua' }
    finishUpload({ key: 'new-key' })
    await flushPromises()

    expect(schoolApi.appendAlbum).toHaveBeenCalledExactlyOnceWith('fudan', ['new-key'])
  })

  it('换号后迟到的图片响应不会写入另一个账号', async () => {
    let finishUpload
    attachmentApi.uploadImage.mockReturnValueOnce(
      new Promise((resolve) => {
        finishUpload = resolve
      }),
    )
    await render()
    const input = wrapper.get('.dream-upload-input')
    Object.defineProperty(input.element, 'files', {
      configurable: true,
      value: [new File(['photo'], 'campus.jpg')],
    })
    await input.trigger('change')
    useAuthStore().user = { id: 2, target_school: 'fudan' }
    finishUpload({ key: 'old-account-photo' })
    await flushPromises()

    expect(schoolApi.appendAlbum).not.toHaveBeenCalled()
  })

  it('没选梦校时墙上没有上传入口，先引导去选梦校', async () => {
    useAuthStore().user = { id: 1, target_school: '', exam_date: '2026-11-06' }
    await render()
    expect(wrapper.find('.dream-upload-input').exists()).toBe(false)
    expect(wrapper.text()).toContain('先选定梦校')
  })
})
