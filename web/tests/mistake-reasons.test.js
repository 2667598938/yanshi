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

function anotherManager() {
  return mount(ErrorTypesView, {
    global: { plugins: [getActivePinia()], stubs: { RouterLink: true } },
  })
}
async function addReason(view, name) {
  await view.get('.add-row input').setValue(name)
  await view.get('.add-row button').trigger('click')
}
const cached = async () => (await db.kv.get('mistake:reasons:v1')).value

it('同账号两窗口分别成功新增，第一窗迟到的回执不丢失第二项，断网重开能选择两项', async () => {
  const c = { id: 4, name: '漏写条件' }
  const d = { id: 5, name: '遗漏单位' }
  render()
  await ready()
  const other = anotherManager()
  try {
    await vi.waitFor(() => expect(other.get('.add-row button').element.disabled).toBe(false))
    let release
    api.create
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            release = () => resolve(c)
          }),
      )
      .mockResolvedValueOnce(d)
    await addReason(page, c.name)
    await addReason(other, d.name)
    await vi.waitFor(() => expect(other.text()).toContain(d.name))
    release()
    await vi.waitFor(() => expect(page.text()).toContain(c.name))
    expect(await cached()).toEqual([a, c, d])
    await network(false)
    render(MistakeEditView)
    await vi.waitFor(() => expect(reason(c.name)).toBeTruthy())
    expect(reason(d.name)).toBeTruthy()
  } finally {
    other.unmount()
  }
})

it('较慢的完整列表不能把另一窗口刚删除的错因写回本机', async () => {
  render()
  await ready()
  let release
  api.list.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        release = () => resolve({ custom: [a] })
      }),
  )
  const other = anotherManager()
  try {
    await vi.waitFor(() => expect(release).toBeTypeOf('function'))
    await page.get('.mini.danger').trigger('click')
    confirmOk()
    await vi.waitFor(() => expect(page.find('.row-name').exists()).toBe(false))
    api.list.mockResolvedValue({ custom: [] })
    release()
    await vi.waitFor(() => expect(other.get('.add-row button').element.disabled).toBe(false))
    expect(await cached()).toEqual([])
    expect(other.text()).not.toContain(a.name)
  } finally {
    other.unmount()
  }
})

it.each(['rename', 'remove'])(
  '同账号一窗 %s，另一窗新增，离线缓存与重连后的服务端一致',
  async (action) => {
    const c = { id: 4, name: '漏写条件' }
    render()
    await ready()
    const other = anotherManager()
    try {
      await vi.waitFor(() => expect(other.get('.add-row button').element.disabled).toBe(false))
      if (action === 'rename') {
        await page.get('.row .mini').trigger('click')
        await page.get('.inline-input').setValue(b.name)
        await page.get('.mini.ok').trigger('click')
        await vi.waitFor(() => expect(page.get('.row-name').text()).toBe(b.name))
      } else {
        await page.get('.mini.danger').trigger('click')
        confirmOk()
        await vi.waitFor(() => expect(page.find('.row-name').exists()).toBe(false))
      }
      const expected = action === 'rename' ? [b, c] : [c]
      api.create.mockResolvedValueOnce(c)
      api.list.mockResolvedValue({ custom: expected })
      await addReason(other, c.name)
      await vi.waitFor(() => expect(other.text()).toContain(c.name))
      expect(await cached()).toEqual(expected)
      await network(false)
      render(MistakeEditView)
      await vi.waitFor(() => expect(reason(c.name)).toBeTruthy())
      expect(reason(a.name)).toBeUndefined()
      await network(true)
      await vi.waitFor(() => expect(page.text()).not.toContain('离线中'))
      expect(await cached()).toEqual(expected)
    } finally {
      other.unmount()
    }
  },
)

it('另一窗改名后，旧输入框提交不能覆盖新名称', async () => {
  render()
  await ready()
  const other = anotherManager()
  try {
    await vi.waitFor(() => expect(other.get('.add-row button').element.disabled).toBe(false))
    await page.get('.row .mini').trigger('click')
    await page.get('.inline-input').setValue('仍在输入的名称')
    await other.get('.row .mini').trigger('click')
    await other.get('.inline-input').setValue(b.name)
    await other.get('.mini.ok').trigger('click')
    await vi.waitFor(() => expect(other.text()).toContain(b.name))
    await vi.waitFor(() => expect(page.vm.$.setupState.custom[0].name).toBe(b.name))
    await page.get('.mini.ok').trigger('click')
    expect(api.rename).toHaveBeenCalledTimes(1)
    expect(await cached()).toEqual([b])
    expect(mocks.toast).toHaveBeenCalledWith('此错因已变更，请核对最新名称。')
  } finally {
    other.unmount()
  }
})

