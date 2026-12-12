// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import Detail from '../src/views/PostDetailView.vue'

const m = vi.hoisted(() => ({
  get: vi.fn(),
  update: vi.fn(),
  remove: vi.fn(),
  replace: vi.fn(),
  confirm: vi.fn(),
  queueDelete: vi.fn(),
  schedule: vi.fn(),
  toast: vi.fn(),
}))
vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: 7 } }),
  useRouter: () => ({ replace: m.replace }),
}))
vi.mock('../src/api', () => ({
  postApi: { get: m.get, update: m.update, remove: m.remove, comments: async () => [] },
}))
vi.mock('../src/sync/community', () => ({
  cachedPosts: async () => [],
  queuePostEdit: vi.fn(),
  queuePostDelete: m.queueDelete,
}))
vi.mock('../src/sync/engine', () => ({ scheduleSync: m.schedule }))
vi.mock('../src/composables/useConfirm', () => ({ askConfirm: m.confirm }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: m.toast }) }))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ user: { id: 3 }, isAdmin: false }) }))
const row = (revision, content) => ({
  id: 7,
  mine: true,
  can_delete: true,
  content,
  revision,
  created_at: '2026-01-01',
})
let w
beforeEach(async () => {
  vi.resetAllMocks()
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
  m.get.mockResolvedValue(row(1, '原文'))
  m.confirm.mockResolvedValue(true)
  w = mount(Detail, { global: { stubs: { BlobImage: true, PostReportAction: true } } })
  await flushPromises()
})
afterEach(() => {
  w.unmount()
  vi.restoreAllMocks()
})
const click = async (text) => {
  await w
    .findAll('button')
    .find((b) => b.text() === text)
    .trigger('click')
  await flushPromises()
}
it('保存回执 revision 2 是本页随后删除的唯一版本；云端未确认不显示已删除', async () => {
  m.update.mockResolvedValue(row(2, '修订稿'))
  await click('编辑动态')
  await w.get('textarea').setValue('修订稿')
  await click('保存修改')
  expect(m.update).toHaveBeenCalledExactlyOnceWith(7, '修订稿', 1)
  let acknowledge
  m.remove.mockImplementation(
    () =>
      new Promise((resolve) => {
        acknowledge = resolve
      }),
  )
  await w.get('.del-btn').trigger('click')
  await flushPromises()
  expect(m.remove).toHaveBeenCalledExactlyOnceWith(7, '', 2)
  expect(m.replace).not.toHaveBeenCalled()
  expect(m.toast).not.toHaveBeenCalledWith('已删除')
  acknowledge()
  await flushPromises()
  expect(m.replace).toHaveBeenCalledExactlyOnceWith('/posts')
})
it('服务器拒绝旧 revision 时不重试，不导航；手动刷新仍需新确认', async () => {
  m.remove.mockRejectedValueOnce(Object.assign(new Error('版本冲突'), { status: 409 }))
  await w.get('.del-btn').trigger('click')
  await flushPromises()
  expect(m.remove).toHaveBeenCalledExactlyOnceWith(7, '', 1)
  expect(m.get).toHaveBeenCalledTimes(1)
  expect(m.replace).not.toHaveBeenCalled()
  expect(w.get('.del-btn').element.disabled).toBe(true)
  m.get.mockResolvedValue(row(2, '另一端保存'))
  await click('刷新动态')
  expect(w.text()).toContain('另一端保存')
  m.confirm.mockResolvedValue(false)
  await w.get('.del-btn').trigger('click')
  await flushPromises()
  expect(m.confirm).toHaveBeenCalledTimes(2)
  expect(m.remove).toHaveBeenCalledTimes(1)
  expect(m.replace).not.toHaveBeenCalled()
  expect(m.queueDelete).not.toHaveBeenCalled()
})
it('离线本人确认只进入待同步队列，不报告删除成功也不跳走', async () => {
  vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
  await w.get('.del-btn').trigger('click')
  await flushPromises()
  expect(m.queueDelete).toHaveBeenCalledTimes(1)
  expect(m.schedule).toHaveBeenCalledWith(0)
  expect(m.toast).toHaveBeenCalledWith('删除请求已保存在本机，联网后同步')
  expect(m.toast).not.toHaveBeenCalledWith('已删除')
  expect(m.remove).not.toHaveBeenCalled()
  expect(m.replace).not.toHaveBeenCalled()
})
