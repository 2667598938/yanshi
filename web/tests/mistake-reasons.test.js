// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { getActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { activateAccount, db } from '../src/db'
import { useAuthStore } from '../src/stores/auth'
import { useMistakesStore } from '../src/stores/mistakes'
import { errorTypeApi as api } from '../src/api'
import { confirmOk, confirmState, confirmCancel } from '../src/composables/useConfirm'
import ErrorTypesView from '../src/views/ErrorTypesView.vue'
import MistakeEditView from '../src/views/MistakeEditView.vue'

const mocks = vi.hoisted(() => ({ push: vi.fn(), toast: vi.fn(), query: {} }))
vi.mock('vue-router', () => ({
  useRouter: () => ({ back: vi.fn(), push: mocks.push }),
  useRoute: () => ({ query: mocks.query }),
}))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: mocks.toast }) }))
vi.mock('../src/api', () => ({
  errorTypeApi: { list: vi.fn(), create: vi.fn(), rename: vi.fn(), remove: vi.fn() },
  aiApi: { enabled: async () => ({ enabled: false }) },
}))
vi.mock('../src/sync/engine', () => ({ enqueueRecord: vi.fn(), enqueueDelete: vi.fn() }))

const a = { id: 3, name: '单位换算' }
const b = { id: 3, name: '量纲分析' }
let page, auth, online
const reason = (value) => page.findAll('.pill').find((x) => x.text() === value)
async function network(on) {
  online = on
  window.dispatchEvent(new Event(on ? 'online' : 'offline'))
  await flushPromises()
}
function render(view = ErrorTypesView) {
  page?.unmount()
  page = mount(view, {
    global: { plugins: [getActivePinia()], stubs: { BlobImage: true, RouterLink: true } },
  })
  return page
}
async function ready() {
  await vi.waitFor(() => expect(page.get('.add-row button').element.disabled).toBe(false))
}
beforeEach(async () => {
  mocks.query = {}
  online = true
  vi.spyOn(window.navigator, 'onLine', 'get').mockImplementation(() => online)
  api.list.mockReset().mockResolvedValue({ custom: [a] })
  api.create.mockReset().mockResolvedValue(a)
  api.rename.mockReset().mockResolvedValue(b)
  api.remove.mockReset().mockResolvedValue({})
  await activateAccount(701)
  auth = useAuthStore()
  auth.user = { id: 701 }
})
afterEach(async () => {
  page?.unmount()
  page = null
  if (confirmState.visible) confirmCancel()
  for (const id of [701, 702]) {
    await activateAccount(id)
    await db.delete()
  }
  await activateAccount(null)
})

