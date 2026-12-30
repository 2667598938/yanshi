// @vitest-environment happy-dom
import { Blob as NativeBlob } from 'node:buffer'
import Dexie from 'dexie'
import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { getActivePinia } from 'pinia'
import MistakeEditView from '../src/views/MistakeEditView.vue'
import { draftPrefix } from '../src/utils/mistakeDraft'
import { prepareMistakeImage } from '../src/utils/mistakeImage'
import { db, activateAccount } from '../src/db'
import { useSubjectsStore } from '../src/stores/subjects'
import { useMistakesStore } from '../src/stores/mistakes'
import { useAuthStore } from '../src/stores/auth'
import { aiApi, attachmentApi } from '../src/api'
import { enqueueRecord } from '../src/sync/engine'
import { readFileSync } from 'node:fs'
import { todayKey, mdWeekLabel } from '../src/utils/date'
import { confirmOk, confirmCancel } from '../src/composables/useConfirm'

vi.mock('../src/utils/mistakeImage', () => ({ prepareMistakeImage: vi.fn() }))
const mocks = vi.hoisted(() => ({ push: vi.fn(), toast: vi.fn(), query: {} }))
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: mocks.push, back: vi.fn() }),
  useRoute: () => ({ query: mocks.query }),
}))
vi.mock('../src/api', () => ({
  errorTypeApi: { list: vi.fn().mockResolvedValue({ custom: [] }) },
  aiApi: { enabled: vi.fn().mockResolvedValue({ enabled: false }), extractMistake: vi.fn() },
  attachmentApi: { uploadImage: vi.fn(), remove: vi.fn().mockResolvedValue({}) },
}))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: mocks.toast }) }))
vi.mock('../src/sync/engine', () => ({ enqueueRecord: vi.fn(), enqueueDelete: vi.fn() }))

let wrapper
beforeEach(async () => {
  vi.stubGlobal('Blob', NativeBlob)
  await activateAccount(null)
  mocks.query = {}
  prepareMistakeImage
    .mockReset()
    .mockImplementation(async (file) => new NativeBlob([file.name], { type: 'image/jpeg' }))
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
    global: { plugins: [getActivePinia()], stubs: { BlobImage: true, RouterLink: true } },
  })
  return wrapper
}
const saveButton = () => wrapper.get('button.btn-tomato')
const contentInput = () => wrapper.get('textarea[placeholder^="题目"]')