it('同一错因改名回执迟于删除，不复活已删除的记录', async () => {
  render()
  await ready()
  const other = anotherManager()
  try {
    await vi.waitFor(() => expect(other.get('.add-row button').element.disabled).toBe(false))
    const gate = Promise.withResolvers()
    api.rename.mockReturnValueOnce(gate.promise)
    await page.get('.row .mini').trigger('click')
    await page.get('.inline-input').setValue(b.name)
    await page.get('.mini.ok').trigger('click')
    await other.get('.mini.danger').trigger('click')
    confirmOk()
    await vi.waitFor(() => expect(other.find('.row-name').exists()).toBe(false))
    api.list.mockResolvedValue({ custom: [] })
    gate.resolve(b)
    await vi.waitFor(() => expect(api.list).toHaveBeenCalledTimes(3))
    await ready()
    expect(await cached()).toEqual([])
    expect(page.find('.row').exists()).toBe(false)
  } finally {
    other.unmount()
  }
})

it('新增回执到达前另一窗已读取并删除该项，断网后不把旧名称写回', async () => {
  api.list.mockResolvedValue({ custom: [] })
  render()
  await ready()
  const gate = Promise.withResolvers()
  api.create.mockReturnValueOnce(gate.promise)
  await addReason(page, a.name)
  api.list.mockResolvedValueOnce({ custom: [a] })
  const other = anotherManager()
  try {
    await vi.waitFor(() => expect(other.get('.add-row button').element.disabled).toBe(false))
    await other.get('.mini.danger').trigger('click')
    confirmOk()
    await vi.waitFor(async () => expect(await cached()).toEqual([]))
    await network(false)
    gate.resolve(a)
    await vi.waitFor(() => expect(page.vm.$.setupState.saving).toBe(false))
    expect(await cached()).toEqual([])
    expect(api.list).toHaveBeenCalledTimes(2)
    render(MistakeEditView)
    await flushPromises()
    expect(reason(a.name)).toBeUndefined()
  } finally {
    other.unmount()
  }
})

it('删除回执迟到时不能删除另一窗已从服务端读到的同编号新错因', async () => {
  render()
  await ready()
  const gate = Promise.withResolvers()
  api.remove.mockReturnValueOnce(gate.promise)
  await page.get('.mini.danger').trigger('click')
  confirmOk()
  await vi.waitFor(() => expect(api.remove).toHaveBeenCalledTimes(1))
  api.list.mockResolvedValue({ custom: [b] })
  const other = anotherManager()
  try {
    await vi.waitFor(async () => expect(await cached()).toEqual([b]))
    await network(false)
    gate.resolve({})
    await vi.waitFor(() => expect(page.vm.$.setupState.saving).toBe(false))
    expect(await cached()).toEqual([b])
    render(MistakeEditView)
    await vi.waitFor(() => expect(reason(b.name)).toBeTruthy())
    expect(reason(a.name)).toBeUndefined()
  } finally {
    other.unmount()
  }
})

it('并发删除其他错因不阻止新增，删除后发起的新请求可复用编号', async () => {
  const c = { id: 4, name: '遗漏单位' }
  render()
  await ready()
  const other = anotherManager()
  try {
    await vi.waitFor(() => expect(other.get('.add-row button').element.disabled).toBe(false))
    const gate = Promise.withResolvers()
    api.create.mockReturnValueOnce(gate.promise).mockResolvedValueOnce(b)
    await addReason(page, c.name)
    await other.get('.mini.danger').trigger('click')
    confirmOk()
    await vi.waitFor(async () => expect(await cached()).toEqual([]))
    gate.resolve(c)
    await vi.waitFor(async () => expect(await cached()).toEqual([c]))
    await ready()
    await addReason(page, b.name)
    await vi.waitFor(async () => expect(await cached()).toEqual([b, c]))
    expect(api.list).toHaveBeenCalledTimes(2)
    expect(JSON.stringify(await db.kv.get('mistake:reasons:v1'))).not.toContain(a.name)
  } finally {
    other.unmount()
  }
})

