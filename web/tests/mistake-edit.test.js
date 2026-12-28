// @vitest-environment happy-dom
import { Blob as NativeBlob } from 'node:buffer'
import Dexie from 'dexie'
import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { getActivePinia } from 'pinia'
import MistakeEditView from '../src/features/study/pages/MistakeEditView.vue'
import { db, activateAccount } from '../src/platform/db'
import { useSubjectsStore } from '../src/features/study/stores/subjects'
import { useMistakesStore } from '../src/features/study/stores/mistakes'
import { useAuthStore } from '../src/features/account/stores/auth'
import { aiApi, attachmentApi } from '../src/api'
import { enqueueRecord } from '../src/platform/sync/engine'
import { readFileSync } from 'node:fs'
import { todayKey, mdWeekLabel } from '../src/shared/utils/date'

const mocks = vi.hoisted(() => ({ push: vi.fn(), replace: vi.fn(), toast: vi.fn(), query: {} }))
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: mocks.push, replace: mocks.replace, back: vi.fn() }),
  useRoute: () => ({ query: mocks.query }),
}))
vi.mock('../src/api', () => ({
  errorTypeApi: { list: vi.fn().mockResolvedValue({ custom: [] }) },
  aiApi: { enabled: vi.fn().mockResolvedValue({ enabled: false }), extractMistake: vi.fn() },
  attachmentApi: { uploadImage: vi.fn(), remove: vi.fn().mockResolvedValue({}) },
}))
vi.mock('../src/shared/composables/useToast', () => ({ useToast: () => ({ toast: mocks.toast }) }))
vi.mock('../src/platform/sync/engine', () => ({ enqueueRecord: vi.fn(), enqueueDelete: vi.fn() }))

let wrapper
beforeEach(async () => {
  vi.stubGlobal('Blob', NativeBlob)
  await activateAccount(null)
  mocks.query = {}
  useSubjectsStore().list = [{ id: 'math', name: '数学', archived: 0, order: 0 }]
})
afterEach(async () => {
  wrapper?.unmount()
  db.close()
  for (const name of await Dexie.getDatabaseNames()) await Dexie.delete(name)
  await activateAccount(null)
})
function render() {
  wrapper = mount(MistakeEditView, {
    global: { plugins: [getActivePinia()], stubs: { BlobImage: true } },
  })
  return wrapper
}
const saveButton = () => wrapper.get('button.btn-tomato')
const contentInput = () => wrapper.get('textarea[placeholder^="题目"]')

it('支持图片的账号可识别截图，核对并应用后仍要手动保存错题', async () => {
  useAuthStore().user = { id: 1 }
  aiApi.enabled.mockResolvedValueOnce({ enabled: true, vision: true, model_vision: true })
  aiApi.extractMistake.mockResolvedValueOnce({ content: '求不定积分', reason: 'method' })
  attachmentApi.uploadImage.mockResolvedValueOnce({ key: 'ai/current-screenshot' })
  render()
  await flushPromises()
  const picker = wrapper.get('input[type="file"]')
  Object.defineProperty(picker.element, 'files', {
    value: [new File(['demo'], 'exercise.png', { type: 'image/png' })],
  })
  await picker.trigger('change')
  expect(attachmentApi.uploadImage).not.toHaveBeenCalled()
  await wrapper.get('.capture button').trigger('click')
  await flushPromises()
  expect(aiApi.extractMistake).toHaveBeenCalledWith('ai/current-screenshot')
  expect(attachmentApi.remove).toHaveBeenCalledWith('ai/current-screenshot')
  await wrapper.get('.capture .result button').trigger('click')
  expect(contentInput().element.value).toBe('求不定积分')
  expect(await db.mistakes.count()).toBe(0)
})

it('点击收录保存文字内容与标签，不等待网络上传', async () => {
  render()
  await contentInput().setValue('纯文字错题001')
  await wrapper
    .findAll('button')
    .find((button) => button.text() === '真题')
    .trigger('click')
  await saveButton().trigger('click')
  await vi.waitFor(() => expect(mocks.replace).toHaveBeenCalledWith('/mistakes'))
  const [saved] = await db.mistakes.toArray()
  expect(saved).toMatchObject({ content: '纯文字错题001', tags: ['真题'] })
  expect(saved.images).toHaveLength(0)
  expect(saved.answerImages).toHaveLength(0)
  expect(attachmentApi.uploadImage).not.toHaveBeenCalled()
})

it('保存中禁用按钮且重复点击只写一次', async () => {
  const store = useMistakesStore()
  let complete
  const add = vi.spyOn(store, 'add').mockImplementation(
    () =>
      new Promise((resolve) => {
        complete = resolve
      }),
  )
  render()
  await contentInput().setValue('防止重复')
  await saveButton().trigger('click')
  expect(saveButton().attributes('disabled')).toBeDefined()
  expect(saveButton().text()).toContain('保存中')
  await saveButton().trigger('click')
  expect(add).toHaveBeenCalledTimes(1)
  complete({ id: 'once' })
  await flushPromises()
  expect(mocks.replace).toHaveBeenCalledTimes(1)
})

