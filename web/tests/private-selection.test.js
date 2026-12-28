// @vitest-environment happy-dom
import { reactive } from 'vue'
import { useAuthStore } from '../src/features/account/stores/auth'
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import PersonalText from '../src/features/community/components/PersonalText.vue'
import { http } from '../src/platform/http/client'

vi.mock('../src/platform/http/client', () => ({ http: { get: vi.fn(), post: vi.fn() } }))
vi.mock('../src/shared/composables/useConfirm', () => ({ askConfirm: async () => true }))
vi.mock('../src/platform/db', () => ({
  activeAccountId: () => 302,
  localAccountScope: () => ({ isCurrent: () => true }),
}))
vi.mock('../src/features/account/stores/auth', () => ({
  useAuthStore: vi.fn(() => ({ user: { id: 302 } })),
}))

it('重复引文须重选，补充字符前后按码点提交，换版清除上次选择', async () => {
  const mark = { id: 'note', start: 1, end: 3, quote: '极限', note: '后者', kind: 'note' }
  const page = {
    key: 'unit',
    title: '定义',
    version: 2,
    latest: 2,
    text: '甲极限📚乙极限',
    marks: [],
  }
  const old = { ...page, version: 1, text: '📚极限', marks: [mark] }
  http.get.mockImplementation(async (url) =>
    url.endsWith('/1') ? old : url.endsWith('/2') ? page : [page],
  )
  const view = mount(PersonalText)
  const button = (name) => view.findAll('button').find((b) => b.text() === name)
  const click = async (name) => {
    await button(name).trigger('click')
    await flushPromises()
  }
  await click('我的私人文本')
  await view.get('select').setValue('unit')
  await flushPromises()
  await click('上一版')
  await click('复制到最新版')
  expect(http.post).not.toHaveBeenCalled()
  const field = view.get('[aria-label="新版原文选区"]')
  field.element.setSelectionRange(5, 7)
  await field.trigger('select')
  expect(button('复制到此选区').element.disabled).toBe(true)
  field.element.setSelectionRange(6, 8)
  await field.trigger('select')
  await click('复制到此选区')
  expect(http.post).toHaveBeenCalledWith('/v3/passages/unit/1/marks/note/copy', {
    target_version: 2,
    start: 5,
    confirmed: true,
    selection: { start: 5, end: 7, quote: '极限' },
  })
  expect(view.find('[aria-label="新版原文选区"]').exists()).toBe(false)
  view.unmount()
})

it('PDF 按物理页跳转，重复文字定位在原位置，空白页保留且跨页书签标明始末', async () => {
  const item = {
    key: 'p',
    version: 1,
    latest: 1,
    title: '页码',
    text: '📖Repeat\n\nRepeat\nEnd',
    pdf: {
      pages: [
        { page: 1, start: 0, end: 7 },
        { page: 2, start: 8, end: 8 },
        { page: 3, start: 9, end: 15 },
        { page: 4, start: 16, end: 19 },
      ],
    },
    marks: [{ id: 'm', kind: 'bookmark', start: 9, end: 19, quote: 'Repeat\nEnd', pages: [3, 4] }],
  }
  http.get.mockResolvedValueOnce([item]).mockResolvedValueOnce(item)
  const w = mount(PersonalText)
  await w.get('button').trigger('click')
  await flushPromises()
  await w.get('[aria-label="我的文本"]').setValue('p')
  await flushPromises()
  await w.get('[aria-label="跳转 PDF 原页"]').setValue('3')
  const el = w.get('[aria-label="资料原文"]').element
  expect(el.selectionStart).toBe(10)
  expect(el.selectionEnd).toBe(16)
  expect(w.text()).toContain('第 3 至 4 页')
  await w.get('[aria-label="跳转 PDF 原页"]').setValue('2')
  expect(el.selectionStart).toBe(el.selectionEnd)
  expect(w.text()).toContain('本页未提取到文字')
  await w.get('li button').trigger('click')
  expect(el.selectionStart).toBe(10)
  expect(el.selectionEnd).toBe(20)
  w.unmount()
})

it('核对只在本机比较当前版本原件，拒绝超限文件并清除旧结果', async () => {
  const bytes = new TextEncoder().encode('abc')
  const item = {
    key: 'p',
    version: 2,
    latest: 2,
    title: '原件',
    text: 'Same',
    marks: [],
    pdf: {
      pages: [{ page: 1, start: 0, end: 4 }],
      sha256: 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad',
    },
  }
  const old = { ...item, version: 1, pdf: { ...item.pdf, sha256: '0'.repeat(64) } }
  http.get.mockResolvedValueOnce([item]).mockResolvedValueOnce(item).mockResolvedValueOnce(old)
  const w = mount(PersonalText)
  await w.get('button').trigger('click')
  await flushPromises()
  await w.get('[aria-label="我的文本"]').setValue('p')
  await flushPromises()
  vi.clearAllMocks()
  const check = async (file) => {
    const picker = w.get('[aria-label="选择本地 PDF 核对"]')
    Object.defineProperty(picker.element, 'files', { value: [file], configurable: true })
    await picker.trigger('change')
    await flushPromises()
  }
  const file = { size: bytes.length, arrayBuffer: () => bytes.buffer }
  await check(file)
  await vi.waitFor(() => expect(w.text()).toContain('与第 2 版原件一致'))
  const oversized = { size: 8 * 1024 ** 2 + 1, arrayBuffer: vi.fn() }
  await check(oversized)
  expect(w.text()).toContain('PDF 不能超过 8 MiB')
  expect(w.text()).not.toContain('与第 2 版原件一致')
  expect(oversized.arrayBuffer).not.toHaveBeenCalled()
  expect(http.get).not.toHaveBeenCalled()
  await check(file)
  await vi.waitFor(() => expect(w.text()).toContain('与第 2 版原件一致'))
  await w
    .findAll('button')
    .find((b) => b.text() === '上一版')
    .trigger('click')
  await flushPromises()
  expect(w.text()).not.toContain('与第 2 版原件一致')
  await check(file)
  await vi.waitFor(() => expect(w.text()).toContain('与第 1 版原件不一致'))
  await check({
    size: 8,
    arrayBuffer: async () => {
      throw new Error('private-name.pdf')
    },
  })
  expect(w.text()).toContain('无法核对文件')
  expect(w.text()).not.toContain('private-name.pdf')
  expect(w.text()).not.toContain('与第 1 版原件不一致')
  expect(http.get).toHaveBeenCalledTimes(1)
  expect(http.post).not.toHaveBeenCalled()
  w.unmount()
})