it('完整列表发现删除后也拦截迟到新增，记录有界且联网重新核对', async () => {
  const key = 'mistake:reasons:v1'
  const prior = Array.from({ length: 30 }, (_, i) => ({ id: i + 10, revision: i + 1 }))
  await db.kv.put({ key, owner: 701, value: [], revision: 30, removed: prior })
  api.list.mockResolvedValue({ custom: [] })
  render()
  await ready()
  const gate = Promise.withResolvers()
  api.create.mockReturnValueOnce(gate.promise)
  await addReason(page, a.name)
  api.list.mockResolvedValueOnce({ custom: [a] })
  const other = anotherManager()
  try {
    await vi.waitFor(async () => expect(await cached()).toEqual([a]))
    await other.vm.$.setupState.refresh()
    expect(await cached()).toEqual([])
    const { removed, revision } = await db.kv.get(key)
    expect(removed).toEqual([...prior.slice(1), { id: a.id, revision }])
    gate.resolve(a)
    await vi.waitFor(() => expect(api.list).toHaveBeenCalledTimes(4))
    await ready()
    expect(await cached()).toEqual([])
    expect(mocks.toast).toHaveBeenCalledWith('错因已变更，请核对最新列表。')
  } finally {
    other.unmount()
  }
})

it.each(['rename', 'remove'])(
  '独立端改名后，基于旧版本的 %s 被拒绝并刷回最新错因',
  async (action) => {
    const initial = { ...a, version: 'a'.repeat(64) }
    const latest = { ...b, version: 'b'.repeat(64) }
    api.list.mockResolvedValueOnce({ custom: [initial] }).mockResolvedValue({ custom: [latest] })
    api[action].mockRejectedValueOnce(Object.assign(new Error('此错因已变更'), { status: 409 }))
    render()
    await ready()
    if (action === 'rename') {
      await page.get('.row .mini').trigger('click')
      await page.get('.inline-input').setValue('保留输入草稿')
      await page.get('.mini.ok').trigger('click')
      expect(api.rename).toHaveBeenCalledWith(a.id, '保留输入草稿', initial.version)
    } else {
      await page.get('.row .danger').trigger('click')
      confirmOk()
      await vi.waitFor(() => expect(api.remove).toHaveBeenCalledWith(a.id, initial.version))
    }
    await vi.waitFor(async () => expect(await cached()).toEqual([latest]))
    expect(api[action]).toHaveBeenCalledTimes(1)
    if (action === 'rename') {
      expect(page.get('.inline-input').element.value).toBe('保留输入草稿')
      expect(page.get('.row [role="status"]').text()).toContain(b.name)
      await page.get('[aria-label="取消修改"]').trigger('click')
    }
    expect(page.get('.row-name').text()).toBe(b.name)
    await network(false)
    render()
    await vi.waitFor(() => expect(page.get('.row-name').text()).toBe(b.name))
    expect(page.get('.add-row button').element.disabled).toBe(true)
  },
)

it.each(['rename', 'remove'])(
  '两窗口重连列表交错并有新增，离线重开保留服务端最终 %s 结果',
  async (action) => {
    const old = { ...a, version: '1'.repeat(64) }
    const renamed = { ...b, version: '2'.repeat(64) }
    const added = { id: 4, name: '忽略范围', version: '3'.repeat(64) }
    const expected = action === 'rename' ? [renamed, added] : [added]
    const historical = { id: 'old', reason: a.name, content: '旧题', _rev: 5 }
    await db.mistakes.put(historical)
    api.list.mockResolvedValue({ custom: [old] })
    render()
    await ready()
    const other = anotherManager()
    try {
      await vi.waitFor(() => expect(other.get('.add-row button').element.disabled).toBe(false))
      await network(false)
      const earlier = Promise.withResolvers()
      const latest = Promise.withResolvers()
      api.list
        .mockReturnValueOnce(earlier.promise)
        .mockReturnValueOnce(latest.promise)
        .mockResolvedValue({ custom: expected })
      await network(true)
      await vi.waitFor(() => expect(api.list).toHaveBeenCalledTimes(4))
      // 两个请求基于相同的缓存修订，旧列表先落库，随后才收到包含其他端修改的完整列表。
      earlier.resolve({ custom: [old, added] })
      await vi.waitFor(async () => expect(await cached()).toEqual([old, added]))
      latest.resolve({ custom: expected })
      await vi.waitFor(() =>
        expect([page, other].every((view) => !view.get('.add-row button').element.disabled)).toBe(
          true,
        ),
      )
      expect(await cached()).toEqual(expected)
      for (const view of [page, other]) {
        await vi.waitFor(() =>
          expect(view.findAll('.row-name').map((row) => row.text())).toEqual(
            expected.map((x) => x.name),
          ),
        )
      }
      await network(false)
      render(MistakeEditView)
      await vi.waitFor(() => expect(reason(added.name)).toBeTruthy())
      expect(reason(old.name)).toBeUndefined()
      if (action === 'rename') expect(reason(renamed.name)).toBeTruthy()
      expect(await db.mistakes.get(historical.id)).toEqual(historical)
      expect(await db.outbox.count()).toBe(0)
    } finally {
      other.unmount()
    }
  },
)

