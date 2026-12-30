// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { activateAccount, db } from '../src/db'
import { useAuthStore } from '../src/stores/auth'
import { useMistakesStore } from '../src/stores/mistakes'
import MistakesView from '../src/views/MistakesView.vue'
import { toastState } from '../src/composables/useToast'
import { confirmCancel, confirmOk, confirmState } from '../src/composables/useConfirm'

const push = vi.hoisted(() => vi.fn())
vi.mock('vue-router', () => ({ useRouter: () => ({ push, back: vi.fn() }) }))
let page, auth, store
const button = (name) => page.findAll('button').find((b) => b.text().includes(name))
const question = {
  id: 'same-local-id',
  content: '甲的错题',
  reason: '甲的自定义错因',
  analysis: '甲的私人解析',
  images: ['one', 'two', 'three', 'four'],
  answerImages: ['five'],
  subjectId: 'math',
  stage: 0,
  nextReviewAt: Date.now() - 1000,
}

beforeEach(async () => {
  push.mockClear()
  await activateAccount(851)
  auth = useAuthStore()
  auth.user = { id: 851 }
  store = useMistakesStore()
  await db.mistakes.put(question)
  await store.load()
  page = mount(MistakesView, { global: { stubs: { BlobImage: true } } })
  await page.get('[aria-label="搜索错题"]').setValue('甲的')
  await page.get('.mk-card').trigger('click')
  await page.get('.sheet button[aria-expanded="false"]').trigger('click')
  expect(page.text()).toContain(question.analysis)
})

afterEach(async () => {
  page.unmount()
  if (confirmState.visible) confirmCancel()
  sessionStorage.clear()
  vi.restoreAllMocks()
  toastState.list.splice(0)
  for (const id of [851, 852]) {
    await activateAccount(id)
    await db.delete()
  }
  await activateAccount(null)
})

async function switchBook(id) {
  auth.activatingAccount = true
  auth.sessionGeneration++
  auth.user = { id }
  await activateAccount(id)
  await db.mistakes.put({
    ...question,
    content: '新会话题目',
    reason: 'calc',
    images: [],
    answerImages: [],
    analysis: '',
  })
  await store.load(true)
  auth.activatingAccount = false
  await flushPromises()
}

it.each([851, 852])('转到账号 %i 的新会话时旧选图不能写入 AI 草稿', async (id) => {
  await button('让 AI 讲讲这道题').trigger('click')
  expect(page.find('.ai-image-picker').exists()).toBe(true)
  const old = button('携带选中图片去 AI')
  await switchBook(id)
  await old.trigger('click')
  await flushPromises()
  expect(await db.kv.get('ai:draft')).toBeUndefined()
  expect(push).not.toHaveBeenCalled()
  expect(page.find('.ai-image-picker').exists()).toBe(false)
  expect(page.find('.mistake-detail-mask').exists()).toBe(false)
  expect(page.get('[aria-label="搜索错题"]').element.value).toBe('')
  expect(page.text()).not.toContain('甲的')
  await page.get('.mk-card').trigger('click')
  await button('让 AI 讲讲这道题').trigger('click')
  await vi.waitFor(() => expect(push).toHaveBeenCalledWith('/ai'))
  expect((await db.kv.get('ai:draft')).value.content).toContain('新会话题目')
})

it('账号切换进行中不展示旧账号的列表、解析和搜索词', async () => {
  auth.activatingAccount = true
  await flushPromises()
  expect(page.text()).not.toContain('甲的')
  expect(page.find('[aria-label="搜索错题"]').exists()).toBe(false)
  expect(page.find('.mistake-detail-mask').exists()).toBe(false)
})

it('退出时即使账号库还没有切回游客，也不再显示原题', async () => {
  auth.clear()
  await flushPromises()
  expect(page.text()).not.toContain('甲的')
  expect(page.find('.mk-card').exists()).toBe(false)
  expect(page.find('.mistake-detail-mask').exists()).toBe(false)
})