it('支持图片的账号可识别截图，核对并应用后仍要手动保存错题', async () => {
  await signedIn(1)
  aiApi.enabled.mockResolvedValueOnce({ enabled: true, vision: true, model_vision: true })
  aiApi.extractMistake.mockResolvedValueOnce({ content: '求不定积分', reason: 'method' })
  attachmentApi.uploadImage.mockResolvedValueOnce({ key: 'ai/current-screenshot' })
  render()
  await flushPromises()
  const picker = wrapper.get('.capture input[type="file"]')
  Object.defineProperty(picker.element, 'files', {
    configurable: true,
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
  await vi.waitFor(() => expect(mocks.push).toHaveBeenCalledWith('/mistakes'))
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
  expect(mocks.push).toHaveBeenCalledTimes(1)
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
  expect(mocks.push).not.toHaveBeenCalled()
  add.mockRestore()
  await saveButton().trigger('click')
  await vi.waitFor(() => expect(mocks.push).toHaveBeenCalledWith('/mistakes'))
  expect(await db.mistakes.count()).toBe(1)
})

it('空表单先校验，既不保存也不上传', async () => {
  const add = vi.spyOn(useMistakesStore(), 'add')
  render()
  await saveButton().trigger('click')
  expect(mocks.toast).toHaveBeenCalledWith('请写下题干或笔记，或添加题目图')
  expect(add).not.toHaveBeenCalled()
  expect(attachmentApi.uploadImage).not.toHaveBeenCalled()
})

it('纯文字编辑保留原图片 key，不重新上传原图', async () => {
  const row = await useMistakesStore().add({ content: '原错题', images: ['mistake/existing-key'] })
  mocks.query = { id: row.id }
  render()
  await flushPromises()
  expect(wrapper.findAll('.img-cell')).toHaveLength(1)
  expect(wrapper.findAll('input[type="file"][multiple]')).toHaveLength(2)
  await contentInput().setValue('修改后的错题')
  expect(saveButton().text()).toContain('保存修改')
  await saveButton().trigger('click')
  await vi.waitFor(() => expect(mocks.push).toHaveBeenCalledWith('/mistakes'))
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
  const { useMistakesStore } = await import('../src/stores/mistakes')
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
  expect(mocks.push).not.toHaveBeenCalled()

  await math.trigger('click')
  await saveButton().trigger('click')
  await vi.waitFor(() => expect(mocks.push).toHaveBeenCalledWith('/mistakes'))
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
  await vi.waitFor(() => expect(mocks.push).toHaveBeenCalledWith('/mistakes'))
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
  await vi.waitFor(() => expect(mocks.push).toHaveBeenCalledWith('/mistakes'))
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
  const source = readFileSync('src/views/MistakeEditView.vue', 'utf8').replace(/\s+/g, ' ')
  expect(source).toContain(
    '.app-main.no-tab .page { padding-bottom: calc(128px + env(safe-area-inset-bottom)); }',
  )
})

function choose(label, names, camera = false) {
  const field = wrapper.get(`[aria-label="${label}"] input[${camera ? 'capture' : 'multiple'}]`)
  Object.defineProperty(field.element, 'files', {
    configurable: true,
    value: names.map((name) => new File(['pic'], name, { type: 'image/png' })),
  })
  return field.trigger('change')
}
async function paste(target, files) {
  const event = new Event('paste', { bubbles: true, cancelable: true })
  Object.defineProperty(event, 'clipboardData', { value: { files } })
  wrapper.get(target).element.dispatchEvent(event)
  await flushPromises()
  return event.defaultPrevented
}

it('离线只保存题图也能入库，题图和解析图独立排序，手动收录不调用 AI 或上传', async () => {
  render()
  await choose('题目图', ['q1', 'q2'])
  await flushPromises()
  await choose('解析图', ['a1'], true)
  await flushPromises()
  await wrapper.get('button[aria-label="前移题目图 2"]').trigger('click')
  await saveButton().trigger('click')
  await vi.waitFor(() => expect(mocks.push).toHaveBeenCalledWith('/mistakes'))
  const [row] = await db.mistakes.toArray()
  expect(row.content).toBe('')
  expect(await Promise.all(row.images.map((b) => b.text()))).toEqual(['q2', 'q1'])
  expect(await row.answerImages[0].text()).toBe('a1')
  expect(attachmentApi.uploadImage).not.toHaveBeenCalled()
  expect(aiApi.extractMistake).not.toHaveBeenCalled()
})

it('粘贴图片按输入区分组，单独解析图不能替代题目，普通文字粘贴交给浏览器', async () => {
  render()
  const img = (name) => new File(['pic'], name, { type: 'image/png' })
  expect(await paste('textarea[placeholder^="标准答案"]', [img('解题')])).toBe(true)
  await saveButton().trigger('click')
  expect(await db.mistakes.count()).toBe(0)
  expect(await paste('textarea[placeholder^="题目"]', [])).toBe(false)
  expect(await paste('textarea[placeholder^="题目"]', [img('第一问'), img('第二问')])).toBe(true)
  await saveButton().trigger('click')
  await vi.waitFor(() => expect(mocks.push).toHaveBeenCalledTimes(1))
  const [row] = await db.mistakes.toArray()
  expect(await Promise.all(row.images.map((b) => b.text()))).toEqual(['第一问', '第二问'])
  expect(await row.answerImages[0].text()).toBe('解题')
})

it('编辑移除一张再加新图，保留其他云端附件和原记录', async () => {
  const row = await useMistakesStore().add({
    content: '第一稿',
    images: ['q0', 'q1'],
    answerImages: ['a0'],
  })
  mocks.query = { id: row.id }
  render()
  await flushPromises()
  await wrapper.get('button[aria-label="移除题目图 1"]').trigger('click')
  await choose('题目图', ['q2'])
  await flushPromises()
  await contentInput().setValue('新题干')
  await saveButton().trigger('click')
  await vi.waitFor(() => expect(mocks.push).toHaveBeenCalledTimes(1))
  const saved = await db.mistakes.get(row.id)
  expect(saved.content).toBe('新题干')
  expect(saved.images[0]).toBe('q1')
  expect(await saved.images[1].text()).toBe('q2')
  expect(saved.answerImages).toEqual(['a0'])
  expect(attachmentApi.remove).not.toHaveBeenCalled()
})

it('单图失败保留其余图片并提示，超出备份上限时不截断整批图片', async () => {
  prepareMistakeImage.mockRejectedValueOnce(new Error('图片已损坏'))
  render()
  await choose('题目图', ['坏图', '好图'])
  await flushPromises()
  expect(wrapper.text()).toContain('图片已损坏')
  expect(wrapper.findAll('.img-cell')).toHaveLength(1)
  await choose('题目图', Array(9).fill('图'))
  await flushPromises()
  expect(wrapper.text()).toContain('最多 9 张')
  expect(wrapper.findAll('.img-cell')).toHaveLength(1)
  expect(prepareMistakeImage).toHaveBeenCalledTimes(2)
})

it('图片处理期间不提前保存，切换本地库后丢弃迟到结果，旧表单不能写入新账号', async () => {
  const gate = Promise.withResolvers()
  prepareMistakeImage.mockReturnValueOnce(gate.promise)
  render()
  await contentInput().setValue('旧账号')
  await choose('题目图', ['old'])
  expect(saveButton().element.disabled).toBe(true)
  await activateAccount(12)
  gate.resolve(new NativeBlob(['old']))
  await flushPromises()
  expect(wrapper.find('.img-cell').exists()).toBe(false)
  await saveButton().trigger('click')
  await flushPromises()
  expect(await db.mistakes.count()).toBe(0)
  expect(mocks.push).not.toHaveBeenCalled()
})

it('图片处理完成后恢复保存，入库失败时保留本次选择', async () => {
  const gate = Promise.withResolvers()
  prepareMistakeImage.mockReturnValueOnce(gate.promise)
  render()
  await choose('题目图', ['q'])
  expect(saveButton().element.disabled).toBe(true)
  gate.resolve(new NativeBlob(['q']))
  await flushPromises()
  const add = vi.spyOn(useMistakesStore(), 'add').mockRejectedValueOnce(new Error('quota'))
  await saveButton().trigger('click')
  await flushPromises()
  expect(wrapper.findAll('.img-cell')).toHaveLength(1)
  expect(saveButton().element.disabled).toBe(false)
  add.mockRestore()
  await saveButton().trigger('click')
  await vi.waitFor(() => expect(mocks.push).toHaveBeenCalledTimes(1))
  expect(await db.mistakes.count()).toBe(1)
})

it('找不到原题时不把过期的编辑链接当成新题', async () => {
  mocks.query = { id: 'missing' }
  render()
  await flushPromises()
  expect(wrapper.text()).toContain('未找到原错题')
  expect(wrapper.find('.mk-save-bar button').exists()).toBe(false)
  expect(await db.mistakes.count()).toBe(0)
})

it('原题在编辑期间被其他窗口移除时保留草稿，不提示已更新或复活旧题', async () => {
  const row = await useMistakesStore().add({ content: '原记录' })
  mocks.query = { id: row.id }
  render()
  await choose('题目图', ['新增图片'])
  await flushPromises()
  await db.mistakes.delete(row.id)
  await saveButton().trigger('click')
  await vi.waitFor(() =>
    expect(mocks.toast).toHaveBeenCalledWith(expect.stringContaining('原错题已不存在')),
  )
  expect(wrapper.findAll('.img-cell')).toHaveLength(1)
  expect(mocks.push).not.toHaveBeenCalled()
  expect(await db.mistakes.count()).toBe(0)
})

it('另一窗口先保存了改图时，不把旧图和旧正文覆盖回去', async () => {
  const row = await useMistakesStore().add({ content: '旧题干', images: ['q1'] })
  mocks.query = { id: row.id }
  render()
  await contentInput().setValue('本页草稿')
  await db.mistakes.update(row.id, {
    content: '最新题干',
    images: ['q2'],
    updatedAt: row.updatedAt + 1,
  })
  await saveButton().trigger('click')
  await vi.waitFor(() =>
    expect(mocks.toast).toHaveBeenCalledWith(expect.stringContaining('其他页面更新')),
  )
  expect(contentInput().element.value).toBe('本页草稿')
  expect(mocks.push).not.toHaveBeenCalled()
  expect(await db.mistakes.get(row.id)).toMatchObject({ content: '最新题干', images: ['q2'] })
})

async function signedIn(id = 810) {
  await activateAccount(id)
  useAuthStore().user = { id }
}

async function reopenDraft() {
  wrapper.unmount()
  render()
  await vi.waitFor(() => expect(wrapper.find('.draft-restore').exists()).toBe(true))
  await wrapper.get('.draft-restore').trigger('click')
  await vi.waitFor(() => expect(wrapper.text()).toContain('已恢复本机草稿'))
}

it('未收录时自动保留两组图片、标签、文字，恢复不自动入库或上传，正式收录清理草稿', async () => {
  await signedIn()
  render()
  await contentInput().setValue('中途离开的新题')
  await wrapper.get('.tag-input').setValue('待补充')
  await wrapper.get('.quick button').trigger('click')
  await choose('题目图', ['A', 'B'])
  await flushPromises()
  await choose('解析图', ['C'])
  await flushPromises()
  await wrapper.get('textarea[placeholder^="标准答案"]').setValue('解析草稿')
  await wrapper.get('.tag-input').setValue('还没按回车')
  window.dispatchEvent(new Event('pagehide'))
  await vi.waitFor(() => expect(wrapper.text()).toContain('草稿已存到本机'))
  await reopenDraft()
  expect(contentInput().element.value).toBe('中途离开的新题')
  expect(wrapper.get('.tag-input').element.value).toBe('还没按回车')
  expect(wrapper.get('textarea[placeholder^="标准答案"]').element.value).toBe('解析草稿')
  expect(wrapper.findAll('.img-cell')).toHaveLength(3)
  expect(await db.mistakes.count()).toBe(0)
  expect(enqueueRecord).not.toHaveBeenCalled()
  expect(attachmentApi.uploadImage).not.toHaveBeenCalled()
  await saveButton().trigger('click')
  await vi.waitFor(() => expect(mocks.push).toHaveBeenCalledOnce())
  const [row] = await db.mistakes.toArray()
  expect(row.tags).toEqual(['数一'])
  expect(await Promise.all(row.images.map((b) => b.text()))).toEqual(['A', 'B'])
  expect(await row.answerImages[0].text()).toBe('C')
  expect(await db.kv.where('key').startsWith('mistake:draft:').count()).toBe(0)
  expect(enqueueRecord).toHaveBeenCalledOnce()
})

it('空题拒绝后保留解析草稿，直接返回也能恢复，确认丢弃后不会复活', async () => {
  await signedIn()
  render()
  await wrapper.get('textarea[placeholder^="标准答案"]').setValue('未写题干')
  await saveButton().trigger('click')
  expect(mocks.toast).toHaveBeenCalledWith(expect.stringContaining('请写下题干'))
  await reopenDraft()
  expect(wrapper.get('textarea[placeholder^="标准答案"]').element.value).toBe('未写题干')
  await wrapper.get('.draft-discard').trigger('click')
  confirmCancel()
  await flushPromises()
  expect(wrapper.get('textarea[placeholder^="标准答案"]').element.value).toBe('未写题干')
  await wrapper.get('.draft-discard').trigger('click')
  confirmOk()
  await vi.waitFor(() =>
    expect(wrapper.get('textarea[placeholder^="标准答案"]').element.value).toBe(''),
  )
  wrapper.unmount()
  render()
  await flushPromises()
  expect(wrapper.find('.draft-restore').exists()).toBe(false)
  expect(await db.kv.where('key').startsWith('mistake:draft:').count()).toBe(0)
})

it('换号与来源预填不读旧草稿，用户已经输入的内容不被异步加载覆盖', async () => {
  await signedIn()
  render()
  await contentInput().setValue('仅账户甲可见')
  await vi.waitFor(() => expect(wrapper.text()).toContain('草稿已存到本机'))
  wrapper.unmount()
  await signedIn(811)
  render()
  await flushPromises()
  expect(wrapper.find('.draft-restore').exists()).toBe(false)
  expect(contentInput().element.value).toBe('')
  wrapper.unmount()
  await signedIn()
  mocks.query = { content: '任务预填' }
  render()
  await flushPromises()
  expect(wrapper.find('.draft-restore').exists()).toBe(false)
  expect(contentInput().element.value).toBe('任务预填')
  wrapper.unmount()
  mocks.query = {}
  render()
  await contentInput().setValue('全新的题')
  await vi.waitFor(() => expect(wrapper.text()).toContain('草稿已存到本机'))
  expect(wrapper.find('.draft-restore').exists()).toBe(false)
  expect(await db.kv.where('key').startsWith('mistake:draft:').count()).toBe(2)
  useAuthStore().sessionGeneration++
  await flushPromises()
  expect(wrapper.find('textarea').exists()).toBe(false)
})

it('两个窗口恢复同一草稿，已收录的草稿不能被另一个窗口重复收录或写回', async () => {
  await signedIn()
  render()
  await contentInput().setValue('只应收录一次')
  await vi.waitFor(() => expect(wrapper.text()).toContain('草稿已存到本机'))
  const first = wrapper
  try {
    render()
    await vi.waitFor(() => expect(wrapper.find('.draft-restore').exists()).toBe(true))
    await wrapper.get('.draft-restore').trigger('click')
    await vi.waitFor(() => expect(contentInput().element.value).toBe('只应收录一次'))
    await first.get('button.btn-tomato').trigger('click')
    await vi.waitFor(() => expect(mocks.push).toHaveBeenCalledOnce())
    await saveButton().trigger('click')
    await vi.waitFor(() => expect(wrapper.text()).toContain('草稿已在其他页面变更'))
    expect(await db.mistakes.count()).toBe(1)
    expect(await db.kv.where('key').startsWith('mistake:draft:').count()).toBe(0)
    expect(enqueueRecord).toHaveBeenCalledOnce()
  } finally {
    first.unmount()
  }
})

it('收录写入队列失败时，草稿与图片在同一事务中回滚并可重试', async () => {
  await signedIn()
  render()
  await choose('题目图', ['可恢复'])
  await vi.waitFor(() => expect(wrapper.text()).toContain('草稿已存到本机'))
  vi.spyOn(console, 'error').mockImplementation(() => {})
  enqueueRecord.mockRejectedValueOnce(new Error('测试队列失败'))
  await saveButton().trigger('click')
  await vi.waitFor(() =>
    expect(mocks.toast).toHaveBeenCalledWith(expect.stringContaining('保存失败')),
  )
  expect(await db.mistakes.count()).toBe(0)
  await reopenDraft()
  await saveButton().trigger('click')
  await vi.waitFor(() => expect(mocks.push).toHaveBeenCalledOnce())
  expect(await (await db.mistakes.toArray())[0].images[0].text()).toBe('可恢复')
})

it('新题默认未分类，草稿中的科目已归档时不暗中改选其他科目', async () => {
  await signedIn()
  render()
  await flushPromises()
  const selected = () =>
    wrapper
      .findAll('.pill-row')[0]
      .findAll('.active')
      .map((x) => x.text())
  expect(selected()).toEqual(['其他／未分类'])
  await wrapper.get('.pill-row button').trigger('click')
  await contentInput().setValue('曾经属于数学')
  await vi.waitFor(() => expect(wrapper.text()).toContain('草稿已存到本机'))
  useSubjectsStore().list[0].archived = 1
  await reopenDraft()
  expect(selected()).toEqual([])
  await saveButton().trigger('click')
  expect(mocks.toast).toHaveBeenCalledWith('请先选择所属科目')
  expect(await db.mistakes.count()).toBe(0)
  await wrapper.get('.pill-row button').trigger('click')
  await saveButton().trigger('click')
  await vi.waitFor(() => expect(mocks.push).toHaveBeenCalledOnce())
  expect((await db.mistakes.toArray())[0].subjectId).toBe('other')
})

it('本机草稿空间不足时明确提示，用户仍可直接尝试收录', async () => {
  await signedIn()
  render()
  await flushPromises()
  // The reason catalogue also writes to kv while the editor starts.
  const write = db.kv.put.bind(db.kv)
  const put = vi.spyOn(db.kv, 'put').mockImplementation((entry, ...args) => {
    if (entry.key.startsWith(draftPrefix)) return Promise.reject(new Error('quota'))
    return write(entry, ...args)
  })
  await contentInput().setValue('可直接收录')
  window.dispatchEvent(new Event('pagehide'))
  await vi.waitFor(() => expect(wrapper.text()).toContain('草稿未能存到本机'))
  put.mockRestore()
  await saveButton().trigger('click')
  await vi.waitFor(() => expect(mocks.push).toHaveBeenCalledOnce())
  expect((await db.mistakes.toArray())[0].content).toBe('可直接收录')
})

it('连续切到后台及修改时只恢复最后输入的版本', async () => {
  await signedIn()
  render()
  for (const text of ['第一个版本', '第二个版本', '最后一个版本']) {
    await contentInput().setValue(text)
    window.dispatchEvent(new Event('pagehide'))
  }
  await reopenDraft()
  expect(contentInput().element.value).toBe('最后一个版本')
})

it('损坏的草稿不能把外部图片地址放进手工表单', async () => {
  await signedIn()
  render()
  await contentInput().setValue('不能覆盖空表单')
  await vi.waitFor(() => expect(wrapper.text()).toContain('草稿已存到本机'))
  wrapper.unmount()
  const row = await db.kv.where('key').startsWith('mistake:draft:').first()
  row.value.images = ['https://example.invalid/foreign.png']
  await db.kv.put(row)
  render()
  await vi.waitFor(() => expect(wrapper.find('.draft-restore').exists()).toBe(true))
  await wrapper.get('.draft-restore').trigger('click')
  await vi.waitFor(() => expect(wrapper.text()).toContain('该草稿已不可用'))
  expect(contentInput().element.value).toBe('')
  expect(wrapper.findAll('.img-cell')).toHaveLength(0)
  expect(enqueueRecord).not.toHaveBeenCalled()
})

async function screenshot() {
  await signedIn()
  aiApi.enabled.mockResolvedValueOnce({ enabled: true, vision: true, model_vision: true })
  render()
  await flushPromises()
  const picker = wrapper.get('.capture input[type="file"]')
  Object.defineProperty(picker.element, 'files', {
    configurable: true,
    value: [new File(['demo'], 'exercise.png', { type: 'image/png' })],
  })
  await picker.trigger('change')
  expect(attachmentApi.uploadImage).not.toHaveBeenCalled()
  return wrapper.get('.capture .recognize')
}

it('识别稿可对照原图修正符号，用户确认后只写题干，保留原先的错因与解析', async () => {
  const button = await screenshot()
  await contentInput().setValue('旧题干')
  const selected = wrapper.findAll('.pill').find((x) => x.text() === '审题错误')
  await selected.trigger('click')
  await wrapper.get('textarea[placeholder^="这道题的关键"]').setValue('我的推导')
  aiApi.extractMistake.mockResolvedValueOnce({ content: '求 x+1 的［无法识别］', reason: 'method' })
  attachmentApi.uploadImage.mockResolvedValueOnce({ key: 'ai/preview' })
  await button.trigger('click')
  await flushPromises()
  expect(wrapper.find('.capture .preview').exists()).toBe(true)
  expect(wrapper.get('.capture .result').text()).toContain('思路/方法')
  const draft = wrapper.get('.capture .result textarea')
  await draft.setValue('求 x−1 的平方')
  expect(contentInput().element.value).toBe('旧题干')
  await wrapper.get('.capture .result button').trigger('click')
  expect(contentInput().element.value).toBe('求 x−1 的平方')
  expect(selected.classes()).toContain('active')
  expect(wrapper.get('textarea[placeholder^="这道题的关键"]').element.value).toBe('我的推导')
  expect(await db.mistakes.count()).toBe(0)
  expect(aiApi.extractMistake).toHaveBeenCalledTimes(1)
})

it('识别结果按照纯文本核对，可选择应用建议错因，空白不能覆盖已填内容', async () => {
  const button = await screenshot()
  const hostile = '<img src=x onerror=alert(1)>'
  aiApi.extractMistake.mockResolvedValueOnce({ content: hostile, reason: 'method' })
  attachmentApi.uploadImage.mockResolvedValueOnce({ key: 'ai/hostile' })
  await button.trigger('click')
  await flushPromises()
  const draft = wrapper.get('.capture .result textarea')
  expect(draft.element.value).toBe(hostile)
  expect(wrapper.find('.capture .result img').exists()).toBe(false)
  const apply = wrapper.get('.capture .result button')
  await draft.setValue('   ')
  expect(apply.element.disabled).toBe(true)
  await draft.setValue('已复核的题干')
  await wrapper.get('.capture .result input[type=checkbox]').setValue(true)
  await apply.trigger('click')
  expect(contentInput().element.value).toBe('已复核的题干')
  expect(
    wrapper
      .findAll('.pill')
      .find((x) => x.text() === '思路/方法')
      .classes(),
  ).toContain('active')
})

it('额度不足时保留原图，允许直接把截图添加到题目图，不再次调用模型', async () => {
  const button = await screenshot()
  aiApi.extractMistake.mockRejectedValueOnce(new Error('额度不足'))
  attachmentApi.uploadImage.mockResolvedValueOnce({ key: 'ai/quota' })
  await button.trigger('click')
  await flushPromises()
  expect(wrapper.get('.capture').text()).toContain('额度不足')
  expect(wrapper.find('.capture .preview').exists()).toBe(true)
  await wrapper.get('.capture .keep-image').trigger('click')
  await flushPromises()
  await saveButton().trigger('click')
  await vi.waitFor(() => expect(mocks.push).toHaveBeenCalledOnce())
  expect((await db.mistakes.toArray())[0].images).toHaveLength(1)
  expect(aiApi.extractMistake).toHaveBeenCalledTimes(1)
  expect(attachmentApi.uploadImage).toHaveBeenCalledTimes(1)
})

it('同一页面切换账号后立即隐藏截图，迟到结果不可写入', async () => {
  const button = await screenshot()
  const gate = Promise.withResolvers()
  aiApi.extractMistake.mockReturnValueOnce(gate.promise)
  attachmentApi.uploadImage.mockResolvedValueOnce({ key: 'ai/old' })
  await button.trigger('click')
  await flushPromises()
  const auth = useAuthStore()
  auth.activatingAccount = true
  auth.sessionGeneration++
  auth.user = { id: 827 }
  await activateAccount(827)
  auth.activatingAccount = false
  gate.resolve({ content: '上一账号的题干', reason: 'other' })
  await flushPromises()
  expect(wrapper.find('.capture').exists()).toBe(false)
  expect(wrapper.text()).not.toContain('上一账号的题干')
  expect(attachmentApi.remove).not.toHaveBeenCalled()
})

it('手工录入可放大对照图片，移动或移除时收起，不触发上传与识别', async () => {
  render()
  await choose('题目图', ['q1', 'q2'])
  await flushPromises()
  await wrapper.get('[aria-label="查看题目图 2"]').trigger('click')
  expect(wrapper.get('[aria-label="收起题目图 2"]').attributes('aria-expanded')).toBe('true')
  await wrapper.get('.preview-actions button').trigger('click')
  expect(wrapper.find('.canvas.zoomed').exists()).toBe(true)
  await wrapper.get('[aria-label="前移题目图 2"]').trigger('click')
  expect(wrapper.find('.img-cell.expanded').exists()).toBe(false)
  await wrapper.get('[aria-label="查看题目图 1"]').trigger('click')
  expect(wrapper.find('.canvas.zoomed').exists()).toBe(false)
  await wrapper.get('[aria-label="移除题目图 1"]').trigger('click')
  expect(wrapper.find('.img-cell.expanded').exists()).toBe(false)
  expect(attachmentApi.uploadImage).not.toHaveBeenCalled()
  expect(aiApi.extractMistake).not.toHaveBeenCalled()
})

it('重新选择无效文件时不保留可发送的旧截图', async () => {
  await screenshot()
  const picker = wrapper.get('.capture input[type="file"]')
  Object.defineProperty(picker.element, 'files', {
    value: [new File([], 'empty.png', { type: 'image/png' })],
  })
  await picker.trigger('change')
  expect(wrapper.get('.capture [role=alert]').text()).toContain('非空')
  expect(wrapper.find('.capture .preview').exists()).toBe(false)
  expect(wrapper.find('.capture .recognize').exists()).toBe(false)
  expect(attachmentApi.uploadImage).not.toHaveBeenCalled()
})

it('选定的另一份解析和旧版修改时间相同，旧编辑器也不能覆盖新选择', async () => {
  const row = await useMistakesStore().add({ content: '原题', analysis: '原解析' })
  mocks.query = { id: row.id }
  render()
  await contentInput().setValue('本页草稿')
  await db.mistakes.update(row.id, { analysis: '另一窗口选定的解析' })
  await saveButton().trigger('click')
  await vi.waitFor(() =>
    expect(mocks.toast).toHaveBeenCalledWith(expect.stringContaining('其他页面更新')),
  )
  expect(contentInput().element.value).toBe('本页草稿')
  expect(await db.mistakes.get(row.id)).toMatchObject({
    content: '原题',
    analysis: '另一窗口选定的解析',
  })
})