it.each(['rename', 'remove'])('另一窗口 A → B → A 后旧 %s 确认不能凭同名写入', async (action) => {
  const first = { ...a, version: '1'.repeat(64) }
  const next = { ...b, version: '2'.repeat(64) }
  const last = { ...a, version: '3'.repeat(64) }
  api.list.mockResolvedValue({ custom: [first] })
  api.rename.mockResolvedValueOnce(next).mockResolvedValueOnce(last)
  render()
  await ready()
  const other = anotherManager()
  try {
    await vi.waitFor(() => expect(other.get('.add-row button').element.disabled).toBe(false))
    if (action === 'rename') {
      await page.get('.row .mini').trigger('click')
      await page.get('.inline-input').setValue('保留草稿')
    } else await page.get('.mini.danger').trigger('click')
    for (const target of [next, last]) {
      await other.get('.row .mini').trigger('click')
      await other.get('.inline-input').setValue(target.name)
      await other.get('.mini.ok').trigger('click')
      await vi.waitFor(() => expect(page.vm.$.setupState.custom[0]).toEqual(target))
    }
    if (action === 'rename') await page.get('.mini.ok').trigger('click')
    else confirmOk()
    await flushPromises()
    expect(api.rename.mock.calls).toEqual([
      [a.id, b.name, first.version],
      [a.id, a.name, next.version],
    ])
    expect(api.remove).not.toHaveBeenCalled()
    expect(await cached()).toEqual([last])
    expect(mocks.toast).toHaveBeenCalledWith('此错因已变更，请核对最新名称。')
    await network(false)
    render(MistakeEditView)
    await vi.waitFor(() => expect(reason(a.name)).toBeTruthy())
    expect(reason(b.name)).toBeUndefined()
  } finally {
    other.unmount()
  }
})

it('重读期间再次有并发写入时保留新缓存并限制自动重试', async () => {
  render()
  await ready()
  const other = anotherManager()
  try {
    await vi.waitFor(() => expect(other.get('.add-row button').element.disabled).toBe(false))
    const first = Promise.withResolvers()
    const second = Promise.withResolvers()
    api.list.mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise)
    const refreshing = page.vm.$.setupState.refresh()
    await vi.waitFor(() => expect(api.list).toHaveBeenCalledTimes(3))
    const c = { id: 4, name: '看错符号' }
    const d = { id: 5, name: '代入错误' }
    api.create.mockResolvedValueOnce(c).mockResolvedValueOnce(d)
    await addReason(other, c.name)
    await vi.waitFor(async () => expect(await cached()).toEqual([a, c]))
    first.resolve({ custom: [a] })
    await vi.waitFor(() => expect(api.list).toHaveBeenCalledTimes(4))
    await addReason(other, d.name)
    await vi.waitFor(async () => expect(await cached()).toEqual([a, c, d]))
    second.resolve({ custom: [a, c] })
    await refreshing
    expect(api.list).toHaveBeenCalledTimes(4)
    expect(await cached()).toEqual([a, c, d])
    expect(page.get('.add-row button').element.disabled).toBe(true)
    api.list.mockResolvedValue({ custom: [a, c, d] })
    await page.get('.notice button').trigger('click')
    await ready()
    expect(await cached()).toEqual([a, c, d])
  } finally {
    other.unmount()
  }
})

it('三窗同时重连拿到相同列表时全部恢复可写，无需互相重试', async () => {
  const latest = { ...a, version: '2'.repeat(64) }
  await network(false)
  render()
  const views = [page, anotherManager(), anotherManager()]
  try {
    const gate = Promise.withResolvers()
    api.list.mockReturnValue(gate.promise)
    await network(true)
    await vi.waitFor(() => expect(api.list).toHaveBeenCalledTimes(3))
    gate.resolve({ custom: [latest] })
    await vi.waitFor(() => {
      for (const view of views) expect(view.vm.$.setupState.loading).toBe(false)
    })
    for (const view of views) {
      expect(view.get('.add-row button').element.disabled).toBe(false)
      expect(view.get('.row-name').text()).toBe(a.name)
    }
    expect(api.list).toHaveBeenCalledTimes(3)
    expect(await cached()).toEqual([latest])
  } finally {
    for (const view of views.slice(1)) view.unmount()
  }
})