it('保存报错后明确提示、保留输入并允许重试', async () => {
  const store = useMistakesStore()
  const add = vi.spyOn(store, 'add').mockRejectedValueOnce(new Error('disk full'))
  vi.spyOn(console, 'error').mockImplementation(() => {})
  render()
  await contentInput().setValue('失败后仍保留')
  await saveButton().trigger('click')
  await flushPromises()
  expect(mocks.toast).toHaveBeenCalledWith(expect.stringContaining('保存失败'))
  expect(contentInput().element.value).toBe('失败后仍保留')
  expect(saveButton().attributes('disabled')).toBeUndefined()
  expect(mocks.replace).not.toHaveBeenCalled()
  add.mockRestore()
  await saveButton().trigger('click')
  await vi.waitFor(() => expect(mocks.replace).toHaveBeenCalledWith('/mistakes'))
  expect(await db.mistakes.count()).toBe(1)
})

it('空表单先校验，既不保存也不上传', async () => {
  const add = vi.spyOn(useMistakesStore(), 'add')
  render()
  await saveButton().trigger('click')
  expect(mocks.toast).toHaveBeenCalledWith('请先写下题干或笔记')
  expect(add).not.toHaveBeenCalled()
  expect(attachmentApi.uploadImage).not.toHaveBeenCalled()
})

it('编辑保存修改原记录，保留原图片 key，不可再传新图', async () => {
  const row = await useMistakesStore().add({ content: '原错题', images: ['mistake/existing-key'] })
  mocks.query = { id: row.id }
  render()
  await flushPromises()
  // 已上传的图片仍可查看，但全程没有任何上传入口
  expect(wrapper.findAll('.img-cell')).toHaveLength(1)
  expect(wrapper.findAll('input[type="file"]')).toHaveLength(0)
  await contentInput().setValue('修改后的错题')
  expect(saveButton().text()).toContain('保存修改')
  await saveButton().trigger('click')
  await vi.waitFor(() => expect(mocks.replace).toHaveBeenCalledWith('/mistakes'))
  const saved = await db.mistakes.get(row.id)
  expect(saved.content).toBe('修改后的错题')
  expect(saved.images).toEqual(['mistake/existing-key'])
  expect(saved.answerImages).toEqual([])
  expect(await db.mistakes.count()).toBe(1)
})

it('AI 录入错题预填：查询参数只填表单，不保存', async () => {
  mocks.query = {
    subjectId: 'math',
    content: '预填题干',
    chapter: '第三章',
    idea: '我的思路',
    analysis: '解析',
  }
  render()
  await flushPromises()
  expect(contentInput().element.value).toBe('预填题干')
  expect(wrapper.get('input[placeholder^="如：极限"]').element.value).toBe('第三章')
  expect(wrapper.get('textarea[placeholder^="这道题的关键"]').element.value).toBe('我的思路')
  expect(wrapper.get('textarea[placeholder^="标准答案"]').element.value).toBe('解析')
  const { useMistakesStore } = await import('../src/features/study/stores/mistakes')
  expect(useMistakesStore().list).toHaveLength(0)
})

it.each([
  ['缺失', {}],
  ['未知', { subjectId: 'unknown' }],
  ['归档', { subjectId: 'archived' }],
])('预填科目%s时保留草稿，明确选科后才写入', async (_label, query) => {
  useSubjectsStore().list.push({ id: 'archived', name: '已归档科目', archived: 1, order: 1 })
  mocks.query = {
    ...query,
    content: '预填题干',
    chapter: '第三章',
    idea: '我的思路',
    analysis: '解析',
  }
  render()
  await flushPromises()
  await saveButton().trigger('click')
  await flushPromises()

  const math = wrapper.findAll('.pill-row .pill').find((button) => button.text() === '数学')
  expect(math.classes()).not.toContain('active')
  expect(mocks.toast).toHaveBeenCalledWith('请先选择所属科目')
  expect(contentInput().element.value).toBe('预填题干')
  expect(wrapper.get('textarea[placeholder^="标准答案"]').element.value).toBe('解析')
  expect(await db.mistakes.count()).toBe(0)
  expect(enqueueRecord).not.toHaveBeenCalled()
  expect(mocks.replace).not.toHaveBeenCalled()

  await math.trigger('click')
  await saveButton().trigger('click')
  await vi.waitFor(() => expect(mocks.replace).toHaveBeenCalledWith('/mistakes'))
  const [saved] = await db.mistakes.toArray()
  expect(saved).toMatchObject({
    subjectId: 'math',
    content: '预填题干',
    chapter: '第三章',
    idea: '我的思路',
    analysis: '解析',
  })
  expect(enqueueRecord).toHaveBeenCalledTimes(1)
})