it('写入 AI 草稿期间重复确认只发起一次，换号后旧回执不能跳转', async () => {
  const receipt = Promise.withResolvers()
  const put = vi.spyOn(db.kv, 'put').mockReturnValue(receipt.promise)
  await button('让 AI 讲讲这道题').trigger('click')
  const confirm = button('携带选中图片去 AI')
  await confirm.trigger('click')
  await confirm.trigger('click')
  await vi.waitFor(() => expect(put).toHaveBeenCalled())
  await switchBook(852)
  receipt.resolve()
  await flushPromises()
  expect(push).not.toHaveBeenCalled()
  expect(put).toHaveBeenCalledTimes(1)
  expect(await db.kv.get('ai:draft')).toBeUndefined()
})

it.each(['remove', 'review'])('离开并重新登录后 %s 回执不影响当前同编号详情', async (action) => {
  const receipt = Promise.withResolvers()
  vi.spyOn(store, action).mockReturnValueOnce(receipt.promise)
  await page
    .get(action === 'remove' ? '.ra-btn.danger' : '.review-actions .btn-primary')
    .trigger('click')
  await switchBook(852)
  await page.get('[aria-label="搜索错题"]').setValue('')
  await page.get('.mk-card').trigger('click')
  const buttons = () => [page.get('.ra-btn.danger'), page.get('.review-actions .btn-primary')]
  expect(buttons().some((b) => b.element.disabled)).toBe(false)
  receipt.resolve(action === 'remove' ? 'deleted' : { advanced: true })
  await flushPromises()
  expect(page.get('.dk-content').text()).toBe('新会话题目')
  expect(toastState.list).toHaveLength(0)
})

const sessionKey = 'yanshi:ai-draft-text:851'
async function transfer() {
  await button('让 AI 讲讲这道题').trigger('click')
  await button('携带选中图片去 AI').trigger('click')
}
async function expectConfirmation() {
  await vi.waitFor(() => expect(confirmState.visible || push.mock.calls.length > 0).toBe(true))
  expect(confirmState.visible).toBe(true)
  expect(push).not.toHaveBeenCalled()
}
it('原有文字、图片和文档在取消时保留，确认后用同一道题的图文替换', async () => {
  const prior = {
    key: 'ai:draft',
    value: { content: '原文', images: ['原图'], documents: [{ name: '旧资料' }] },
  }
  await db.kv.put(prior)
  sessionStorage.setItem(sessionKey, '正在编辑的原文')
  await transfer()
  await expectConfirmation()
  confirmCancel()
  await flushPromises()
  expect(await db.kv.get('ai:draft')).toEqual(prior)
  expect(sessionStorage.getItem(sessionKey)).toBe('正在编辑的原文')
  await button('携带选中图片去 AI').trigger('click')
  await expectConfirmation()
  confirmOk()
  await vi.waitFor(() => expect(push).toHaveBeenCalledWith('/ai'))
  expect(sessionStorage.getItem(sessionKey)).toBeNull()
  const saved = (await db.kv.get('ai:draft')).value
  expect(saved.content).toContain('甲的错题')
  expect(saved.images).toEqual(question.images)
  expect(saved.documents).toBeUndefined()
})
it('其他窗口在确认期间保存了新内容时不覆盖、不跳转', async () => {
  await db.kv.put({ key: 'ai:draft', value: { images: ['未发送的图片'] } })
  await transfer()
  await expectConfirmation()
  const latest = { key: 'ai:draft', value: { content: '另一个窗口的新草稿' } }
  await db.kv.put(latest)
  confirmOk()
  await vi.waitFor(() => expect(toastState.list.at(-1)?.msg).toContain('草稿已变更'))
  expect(await db.kv.get('ai:draft')).toEqual(latest)
  expect(push).not.toHaveBeenCalled()
})
it('只有会话缓存时也需确认，换号会自动撤销替换', async () => {
  sessionStorage.setItem(sessionKey, '尚未写入本机的文字')
  await transfer()
  await expectConfirmation()
  await switchBook(852)
  expect(confirmState.visible).toBe(false)
  expect(await db.kv.get('ai:draft')).toBeUndefined()
  expect(push).not.toHaveBeenCalled()
  expect(sessionStorage.getItem(sessionKey)).toBe('尚未写入本机的文字')
})
it('已清空的会话文字不会遮住刚转入的题目', async () => {
  sessionStorage.setItem(sessionKey, '')
  await transfer()
  await vi.waitFor(() => expect(push).toHaveBeenCalledWith('/ai'))
  expect(sessionStorage.getItem(sessionKey)).toBeNull()
})