it('云端新增后切到离线编辑，仍可选择已缓存的错因，且不会发写请求', async () => {
  api.list.mockResolvedValueOnce({ custom: [] })
  render()
  await ready()
  await page.get('.add-row input').setValue(a.name)
  await page.get('.add-row button').trigger('click')
  await vi.waitFor(() => expect(page.text()).toContain(a.name))
  await network(false)
  expect(page.get('.add-row button').element.disabled).toBe(true)
  await page.get('.add-row input').trigger('keyup.enter')
  expect(api.create).toHaveBeenCalledTimes(1)
  render(MistakeEditView)
  await vi.waitFor(() => expect(reason(a.name)).toBeTruthy())
  await reason(a.name).trigger('click')
  await page.get('.mk-main-card textarea').setValue('单位题')
  await page.get('.mk-save-bar button').trigger('click')
  await vi.waitFor(() => expect(mocks.push).toHaveBeenCalledTimes(1))
  expect((await db.mistakes.toArray())[0].reason).toBe(a.name)
  expect(api.list).toHaveBeenCalledTimes(1)
})
it('重命名和删除刷新缓存，旧题仍保留保存时名称', async () => {
  const row = await useMistakesStore().add({ content: '旧题', reason: a.name })
  render()
  await ready()
  await page.get('.row .mini').trigger('click')
  await page.get('.inline-input').setValue(b.name)
  await page.get('.mini.ok').trigger('click')
  await vi.waitFor(() => expect(page.text()).toContain(b.name))
  await network(false)
  render(MistakeEditView)
  await vi.waitFor(() => expect(reason(b.name)).toBeTruthy())
  expect(reason(a.name)).toBeUndefined()
  mocks.query = { id: row.id }
  render(MistakeEditView)
  await flushPromises()
  expect(reason(a.name).classes()).toContain('active')
  api.list.mockResolvedValue({ custom: [b] })
  await network(true)
  render()
  await ready()
  await page.get('.mini.danger').trigger('click')
  confirmOk()
  await vi.waitFor(() => expect(page.find('.row-name').exists()).toBe(false))
  await network(false)
  mocks.query = {}
  render(MistakeEditView)
  await flushPromises()
  expect(reason(a.name)).toBeUndefined()
  expect(reason(b.name)).toBeUndefined()
  expect((await db.mistakes.get(row.id)).reason).toBe(a.name)
})
it('网络读取失败使用缓存，恢复后刷新列表并保留已经选中的错因', async () => {
  render()
  await ready()
  api.list.mockRejectedValueOnce(new Error('network'))
  render(MistakeEditView)
  await vi.waitFor(() => expect(reason(a.name)).toBeTruthy())
  await reason(a.name).trigger('click')
  await network(false)
  api.list.mockResolvedValueOnce({ custom: [b] })
  await network(true)
  await vi.waitFor(() => expect(reason(b.name)).toBeTruthy())
  expect(reason(a.name).classes()).toContain('active')
})
it('切换账号清空编辑框与删除弹窗，旧确认不能写入新账号', async () => {
  render()
  await ready()
  await page.get('.add-row input').setValue('私人草稿')
  await page.get('.mini.danger').trigger('click')
  expect(confirmState.visible).toBe(true)
  auth.activatingAccount = true
  auth.user = { id: 702 }
  auth.sessionGeneration++
  await activateAccount(702)
  await network(false)
  auth.activatingAccount = false
  await flushPromises()
  expect(confirmState.visible).toBe(false)
  expect(page.get('.add-row input').element.value).toBe('')
  expect(page.text()).not.toContain(a.name)
  expect(api.remove).not.toHaveBeenCalled()
  render(MistakeEditView)
  await flushPromises()
  expect(reason(a.name)).toBeUndefined()
})
it('旧账号的迟到读取不能在换号后显示或写入新账号缓存', async () => {
  const gate = Promise.withResolvers()
  api.list.mockReturnValueOnce(gate.promise)
  render()
  await vi.waitFor(() => expect(api.list).toHaveBeenCalledTimes(1))
  auth.activatingAccount = true
  auth.user = { id: 702 }
  await activateAccount(702)
  await network(false)
  auth.activatingAccount = false
  gate.resolve({ custom: [a] })
  await flushPromises()
  expect(page.text()).not.toContain(a.name)
  expect(JSON.stringify(await db.kv.toArray())).not.toContain(a.name)
})
it('重复回车只提交一次，换号后不应用旧写入结果', async () => {
  const gate = Promise.withResolvers()
  api.create.mockReturnValueOnce(gate.promise)
  api.list.mockResolvedValue({ custom: [] })
  render()
  await ready()
  await page.get('.add-row input').setValue(a.name)
  await page.get('.add-row input').trigger('keyup.enter')
  await page.get('.add-row input').trigger('keyup.enter')
  expect(api.create).toHaveBeenCalledTimes(1)
  auth.sessionGeneration++
  auth.user = { id: 702 }
  await activateAccount(702)
  gate.resolve(a)
  await flushPromises()
  expect(page.text()).not.toContain(a.name)
  expect(mocks.toast).not.toHaveBeenCalledWith('已添加')
})
it('离线首次使用仍显示预置项，恢复联网才开放管理', async () => {
  await network(false)
  render()
  await flushPromises()
  expect(page.text()).toContain('计算失误')
  expect(page.text()).toContain('离线')
  expect(page.get('.add-row button').element.disabled).toBe(true)
  expect(api.list).not.toHaveBeenCalled()
  await network(true)
  await ready()
  expect(page.text()).toContain(a.name)
})
