// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi, beforeEach, afterEach } from 'vitest'
import SchoolAdminView from '../src/views/SchoolAdminView.vue'
import { db } from '../src/db'
import { attachmentApi, schoolApi } from '../src/api'
const toast = vi.hoisted(() => vi.fn())
const route = vi.hoisted(() => ({ query: {} }))
vi.mock('vue-router', () => ({
  useRouter: () => ({ back: vi.fn(), push: vi.fn() }),
  useRoute: () => route,
}))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast }) }))
vi.mock('../src/stores/profile', () => ({ useProfileStore: () => ({ save: vi.fn() }) }))
vi.mock('../src/api', () => ({
  schoolApi: { list: vi.fn(), update: vi.fn(), create: vi.fn() },
  attachmentApi: { uploadImage: vi.fn() },
  aiApi: {},
}))
let wrapper
beforeEach(() => {
  route.query = {}
})
afterEach(async () => {
  wrapper?.unmount()
  await db.delete()
})
it('个人梦校保存后缓存可被克隆，回到我的页面即可选择新资料', async () => {
  await db.open()
  schoolApi.list.mockResolvedValue([
    {
      key: 'custom',
      name: '原名称',
      short: '自选',
      info: {},
      album_keys: [],
      updated_at: '2026-11-30T02:00:00Z',
    },
  ])
  schoolApi.update.mockResolvedValue({
    key: 'custom',
    name: '新的梦校',
    short: '自选',
    info: {},
    album_keys: [],
  })
  wrapper = mount(SchoolAdminView, { global: { stubs: { BlobImage: true } } })
  await flushPromises()
  await vi.waitFor(() => expect(wrapper.get('input[maxlength="80"]').element.value).toBe('原名称'))
  await wrapper.get('input[maxlength="80"]').setValue('新的梦校')
  await wrapper
    .findAll('button')
    .find((b) => b.text() === '保存院校')
    .trigger('click')
  await vi.waitFor(async () =>
    expect((await db.kv.get('schools:catalog'))?.value[0].name).toBe('新的梦校'),
  )
  expect(schoolApi.update).toHaveBeenCalledWith(
    'custom',
    expect.objectContaining({ expected_updated_at: '2026-11-30T02:00:00Z' }),
  )
  expect(toast).toHaveBeenCalledWith('院校已保存')
})

it('上传未完成时锁定院校，照片只加入当前表单', async () => {
  await db.open()
  schoolApi.list.mockResolvedValue([
    { key: 'first', name: '第一所学校', info: {}, album_keys: [] },
    { key: 'second', name: '第二所学校', info: {}, album_keys: [] },
  ])
  let finishUpload
  attachmentApi.uploadImage.mockReturnValueOnce(
    new Promise((resolve) => {
      finishUpload = resolve
    }),
  )
  wrapper = mount(SchoolAdminView, { global: { stubs: { BlobImage: true } } })
  await vi.waitFor(() =>
    expect(wrapper.get('input[maxlength="80"]').element.value).toBe('第一所学校'),
  )

  const files = wrapper.get('input[type="file"][multiple]')
  Object.defineProperty(files.element, 'files', { value: [new File(['photo'], 'campus.jpg')] })
  await files.trigger('change')
  const second = wrapper.findAll('.school-tab')[1]
  expect(second.element.disabled).toBe(true)
  await second.trigger('click')
  finishUpload({ key: 'new-campus-photo' })
  await flushPromises()
  expect(wrapper.get('input[maxlength="80"]').element.value).toBe('第一所学校')
  expect(wrapper.find('[src="new-campus-photo"]').exists()).toBe(true)
  await second.trigger('click')
  expect(wrapper.get('input[maxlength="80"]').element.value).toBe('第二所学校')
  expect(wrapper.find('[src="new-campus-photo"]').exists()).toBe(false)
})

it('从首页新增梦校入口打开空白表单', async () => {
  route.query = { new: '1' }
  await db.open()
  schoolApi.list.mockResolvedValue([
    { key: 'existing', name: '已有院校', info: {}, album_keys: [] },
  ])
  wrapper = mount(SchoolAdminView, { global: { stubs: { BlobImage: true } } })
  await vi.waitFor(() => expect(wrapper.get('.new-btn').element.disabled).toBe(false))
  expect(wrapper.get('input[maxlength="80"]').element.value).toBe('')
  expect(wrapper.find('.school-tab.active').exists()).toBe(false)
})

it('旧表单保存发生冲突时留着草稿，重置可载入最新资料', async () => {
  await db.open()
  const old = {
    key: 'existing',
    name: '原名称',
    info: {},
    album_keys: [],
    updated_at: '2026-11-30T02:00:00Z',
  }
  const latest = {
    ...old,
    name: '另一台修改后的名称',
    album_keys: ['new-photo'],
    updated_at: '2026-11-30T02:01:00Z',
  }
  schoolApi.list.mockResolvedValueOnce([old]).mockResolvedValueOnce([latest])
  const conflict = Object.assign(new Error('院校资料已更新，请重置载入最新资料后再保存'), {
    status: 409,
    code: 40902,
  })
  schoolApi.update.mockRejectedValueOnce(conflict)
  wrapper = mount(SchoolAdminView, { global: { stubs: { BlobImage: true } } })
  const name = wrapper.get('input[maxlength="80"]')
  await vi.waitFor(() => expect(name.element.value).toBe('原名称'))
  await name.setValue('本机修改草稿')
  await wrapper
    .findAll('button')
    .find((button) => button.text() === '保存院校')
    .trigger('click')
  await vi.waitFor(() => expect(toast).toHaveBeenCalledWith(conflict.message))
  expect(name.element.value).toBe('本机修改草稿')

  await wrapper
    .findAll('button')
    .find((button) => button.text() === '重置')
    .trigger('click')
  expect(name.element.value).toBe('另一台修改后的名称')
  expect(wrapper.find('[src="new-photo"]').exists()).toBe(true)
})

it('院校转到 AI 前保护未发送的文档草稿，离开页面撤销确认', async () => {
  const { confirmState, confirmOk } = await import('../src/composables/useConfirm')
  await db.open()
  const prior = { key: 'ai:draft', value: { documents: [{ name: '原资料.pdf' }] } }
  await db.kv.put(prior)
  schoolApi.list.mockResolvedValue([{ key: 'first', name: '第一所学校', info: {}, album_keys: [] }])
  wrapper = mount(SchoolAdminView, { global: { stubs: { BlobImage: true } } })
  await vi.waitFor(() =>
    expect(wrapper.get('input[maxlength="80"]').element.value).toBe('第一所学校'),
  )
  const research = () =>
    wrapper
      .findAll('button')
      .find((b) => b.text().includes('AI 帮我整理'))
      .trigger('click')
  await research()
  await vi.waitFor(() => expect(confirmState.visible).toBe(true))
  wrapper.unmount()
  expect(confirmState.visible).toBe(false)
  expect(await db.kv.get('ai:draft')).toEqual(prior)
  wrapper = mount(SchoolAdminView, { global: { stubs: { BlobImage: true } } })
  await vi.waitFor(() =>
    expect(wrapper.get('input[maxlength="80"]').element.value).toBe('第一所学校'),
  )
  await research()
  await vi.waitFor(() => expect(confirmState.visible).toBe(true))
  confirmOk()
  await vi.waitFor(async () =>
    expect((await db.kv.get('ai:draft')).value.content).toContain('第一所学校'),
  )
})
