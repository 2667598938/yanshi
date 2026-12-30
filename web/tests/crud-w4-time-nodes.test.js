// @vitest-environment happy-dom
// W4 时间节点：日期加 mdWeekLabel 中文提示，首页展示 checkbox 改开关，
// 节点寄语/长寄语加 500 字计数，保存加防重复提交。
import { activateAccount, db } from '../src/db'
import { useAuthStore } from '../src/stores/auth'
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi, beforeEach, afterEach } from 'vitest'
import TimeNodesView from '../src/views/TimeNodesView.vue'
import { askConfirm } from '../src/composables/useConfirm'

vi.mock('vue-router', () => ({ useRouter: () => ({ back: vi.fn() }) }))
const nodes = { list: [], load: vi.fn(), save: vi.fn(), remove: vi.fn() }
vi.mock('../src/stores/timeNodes', () => ({ useTimeNodesStore: () => nodes }))
vi.mock('../src/stores/profile', () => ({ useProfileStore: () => ({ save: vi.fn() }) }))
vi.mock('../src/composables/useConfirm', () => ({ askConfirm: vi.fn() }))
vi.mock('../src/api/http', () => ({ http: { get: vi.fn().mockResolvedValue([]), post: vi.fn() } }))

let wrapper, auth
beforeEach(async () => {
  await activateAccount(1)
  auth = useAuthStore()
  vi.clearAllMocks()
  auth.user = { id: 1, custom_motto: '' }
  askConfirm.mockResolvedValue(true)
  nodes.list = [
    {
      id: 'node-1',
      value: {
        node_name: '考研初试',
        target_date: '2026-12-31',
        show_on_home: false,
        custom_msg: '',
      },
    },
  ]
})
afterEach(async () => {
  wrapper?.unmount()
  await db.delete()
  await activateAccount(null)
})

async function openEdit() {
  wrapper = mount(TimeNodesView)
  await flushPromises()
  const editBtn = wrapper.findAll('button').find((b) => b.text().includes('编辑'))
  await editBtn.trigger('click')
  await flushPromises()
  return wrapper.get('.tn-sheet')
}

it('日期下方显示中文提示，首页展示是开关不是 checkbox', async () => {
  const sheet = await openEdit()
  expect(sheet.find('.date-hint').text()).toBe('12月31日 周四')
  expect(sheet.find('input[type="checkbox"]').exists()).toBe(false)
  const sw = sheet.find('button[role="switch"]')
  expect(sw.exists()).toBe(true)
  expect(sw.attributes('aria-checked')).toBe('false')
  await sw.trigger('click')
  expect(sw.attributes('aria-checked')).toBe('true')
  await sw.trigger('click')
  expect(sw.attributes('aria-checked')).toBe('false')
})

it('节点寄语与长寄语都有 500 字计数', async () => {
  const sheet = await openEdit()
  await sheet.find('textarea').setValue('这一程，走到这里就好。')
  expect(sheet.text()).toContain('11/500')
  await wrapper.find('.tn-motto-input').setValue('abc')
  expect(wrapper.find('.tn-motto').text()).toContain('3/500')
})

it('保存中按钮禁用并显示保存中，重复点击只调一次保存', async () => {
  const sheet = await openEdit()
  let finish
  nodes.save.mockReturnValueOnce(
    new Promise((resolve) => {
      finish = resolve
    }),
  )
  const saveBtn = sheet.findAll('button').find((b) => b.text().includes('保存节点'))
  await saveBtn.trigger('click')
  await saveBtn.trigger('click')
  await flushPromises()
  expect(saveBtn.text()).toContain('保存中')
  expect(saveBtn.element.disabled).toBe(true)
  expect(nodes.save).toHaveBeenCalledTimes(1)
  finish()
  await flushPromises()
})

it.each([1, 2])('切换会话到账号 %i，撤下旧节点草稿并重载个人寄语', async (id) => {
  await openEdit()
  await wrapper.get('.tn-motto-input').setValue('之前的草稿')
  auth.sessionGeneration++
  auth.user = { id, custom_motto: '新会话寄语' }
  await flushPromises()
  expect(wrapper.find('.tn-sheet').exists()).toBe(false)
  expect(wrapper.get('.tn-motto-input').element.value).toBe('新会话寄语')
  expect(nodes.save).not.toHaveBeenCalled()
})

it.each([true, false])('删除确认只对原会话生效（是否重登 %s）', async (relogin) => {
  const decision = Promise.withResolvers()
  askConfirm.mockReturnValueOnce(decision.promise)
  wrapper = mount(TimeNodesView)
  await flushPromises()
  await wrapper
    .findAll('button')
    .find((b) => b.text().trim() === '删除')
    .trigger('click')
  expect(askConfirm).toHaveBeenCalledOnce()
  if (relogin) auth.sessionGeneration++
  decision.resolve(true)
  await flushPromises()
  if (relogin) expect(nodes.remove).not.toHaveBeenCalled()
  else expect(nodes.remove).toHaveBeenCalledWith('node-1')
})