it('读取本地原件期间换号，丢弃迟到的字节并关闭私人文本', async () => {
  const auth = reactive({ user: { id: 302 } })
  useAuthStore.mockReturnValueOnce(auth)
  const page = {
    key: 'p',
    version: 1,
    latest: 1,
    title: '原件',
    text: 'Same',
    marks: [],
    pdf: { pages: [{ page: 1, start: 0, end: 4 }], sha256: '0'.repeat(64) },
  }
  http.get.mockResolvedValueOnce([page]).mockResolvedValueOnce(page)
  const w = mount(PersonalText)
  await w.get('button').trigger('click')
  await flushPromises()
  await w.get('[aria-label="我的文本"]').setValue('p')
  await flushPromises()
  let resolve
  const pending = new Promise((done) => {
    resolve = done
  })
  const digest = vi.spyOn(crypto.subtle, 'digest')
  try {
    const picker = w.get('[aria-label="选择本地 PDF 核对"]')
    Object.defineProperty(picker.element, 'files', {
      value: [{ size: 4, arrayBuffer: () => pending }],
      configurable: true,
    })
    await picker.trigger('change')
    expect(w.text()).toContain('正在本机核对')
    auth.user = { id: 303 }
    resolve(new ArrayBuffer(4))
    await flushPromises()
    expect(digest).not.toHaveBeenCalled()
    expect(w.text()).toBe('我的私人文本')
    expect(w.get('button').element.disabled).toBe(false)
  } finally {
    digest.mockRestore()
    w.unmount()
  }
})

it('PDF 版面按码点高亮跨页选区所在行，跳过空页，换版和换号不复用坐标', async () => {
  const auth = reactive({ user: { id: 302 } })
  useAuthStore.mockReturnValueOnce(auth)
  const pages = [
    { page: 1, start: 0, end: 5 },
    { page: 2, start: 6, end: 6 },
    { page: 3, start: 7, end: 9 },
  ]
  const item = {
    key: 'p',
    version: 2,
    latest: 2,
    title: '选区',
    text: '📖甲\n乙丙\n\n乙丙',
    pdf: {
      pages,
      layouts: {
        1: {
          aspect: 2,
          lines: [
            { start: 0, end: 2, box: [100, 100, 300, 200] },
            { start: 3, end: 5, box: [0, 0, 900, 600] },
          ],
        },
        3: { aspect: 0.5, lines: [{ start: 7, end: 9, box: [7000, 200, 8000, 900] }] },
      },
    },
    marks: [{ id: 'm', kind: 'bookmark', start: 3, end: 8, quote: '乙丙\n\n乙', pages: [1, 3] }],
  }
  const legacy = { ...item, version: 1, pdf: { pages } }
  http.get.mockResolvedValueOnce([item]).mockResolvedValueOnce(item).mockResolvedValueOnce(legacy)
  const w = mount(PersonalText)
  await w.get('button').trigger('click')
  await flushPromises()
  await w.get('[aria-label="我的文本"]').setValue('p')
  await flushPromises()
  await w.get('li button').trigger('click')
  const layout = w.get('[aria-label="PDF 选区版面"]')
  expect(layout.findAll('svg')).toHaveLength(2)
  expect(layout.findAll('rect.selected')).toHaveLength(2)
  expect(layout.get('rect.selected').attributes()).toMatchObject({
    x: '0',
    y: '0',
    width: '900',
    height: '600',
  })
  expect(layout.text()).toContain('第 1 页')
  expect(layout.text()).toContain('第 3 页')
  expect(layout.text()).not.toContain('第 2 页')
  const reader = w.get('textarea')
  reader.element.setSelectionRange(0, 2)
  await reader.trigger('select')
  expect(layout.findAll('rect').at(-1).classes()).toContain('selected')
  reader.element.setSelectionRange(6, 9)
  await reader.trigger('select')
  expect(w.get('[aria-label="跳转 PDF 原页"]').element.value).toBe('3')
  expect(layout.findAll('figure')).toHaveLength(1)
  await w.get('[aria-label="跳转 PDF 原页"]').setValue('2')
  expect(w.find('[aria-label="PDF 选区版面"]').exists()).toBe(false)
  await w.get('[aria-label="跳转 PDF 原页"]').setValue('3')
  expect(w.findAll('rect.selected')).toHaveLength(1)
  await w
    .findAll('button')
    .find((b) => b.text() === '上一版')
    .trigger('click')
  await flushPromises()
  await w.get('li button').trigger('click')
  expect(w.find('[aria-label="PDF 选区版面"]').exists()).toBe(false)
  expect(w.get('[aria-label="资料原文"]').element.selectionStart).toBe(4)
  auth.user = { id: 303 }
  await flushPromises()
  expect(w.text()).toBe('我的私人文本')
  w.unmount()
})