it('无活动科目时，预填草稿必须明确选择其他／未分类', async () => {
  useSubjectsStore().list = []
  mocks.query = { content: '尚未分类的题干', subjectId: 'other' }
  render()
  await flushPromises()
  await saveButton().trigger('click')
  await flushPromises()
  expect(await db.mistakes.count()).toBe(0)
  expect(enqueueRecord).not.toHaveBeenCalled()

  const other = wrapper
    .findAll('.pill-row .pill')
    .find((button) => button.text() === '其他／未分类')
  expect(other.classes()).not.toContain('active')
  await other.trigger('click')
  await saveButton().trigger('click')
  await vi.waitFor(() => expect(mocks.replace).toHaveBeenCalledWith('/mistakes'))
  const [saved] = await db.mistakes.toArray()
  expect(saved).toMatchObject({ subjectId: 'other', content: '尚未分类的题干' })
  expect(enqueueRecord).toHaveBeenCalledTimes(1)
})

it('所属科目是色点胶囊：无裸 select，点胶囊切科目并随保存写入', async () => {
  useSubjectsStore().list = [
    { id: 'math', name: '数学', color: '#2563eb', archived: 0, order: 0 },
    { id: 'english', name: '英语', color: '#16a34a', archived: 0, order: 1 },
  ]
  render()
  await flushPromises()
  expect(wrapper.find('select').exists()).toBe(false)
  const pills = wrapper
    .findAll('.pill-row .pill')
    .filter((b) => ['数学', '英语'].includes(b.text()))
  expect(pills).toHaveLength(2)
  // 未选中态圆点取科目色；选中后胶囊背景取科目色、圆点变白
  // （样式序列化可能是 hex 也可能是 rgb，两者都接受）
  expect(pills[1].find('.dot').element.style.background).toMatch(/16a34a|22, 163, 74/)
  await pills[1].trigger('click')
  expect(pills[1].classes()).toContain('active')
  expect(pills[1].element.style.background).toMatch(/16a34a|22, 163, 74/)
  expect(pills[1].find('.dot').element.style.background).toMatch(/fff|255, 255, 255/)
  await contentInput().setValue('英语错题科目切换')
  await saveButton().trigger('click')
  await vi.waitFor(() => expect(mocks.replace).toHaveBeenCalledWith('/mistakes'))
  const [saved] = await db.mistakes.toArray()
  expect(saved.subjectId).toBe('english')
})

it('归到哪一天下方有中文提示，改日期后提示跟着变', async () => {
  render()
  await flushPromises()
  const dateInput = () => wrapper.get('input[type="date"]')
  expect(dateInput().element.value).toBe(todayKey())
  expect(wrapper.get('.date-hint').text()).toContain(`归到 ${mdWeekLabel(todayKey())}`)
  await dateInput().setValue('2027-12-25')
  expect(wrapper.get('.date-hint').text()).toContain(`归到 ${mdWeekLabel('2027-12-25')}`)
})

it('移动端底部留白不被无底栏规则压回 34px，日期提示不被保存栏盖住', async () => {
  // 本页保存栏是 fixed，但祖先 .workspace-section 带 transform，
  // 栏锚定在内容底部而非视口；全局 .app-main.no-tab .page（34px）
  // 会以更高特异度压过本页 scoped 的 128px 规则，提示会被盖住。
  // 本仓库 vitest 不注入 SFC <style>，按既有先例直接断言源码规则。
  const source = readFileSync('src/features/study/pages/MistakeEditView.vue', 'utf8').replace(
    /\s+/g,
    ' ',
  )
  expect(source).toContain(
    '.app-main.no-tab .page { padding-bottom: calc(128px + env(safe-area-inset-bottom)); }',
  )
})

it.each(['blocked', 'throw'])(
  '本机已收录但导航失败后重试只返回列表，不再次收录 (%s)',
  async (failure) => {
    await activateAccount(811)
    render()
    await contentInput().setValue('合成错题')
    if (failure === 'blocked')
      mocks.replace.mockResolvedValueOnce(new Error('fixture navigation blocked'))
    else mocks.replace.mockRejectedValueOnce(new Error('fixture navigation failed'))
    await saveButton().trigger('click')
    await vi.waitFor(() => expect(mocks.replace).toHaveBeenCalledTimes(1))
    await flushPromises()
    expect(await db.mistakes.count()).toBe(1)
    await saveButton().trigger('click')
    await vi.waitFor(() => expect(mocks.replace).toHaveBeenCalledTimes(2))
    expect(await db.mistakes.count()).toBe(1)
    expect(enqueueRecord).toHaveBeenCalledTimes(1)
  },
)

it('T17 离线重开仍能选择本人错因，换号不显示上个账号的选项', async () => {
  const { errorTypeApi } = await import('../src/api')
  await activateAccount(71)
  errorTypeApi.list.mockResolvedValueOnce({ custom: [{ id: 9, name: '漏掉负号' }] })
  render()
  await vi.waitFor(() => expect(wrapper.text()).toContain('漏掉负号'))
  wrapper.unmount()
  errorTypeApi.list.mockRejectedValueOnce(new TypeError('offline'))
  render()
  await vi.waitFor(() => expect(wrapper.text()).toContain('漏掉负号'))
  wrapper.unmount()
  await activateAccount(72)
  errorTypeApi.list.mockRejectedValueOnce(new TypeError('offline'))
  render()
  await flushPromises()
  expect(wrapper.text()).not.toContain('漏掉负号')
})
