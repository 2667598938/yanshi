// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import { SYNCED_EVENT, cachedPost } from '../src/sync/community'
import PostDetailView from '../src/views/PostDetailView.vue'

const replace = vi.hoisted(() => vi.fn())
vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '21' } }),
  useRouter: () => ({ replace }),
}))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ user: { id: 7 } }) }))
vi.mock('../src/api', () => ({
  postApi: {
    get: async () => ({ id: 21, content: '云端内容', mine: true, revision: 2 }),
    comments: async () => [],
  },
}))
vi.mock('../src/sync/community', () => ({
  cachedPost: vi.fn(),
  SYNCED_EVENT: 'yanshi:community-synced',
}))
vi.mock('../src/sync/engine', () => ({ scheduleSync: vi.fn() }))
vi.mock('../src/components/BlobImage.vue', () => ({ default: { template: '<span />' } }))
let wrapper
afterEach(() => wrapper?.unmount())
async function openDetail() {
  cachedPost.mockResolvedValueOnce({
    id: 21,
    content: '本机内容',
    mine: true,
    revision: 1,
    pending: true,
  })
  wrapper = mount(PostDetailView)
  await flushPromises()
  expect(wrapper.get('.post .p-content').text()).toBe('本机内容')
  expect(wrapper.text()).toContain('本机修改待同步')
}

async function synced(row) {
  cachedPost.mockResolvedValue(row)
  window.dispatchEvent(new Event(SYNCED_EVENT))
  await flushPromises()
}

it('冲突采用云端后无需刷新即可看到已确认内容，清除待同步提示', async () => {
  await openDetail()
  await synced({ id: 21, mine: true, content: '云端内容', revision: 2, pending: false })
  expect(wrapper.get('.post .p-content').text()).toBe('云端内容')
  expect(wrapper.text()).not.toContain('本机修改待同步')
})

it('原帖已删除，另存成功后退出旧详情页', async () => {
  await openDetail()
  await synced({ id: 21, content: '', deleted_at: '2026-12-29' })
  expect(replace).toHaveBeenCalledWith('/posts')
})

it('同步事件不能覆盖尚未保存的编辑文字', async () => {
  await openDetail()
  await wrapper.get('.post button').trigger('click')
  await wrapper.get('.post textarea').setValue('继续编辑')
  await synced({ id: 21, mine: true, content: '云端内容', revision: 2 })
  expect(wrapper.get('.post textarea').element.value).toBe('继续编辑')
  expect(replace).not.toHaveBeenCalled()
})
