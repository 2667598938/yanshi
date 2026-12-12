// @vitest-environment happy-dom
import { File as NodeFile } from 'node:buffer'
import { mount, flushPromises } from '@vue/test-utils'
import { beforeEach, afterEach, it, expect, vi } from 'vitest'
import AiView from '../src/views/AiView.vue'
import { aiApi, attachmentApi } from '../src/api'
import { aiPlatform } from '../src/api/aiPlatform'
import { db } from '../src/db'
import * as syncEngine from '../src/sync/engine'
import { useSubjectsStore } from '../src/stores/subjects'

it('同步失败明确提示摘要过期；普通答疑不显示任务导入失败提示', async () => {
  vi.spyOn(syncEngine, 'syncNow').mockResolvedValue(false)
  aiApi.chatStream.mockImplementationOnce(async (_body, cb) => {
    cb({ type: 'delta', text: '矩阵秩代表独立行的最大数量。' })
    cb({ type: 'done', message_id: 101 })
  })
  await render()
  await wrapper.get('.composer textarea').setValue('矩阵秩是什么意思')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(wrapper.get('.context-warning').text()).toContain('学习数据未完整同步')
  expect(wrapper.text()).not.toContain('此回复未包含有效的可导入任务')
  expect(wrapper.text()).toContain('矩阵秩代表')
})

it('切到学习复盘自动勾选学习工具，发送时带 use_tools；工具不可用时不自动勾选', async () => {
  aiApi.chatStream.mockImplementation(async (_body, cb) => {
    cb({ type: 'delta', text: '收到' })
    cb({ type: 'done', message_id: 102, conversation_id: 41 })
  })
  await render()
  await wrapper
    .findAll('.scene-chip')
    .find((b) => b.text() === '学习复盘')
    .trigger('click')
  expect(wrapper.get('.scene-chip.on').text()).toBe('学习复盘')
  expect(wrapper.findAll('.ai-options input[type="checkbox"]')[1].element.checked).toBe(true)
  await wrapper.get('.composer textarea').setValue('总结我今天学了什么')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(aiApi.chatStream.mock.calls[0][0]).toMatchObject({ scene: 'review', use_tools: true })
})

it('切换场景保留当前会话，已发送后仍有正确选中态', async () => {
  aiApi.chatStream.mockImplementation(async (_body, cb) => {
    cb({ type: 'delta', text: '收到' })
    cb({ type: 'done', message_id: 102, conversation_id: 41 })
  })
  await render()
  await wrapper.get('.composer textarea').setValue('我只有三小时，数学二基础弱')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(wrapper.get('.scene-chip.on').text()).toBe('考研答疑')
  await wrapper
    .findAll('.scene-chip')
    .find((b) => b.text() === '计划生成')
    .trigger('click')
  expect(wrapper.get('.scene-chip.on').text()).toBe('计划生成')
  expect(wrapper.text()).toContain('我只有三小时')
  await wrapper.get('.composer textarea').setValue('按刚才的条件排明天计划')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(aiApi.createConversation).toHaveBeenCalledTimes(1)
  expect(aiApi.chatStream.mock.calls[1][0]).toMatchObject({ conversation_id: 41, scene: 'plan' })
})

it('失败重试保留第一次尝试，消息数量与持久历史一致', async () => {
  aiApi.chatStream.mockImplementationOnce(async (_body, cb) => {
    cb({ type: 'delta', text: '推导到一半' })
    cb({ type: 'error', message: '输出被中断', message_id: 103 })
  })
  aiApi.chatStream.mockImplementationOnce(async (_body, cb) => {
    cb({ type: 'delta', text: '完整推导' })
    cb({ type: 'done', message_id: 104 })
  })
  await render()
  await wrapper.get('.composer textarea').setValue('解释换序')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  await wrapper
    .findAll('button')
    .find((b) => b.text() === '重试')
    .trigger('click')
  await flushPromises()
  expect(wrapper.findAll('.chat-msg.user')).toHaveLength(2)
  expect(wrapper.findAll('.chat-msg.assistant')).toHaveLength(2)
  expect(wrapper.text()).toContain('推导到一半')
  expect(wrapper.text()).toContain('完整推导')
})

it('预览可修正科目、日期、标题和时长，只有确认后发送修正内容', async () => {
  vi.spyOn(syncEngine, 'syncNow').mockResolvedValue(false)
  useSubjectsStore().list = [{ id: 'my-math', name: '数学二', archived: 0, order: 0 }]
  aiApi.chatStream.mockImplementationOnce(async (_body, cb) =>
    cb({
      type: 'done',
      message_id: 105,
      suggested_tasks: [{ title: '原计划', estimated_min: 30, subject_id: '数学二' }],
    }),
  )
  aiApi.importTasks.mockResolvedValue({ state: 'imported', imported_count: 1 })
  await render()
  await wrapper.get('.composer textarea').setValue('排明天计划')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  await wrapper
    .findAll('button')
    .find((b) => b.text() === '一键导入为系统任务')
    .trigger('click')
  expect(aiApi.importTasks).not.toHaveBeenCalled()
  expect(wrapper.get('.sheet select').element.value).toBe('my-math')
  await wrapper.get('.sheet input[maxlength="200"]').setValue('积分换序10题')
  await wrapper.get('.sheet input[type="date"]').setValue('2030-01-01')
  await wrapper.get('.sheet input[type="number"]').setValue(45)
  await wrapper
    .findAll('button')
    .find((b) => b.text() === '确认批量导入')
    .trigger('click')
  await flushPromises()
  expect(aiApi.importTasks).toHaveBeenCalledWith(
    105,
    [0],
    [
      expect.objectContaining({
        index: 0,
        title: '积分换序10题',
        subject_id: 'my-math',
        due_date: '2030-01-01',
        estimated_min: 45,
      }),
    ],
  )
  expect(wrapper.get('.context-warning').text()).toContain('任务已保存到云端，本机同步未完成')
})
const mocks = vi.hoisted(() => ({ toast: vi.fn(), push: vi.fn(), askConfirm: vi.fn() }))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: mocks.push }) }))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ user: { id: 2 } }) }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: mocks.toast }) }))
vi.mock('../src/composables/useConfirm', () => ({ askConfirm: mocks.askConfirm }))
vi.mock('../src/api', () => ({
  aiApi: {
    enabled: vi.fn(),
    key: vi.fn(),
    scenes: vi.fn(),
    usage: vi.fn(),
    createConversation: vi.fn(),
    chatStream: vi.fn(),
    importTasks: vi.fn(),
    undoTasks: vi.fn(),
    conversations: vi.fn(),
    conversation: vi.fn(),
  },
  attachmentApi: { uploadImage: vi.fn() },
}))
vi.mock('../src/api/aiPlatform', () => ({
  aiPlatform: {
    catalog: vi.fn(),
    chatStream: vi.fn(),
    cancel: vi.fn(),
    documentChat: vi.fn(),
    transcribe: vi.fn(),
    wallet: vi.fn(),
    quote: vi.fn(),
    receipt: vi.fn(),
  },
}))
let wrapper
const originalViewport = { width: window.innerWidth, height: window.innerHeight }
const reviewWidths = [390, 1280]
beforeEach(async () => {
  await db.open()
  localStorage.removeItem('yanshi:ai-theme')
  sessionStorage.clear()
  Object.values(aiPlatform).forEach((fn) => fn.mockReset())
  aiPlatform.catalog.mockResolvedValue({
    models: [],
    default_model_id: null,
    chat_available: false,
  })
  vi.spyOn(syncEngine, 'syncNow').mockResolvedValue(true)
  vi.spyOn(syncEngine, 'waitForSync').mockResolvedValue(undefined)
  Object.values(aiApi).forEach((fn) => fn.mockReset())
  aiApi.enabled.mockResolvedValue({
    enabled: true,
    access: true,
    vision: true,
    tools: true,
    model_vision: true,
    model_tools: true,
    search: true,
  })
  aiApi.key.mockResolvedValue({ configured: true })
  aiApi.scenes.mockResolvedValue([])
  aiApi.createConversation.mockResolvedValue({ id: 41 })
  aiApi.conversations.mockResolvedValue([])
})
afterEach(async () => {
  wrapper?.unmount()
  wrapper = null
  window.happyDOM.setViewport(originalViewport)
  await db.delete()
  vi.restoreAllMocks()
})
async function render({ consent = true } = {}) {
  wrapper = mount(AiView, { global: { stubs: { BlobImage: true } } })
  await flushPromises()
  const consentSwitch = wrapper.find('.ai-options input[type="checkbox"]')
  if (consent && consentSwitch.exists() && !consentSwitch.element.disabled)
    await consentSwitch.setValue(true)
}

it('输入、真实等待、首个delta、停止后，四种视觉状态与业务流程对应', async () => {
  let callback, finish
  aiApi.chatStream.mockImplementationOnce((_body, cb, options) => {
    callback = cb
    return new Promise((resolve) => {
      finish = resolve
      options.signal.addEventListener('abort', resolve)
    })
  })
  await render()
  expect(wrapper.classes()).toContain('state-idle')
  await wrapper.get('.composer textarea').trigger('focus')
  expect(wrapper.classes()).toContain('state-listening')
  await wrapper.get('.composer textarea').setValue('复盘今天')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(wrapper.classes()).toContain('state-thinking')
  expect(wrapper.find('.thinking-row').exists()).toBe(true)
  callback({ type: 'delta', text: '**先复盘完成的任务。**' })
  await flushPromises()
  expect(wrapper.classes()).toContain('state-delivering')
  expect(wrapper.get('.thinking-row').text()).toContain('正在输出回答')
  expect(wrapper.get('.answer strong').text()).toBe('先复盘完成的任务。')
  await wrapper.get('.send-btn.stop').trigger('click')
  finish()
  await flushPromises()
  expect(wrapper.classes()).toContain('state-idle')
})

it('图标按钮有可访问名称，聊天空态不展示动效演示', async () => {
  await render()
  expect(wrapper.find('button[title="AI 设置"]').exists()).toBe(false)
  expect(wrapper.get('button[title="新建对话"]').attributes('aria-label')).toBe('新建对话')
  expect(wrapper.get('button[title="历史对话"]').attributes('aria-label')).toBe('历史对话')
  expect(wrapper.get('button[title="刷新会话列表"]').attributes('aria-label')).toBe('刷新会话列表')
  const themeButton = wrapper
    .findAll('.nav-actions button')
    .find((b) => b.attributes('title')?.startsWith('主题'))
  expect(themeButton.attributes('aria-label')).toContain('切换主题')
  expect(wrapper.find('a[title="视觉动效演示"]').exists()).toBe(false)
  expect(wrapper.find('a[title="打开独立动效演示"]').exists()).toBe(false)
  expect(wrapper.text()).not.toContain('模拟生成')
})

it('中文输入法组合回车不误发，普通回车才提交；视觉演示独立于真实对话', async () => {
  aiApi.chatStream.mockResolvedValueOnce(undefined)
  await render()
  await wrapper.get('.composer textarea').setValue('考研问题')
  await wrapper.get('.composer textarea').trigger('keydown', { key: 'Enter', isComposing: true })
  await flushPromises()
  expect(aiApi.chatStream).not.toHaveBeenCalled()
  expect(wrapper.find('a[title="视觉动效演示"]').exists()).toBe(false)
  expect(wrapper.text()).not.toContain('模拟生成')
  await wrapper.get('.composer textarea').trigger('keydown', { key: 'Enter', isComposing: false })
  await flushPromises()
  expect(aiApi.chatStream).toHaveBeenCalledTimes(1)
})

it('软键盘缩小可见视口时收起底栏预留，卸载移除视口监听', async () => {
  const original = Object.getOwnPropertyDescriptor(window, 'visualViewport')
  const viewport = {
    height: window.innerHeight,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }
  Object.defineProperty(window, 'visualViewport', { configurable: true, value: viewport })
  try {
    await render()
    const resize = viewport.addEventListener.mock.calls[0][1]
    viewport.height = window.innerHeight - 300
    resize()
    await flushPromises()
    expect(wrapper.attributes('style')).toContain('--ai-bottom-gap: 0px')
    expect(wrapper.attributes('style')).toContain('--ai-visible-height: ' + viewport.height + 'px')
    wrapper.unmount()
    wrapper = null
    expect(viewport.removeEventListener).toHaveBeenCalledWith('resize', resize)
  } finally {
    if (original) Object.defineProperty(window, 'visualViewport', original)
    else delete window.visualViewport
  }
})

it('作文/代码多行输入保留换行，Shift+Enter不会提交，普通Enter才发送', async () => {
  aiApi.chatStream.mockResolvedValueOnce(undefined)
  await render()
  const input = wrapper.get('.composer textarea')
  await input.setValue('第一段作文\n\n第二段作文')
  await input.trigger('keydown', { key: 'Enter', shiftKey: true })
  await flushPromises()
  expect(aiApi.chatStream).not.toHaveBeenCalled()
  expect(input.element.value).toBe('第一段作文\n\n第二段作文')
  await input.trigger('keydown', { key: 'Enter' })
  await flushPromises()
  expect(aiApi.chatStream.mock.calls[0][0].content).toBe('第一段作文\n\n第二段作文')
})

it('减少动态效果和系统主题改变可即时响应，卸载清理监听', async () => {
  const listeners = new Map()
  const createMedia = (matches) => ({
    matches,
    addEventListener: vi.fn((_type, fn) => listeners.set(fn, true)),
    removeEventListener: vi.fn((_type, fn) => listeners.delete(fn)),
  })
  const motion = createMedia(false),
    color = createMedia(false)
  const media = vi
    .spyOn(window, 'matchMedia')
    .mockImplementation((query) =>
      query.includes('reduced-motion')
        ? motion
        : query.includes('color-scheme')
          ? color
          : { matches: false },
    )
  await render()
  motion.matches = true
  motion.addEventListener.mock.calls[0][1]({ matches: true })
  await flushPromises()
  expect(wrapper.classes()).toContain('reduce-motion')
  const themeButton = wrapper.findAll('.nav-actions button').at(-1)
  await themeButton.trigger('click')
  expect(wrapper.classes()).toContain('theme-dark')
  await themeButton.trigger('click')
  expect(wrapper.classes()).toContain('theme-auto')
  color.matches = true
  color.addEventListener.mock.calls[0][1]({ matches: true })
  await flushPromises()
  expect(wrapper.attributes('data-theme')).toBe('dark')
  wrapper.unmount()
  wrapper = null
  expect(listeners.size).toBe(0)
  media.mockRestore()
})

it('首次发送创建会话，真实逐段回调会立即更新文字，后续发送复用会话', async () => {
  let callback, finish
  aiApi.chatStream.mockImplementationOnce((_body, cb) => {
    callback = cb
    return new Promise((resolve) => {
      finish = resolve
    })
  })
  await render()
  await wrapper.get('.composer textarea').setValue('第一题')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(aiApi.createConversation).toHaveBeenCalledTimes(1)
  expect(aiApi.chatStream.mock.calls[0][0].conversation_id).toBe(41)
  callback({ type: 'delta', text: '正在解释' })
  await flushPromises()
  expect(wrapper.text()).toContain('正在解释')
  callback({ type: 'done', conversation_id: 41, title: '第一题' })
  finish()
  await flushPromises()
  aiApi.chatStream.mockResolvedValueOnce(undefined)
  await wrapper.get('.composer textarea').setValue('继续')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(aiApi.createConversation).toHaveBeenCalledTimes(1)
})

it('部分图片上传失败保留所有选择，重试后按原顺序发送；回答失败保留问题与图片', async () => {
  let failed = false
  attachmentApi.uploadImage.mockImplementation(async (file) => {
    if (file.name === 'first.jpg' && !failed) {
      failed = true
      throw new Error('first failed')
    }
    return { key: 'ai/' + file.name }
  })
  await render()
  const picker = wrapper.get('input[type="file"]')
  Object.defineProperty(picker.element, 'files', {
    configurable: true,
    value: [
      new File(['a'], 'first.jpg', { type: 'image/jpeg' }),
      new File(['b'], 'second.jpg', { type: 'image/jpeg' }),
    ],
  })
  await picker.trigger('change')
  await flushPromises()
  expect(wrapper.findAll('.ai-images > div')).toHaveLength(2)
  await wrapper.get('.composer textarea').setValue('分析这两题')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(aiApi.chatStream).not.toHaveBeenCalled()
  await wrapper
    .findAll('button')
    .find((button) => button.text() === '上传/重试')
    .trigger('click')
  await flushPromises()
  aiApi.chatStream.mockImplementationOnce(async (_body, cb) =>
    cb({ type: 'error', message: 'upstream failed' }),
  )
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(aiApi.chatStream.mock.calls[0][0].image_keys).toEqual(['ai/first.jpg', 'ai/second.jpg'])
  expect(wrapper.get('.composer textarea').element.value).toBe('分析这两题')
  expect(wrapper.findAll('.pending-images > div')).toHaveLength(2)
})

it('任务建议必须预览并再次确认；取消不会写入，隐藏通用工具', async () => {
  aiApi.enabled.mockResolvedValue({ enabled: true, access: true, v1_readonly: true })
  aiApi.chatStream.mockImplementationOnce(async (_body, cb) => {
    cb({ type: 'delta', text: '明天复习数学' })
    cb({
      type: 'done',
      message_id: 72,
      suggested_tasks: [{ title: '复习积分', due_date: '2026-10-26', estimated_min: 40 }],
    })
  })
  aiApi.importTasks.mockResolvedValue({})
  await render()
  expect(wrapper.text()).not.toContain('只读学习工具')
  await wrapper.get('.composer textarea').setValue('生成明天计划')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  const click = async (text) => {
    await wrapper
      .findAll('button')
      .find((b) => b.text() === text)
      .trigger('click')
    await flushPromises()
  }
  await click('一键导入为系统任务')
  expect(wrapper.get('.sheet input[maxlength="200"]').element.value).toBe('复习积分')
  expect(aiApi.importTasks).not.toHaveBeenCalled()
  await click('取消')
  expect(aiApi.importTasks).not.toHaveBeenCalled()
  await click('一键导入为系统任务')
  await click('确认批量导入')
  expect(aiApi.importTasks).toHaveBeenCalledExactlyOnceWith(
    72,
    [0],
    [
      {
        index: 0,
        title: '复习积分',
        due_date: '2026-10-26',
        estimated_min: 40,
        subject_id: 'other',
        accept_criteria: '',
      },
    ],
  )
})

it('无有效结构化建议时保持普通文本回复且不出现导入按钮', async () => {
  aiApi.chatStream.mockImplementationOnce(async (_body, cb) => {
    cb({ type: 'delta', text: '```json broken```' })
    cb({ type: 'done', message_id: 73, suggested_tasks: [] })
  })
  await render()
  await wrapper.get('.composer textarea').setValue('复盘')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(wrapper.text()).toContain('broken')
  expect(wrapper.text()).not.toContain('一键导入为系统任务')
})

it('可选部分任务导入，撤销必须确认并展示保留成果', async () => {
  aiApi.chatStream.mockImplementationOnce(async (_body, cb) =>
    cb({
      type: 'done',
      message_id: 80,
      suggested_tasks: [
        { title: '数学', estimated_min: 30 },
        { title: '英语', estimated_min: 20 },
      ],
    }),
  )
  aiApi.importTasks.mockResolvedValue({ state: 'imported', imported_count: 1 })
  aiApi.undoTasks.mockResolvedValue({
    state: 'undone',
    imported_count: 1,
    undo: { deleted: 0, kept: [{ reason: '已完成' }] },
  })
  await render()
  await wrapper.get('.composer textarea').setValue('安排计划')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  const click = async (text) => {
    await wrapper
      .findAll('button')
      .find((b) => b.text() === text)
      .trigger('click')
    await flushPromises()
  }
  await click('一键导入为系统任务')
  await wrapper.findAll('.sheet input[type="checkbox"]')[1].setValue(false)
  await click('确认批量导入')
  expect(aiApi.importTasks).toHaveBeenCalledExactlyOnceWith(
    80,
    [0],
    [
      {
        index: 0,
        title: '数学',
        due_date: '',
        estimated_min: 30,
        subject_id: 'other',
        accept_criteria: '',
      },
    ],
  )
  expect(wrapper.text()).toContain('已导入 1 项任务')
  mocks.askConfirm.mockResolvedValue(false)
  await click('撤销本次导入')
  expect(aiApi.undoTasks).not.toHaveBeenCalled()
  mocks.askConfirm.mockResolvedValue(true)
  await click('撤销本次导入')
  expect(aiApi.undoTasks).toHaveBeenCalledExactlyOnceWith(80)
  expect(wrapper.text()).toContain('保留 1 项')
})

it('权限到期或未配Key仍可打开并阅读本人历史，不能发送新请求', async () => {
  aiApi.enabled.mockResolvedValue({ enabled: false, access: false, v1_readonly: true })
  aiApi.conversations.mockResolvedValue([{ id: 91, title: '本人旧会话' }])
  aiApi.conversation.mockResolvedValue({
    id: 91,
    title: '本人旧会话',
    messages: [{ id: 92, role: 'assistant', content: '这是我保存的学习复盘' }],
  })
  await render()
  expect(wrapper.get('.send-btn').attributes('disabled')).toBeDefined()
  await wrapper.get('button[aria-label="历史对话"]').trigger('click')
  await flushPromises()
  await wrapper.get('.hist-row').trigger('click')
  await flushPromises()
  expect(wrapper.get('.chat-scroll').text()).toContain('这是我保存的学习复盘')
  expect(wrapper.get('.send-btn').attributes('disabled')).toBeDefined()
  expect(aiApi.chatStream).not.toHaveBeenCalled()
})

it('重开历史保留中断回答状态和重试入口', async () => {
  aiApi.conversations.mockResolvedValue([{ id: 191, title: '中断的对话' }])
  aiApi.conversation.mockResolvedValue({
    id: 191,
    messages: [
      { role: 'user', content: '讲解这道题' },
      {
        id: 192,
        role: 'assistant',
        content: '已保存的部分推导',
        failed: true,
        interrupted: true,
        suggested_tasks: [],
      },
    ],
  })
  await render()
  await wrapper.get('button[aria-label="历史对话"]').trigger('click')
  await flushPromises()
  await wrapper.get('.hist-row').trigger('click')
  await flushPromises()
  expect(wrapper.text()).toContain('已保存的部分推导')
  expect(wrapper.text()).toContain('回复中断，可重试')
  expect(wrapper.text()).not.toContain('一键导入为系统任务')
})

it('新建对话后，旧历史请求不能覆盖新会话', async () => {
  aiApi.conversations.mockResolvedValue([{ id: 11, title: '旧会话' }])
  let resolve
  aiApi.conversation.mockImplementation(
    () =>
      new Promise((r) => {
        resolve = r
      }),
  )
  await render()
  await wrapper.get('button[aria-label="历史对话"]').trigger('click')
  await flushPromises()
  await wrapper.get('.hist-row').trigger('click')
  await wrapper.get('button[aria-label="新建对话"]').trigger('click')
  resolve({
    id: 11,
    title: '过期历史标题',
    messages: [{ role: 'assistant', content: '过期历史正文' }],
  })
  await flushPromises()
  expect(wrapper.text()).not.toContain('过期历史标题')
  expect(wrapper.text()).not.toContain('过期历史正文')
})

it('先选A再选B，迟到的A历史响应不能覆盖B', async () => {
  aiApi.conversations.mockResolvedValue([
    { id: 11, title: '会话A' },
    { id: 12, title: '会话B' },
  ])
  let resolve
  aiApi.conversation
    .mockImplementationOnce(
      () =>
        new Promise((r) => {
          resolve = r
        }),
    )
    .mockResolvedValueOnce({ id: 12, title: '当前B', messages: [] })
  await render()
  await wrapper.get('button[aria-label="历史对话"]').trigger('click')
  await flushPromises()
  await wrapper.findAll('.hist-row')[0].trigger('click')
  await wrapper.findAll('.hist-row')[1].trigger('click')
  await flushPromises()
  resolve({ id: 11, title: '旧A', messages: [] })
  await flushPromises()
  expect(wrapper.text()).toContain('当前B')
  expect(wrapper.text()).not.toContain('旧A')
})

it('确认任务导入后切到新对话，导入成功仍正常同步和提示', async () => {
  aiApi.chatStream.mockImplementationOnce(async (_body, cb) =>
    cb({
      type: 'done',
      message_id: 101,
      suggested_tasks: [{ title: '复习数学', estimated_min: 30 }],
    }),
  )
  let resolve
  aiApi.importTasks.mockImplementationOnce(
    () =>
      new Promise((r) => {
        resolve = r
      }),
  )
  await render()
  await wrapper.get('.composer textarea').setValue('安排任务')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  await wrapper
    .findAll('button')
    .find((b) => b.text() === '一键导入为系统任务')
    .trigger('click')
  await wrapper
    .findAll('button')
    .find((b) => b.text() === '确认批量导入')
    .trigger('click')
  await flushPromises()
  await wrapper.get('button[aria-label="新建对话"]').trigger('click')
  resolve({ state: 'imported', imported_count: 1 })
  await flushPromises()
  expect(mocks.toast).toHaveBeenCalledWith(expect.stringContaining('任务已导入'))
})

it('配置读取失败时提示重新连接，不误导去配 Key', async () => {
  aiApi.enabled.mockRejectedValueOnce(new Error('网络不可用'))
  await render()
  expect(wrapper.text()).toContain('AI 服务暂时连不上')
  expect(wrapper.text()).toContain('重新连接')
  expect(wrapper.text()).not.toContain('还差一步：配置你的 API Key')
  expect(wrapper.get('.send-btn').attributes('disabled')).toBeDefined()
  // 网络恢复后重试能回到正常对话
  aiApi.enabled.mockResolvedValue({ enabled: true, access: true, v1_readonly: true })
  await wrapper
    .findAll('button')
    .find((b) => b.text().includes('重新连接'))
    .trigger('click')
  await flushPromises()
  expect(wrapper.find('.composer').exists()).toBe(true)
})

it('空态起步问题点一下填入输入框', async () => {
  await render()
  const starter = wrapper.find('.starter')
  expect(starter.exists()).toBe(true)
  const text = starter.text().trim()
  await starter.trigger('click')
  expect(wrapper.get('.composer textarea').element.value).toBe(text)
})

it('生成结束不抢历史滚动位置，也不删除用户已经输入的下一条草稿', async () => {
  let callback, finish
  aiApi.chatStream.mockImplementationOnce((_body, cb) => {
    callback = cb
    return new Promise((resolve) => {
      finish = resolve
    })
  })
  await render()
  await wrapper.get('.composer textarea').setValue('第一题')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  const scroll = wrapper.get('.chat-scroll')
  Object.defineProperties(scroll.element, {
    scrollHeight: { configurable: true, value: 1500 },
    clientHeight: { configurable: true, value: 400 },
  })
  scroll.element.scrollTop = 100
  await scroll.trigger('scroll')
  await wrapper.get('.composer textarea').setValue('我正在写下一题')
  callback({ type: 'done', message_id: 125 })
  finish()
  await flushPromises()
  expect(scroll.element.scrollTop).toBe(100)
  await vi.waitFor(async () =>
    expect((await db.kv.get('ai:draft:41'))?.value.content).toBe('我正在写下一题'),
  )
  expect(wrapper.get('.composer textarea').element.value).toBe('我正在写下一题')
})

it('打开历史对话立即显示加载骨架，返回后渲染列表', async () => {
  let resolve
  aiApi.conversations.mockImplementation(
    () =>
      new Promise((r) => {
        resolve = r
      }),
  )
  await render()
  await wrapper.get('button[aria-label="历史对话"]').trigger('click')
  expect(wrapper.find('.hist-loading').exists()).toBe(true)
  resolve([{ id: 11, title: '旧会话' }])
  await flushPromises()
  expect(wrapper.find('.hist-loading').exists()).toBe(false)
  expect(wrapper.get('.hist-row').text()).toContain('旧会话')
})

it('已获权限只差 Key 时不显示“没有邀请码？提交功能申请”', async () => {
  aiApi.enabled.mockResolvedValue({
    enabled: false,
    access: true,
    vision: false,
    tools: false,
    model_vision: false,
    model_tools: false,
    search: false,
  })
  aiApi.key.mockResolvedValue({ configured: false })
  await render()
  expect(wrapper.text()).toContain('AI 服务暂不可用')
  expect(wrapper.text()).toContain('联系客服')
  expect(wrapper.text()).not.toContain('没有邀请码？提交功能申请')
})

it('免费额度用完时才显示“没有邀请码？提交功能申请”', async () => {
  aiApi.enabled.mockResolvedValue({
    enabled: true,
    access: false,
    free_remaining: 0,
    vision: false,
    tools: false,
    model_vision: false,
    model_tools: false,
    search: false,
  })
  await render()
  expect(wrapper.text()).toContain('今日免费次数已用完')
  expect(wrapper.text()).toContain('没有邀请码？提交功能申请')
})

it('P3-b：工具草稿一眼可见，预览标明来源，确认后才调用导入', async () => {
  vi.spyOn(syncEngine, 'syncNow').mockResolvedValue(true)
  const draft = [
    {
      title: '工具草稿任务',
      estimated_min: 30,
      subject_id: 'other',
      due_date: '',
      accept_criteria: '',
    },
  ]
  aiApi.chatStream.mockImplementationOnce(async (_body, cb) => {
    cb({ type: 'delta', text: '已生成1项任务草稿。' })
    cb({
      type: 'done',
      message_id: 106,
      suggested_tasks: draft,
      draft_tasks: draft,
      task_source: 'tool',
      tools: [{ name: 'create_tasks', status: 'done', arguments: { tasks: draft } }],
    })
  })
  aiApi.importTasks.mockResolvedValue({ state: 'imported', imported_count: 1 })
  await render()
  await wrapper.get('.composer textarea').setValue('排明天计划')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(wrapper.text()).toContain('已调用：create_tasks')
  expect(wrapper.text()).toContain('任务草稿 1 项待确认，未写入任务清单')
  expect(wrapper.text()).toContain('AI 工具已生成 1 项任务草稿，待你预览确认后才导入')
  await wrapper
    .findAll('button')
    .find((b) => b.text() === '一键导入为系统任务')
    .trigger('click')
  expect(wrapper.text()).toContain('来自 AI 工具 create_tasks 的草稿')
  expect(aiApi.importTasks).not.toHaveBeenCalled()
  await wrapper
    .findAll('button')
    .find((b) => b.text() === '确认批量导入')
    .trigger('click')
  await flushPromises()
  expect(aiApi.importTasks).toHaveBeenCalledWith(
    106,
    [0],
    [expect.objectContaining({ index: 0, title: '工具草稿任务' })],
  )
})

it('P3-b：代码块降级路线不标工具草稿，预览标明代码块来源', async () => {
  vi.spyOn(syncEngine, 'syncNow').mockResolvedValue(true)
  const tasks = [
    {
      title: '代码块任务',
      estimated_min: 20,
      subject_id: 'other',
      due_date: '',
      accept_criteria: '',
    },
  ]
  aiApi.chatStream.mockImplementationOnce(async (_body, cb) => {
    cb({ type: 'delta', text: '计划如下。' })
    cb({
      type: 'done',
      message_id: 107,
      suggested_tasks: tasks,
      draft_tasks: [],
      task_source: 'code_block',
      tools: [],
    })
  })
  await render()
  await wrapper.get('.composer textarea').setValue('排明天计划')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(wrapper.text()).not.toContain('AI 工具已生成')
  expect(wrapper.text()).toContain('一键导入为系统任务')
  await wrapper
    .findAll('button')
    .find((b) => b.text() === '一键导入为系统任务')
    .trigger('click')
  expect(wrapper.text()).toContain('来自回复末尾 yanshi_tasks 代码块')
})

it('AI 聊天快捷前往专注：只预填科目/方式/时长，不开始计时', async () => {
  useSubjectsStore().list = [{ id: 'math', name: '数学', archived: 0, order: 0 }]
  await render()
  await wrapper
    .findAll('.quick-prefill button')
    .find((b) => b.text().includes('前往专注'))
    .trigger('click')
  expect(wrapper.find('.quick-panel').exists()).toBe(true)
  await wrapper.get('.quick-panel input[type="number"]').setValue(45)
  await wrapper
    .findAll('.quick-panel button')
    .find((b) => b.text() === '前往专注页')
    .trigger('click')
  await flushPromises()
  expect(mocks.push).toHaveBeenCalledWith({
    path: '/focus',
    query: expect.objectContaining({ subjectId: 'math', mode: 'timer', minutes: '45' }),
  })
  expect(wrapper.find('.quick-panel').exists()).toBe(true)
})

it('AI 聊天快捷录入错题：取消丢弃草稿，确认才带预填跳到错题页', async () => {
  await db.subjects.put({ id: 'math', name: '数学', archived: 0, order: 0 })
  await render()
  await wrapper
    .findAll('.quick-prefill button')
    .find((b) => b.text().includes('录入错题'))
    .trigger('click')
  await wrapper
    .findAll('.quick-panel button')
    .find((b) => b.text() === '取消')
    .trigger('click')
  expect(wrapper.find('.quick-panel').exists()).toBe(false)
  expect(mocks.push).not.toHaveBeenCalled()
  await wrapper
    .findAll('.quick-prefill button')
    .find((b) => b.text().includes('录入错题'))
    .trigger('click')
  await wrapper.get('.quick-panel textarea').setValue('预填题干')
  await wrapper
    .findAll('.quick-panel button')
    .find((b) => b.text() === '去错题页确认')
    .trigger('click')
  await flushPromises()
  expect(mocks.push).toHaveBeenCalledWith({
    path: '/mistake/edit',
    query: expect.objectContaining({ subjectId: '', content: '预填题干' }),
  })

  await vi.waitFor(() =>
    expect(wrapper.find('.quick-panel option[value="math"]').exists()).toBe(true),
  )
  await wrapper.get('.quick-panel select').setValue('math')
  await wrapper
    .findAll('.quick-panel button')
    .find((b) => b.text() === '去错题页确认')
    .trigger('click')
  expect(mocks.push).toHaveBeenLastCalledWith({
    path: '/mistake/edit',
    query: expect.objectContaining({ subjectId: 'math', content: '预填题干' }),
  })
})

it('AI 建议的专注方案只出卡片确认：前往只预填，暂不不产生任何记录', async () => {
  useSubjectsStore().list = [{ id: 'math', name: '数学', archived: 0, order: 0 }]
  aiApi.chatStream.mockImplementationOnce(async (_body, cb) => {
    cb({ type: 'delta', text: '方案已备好。' })
    cb({
      type: 'done',
      message_id: 108,
      suggested_focus: { subject: '数学', duration_min: 25, mode: 'timer', content: '高数第三章' },
    })
  })
  await render()
  await wrapper.get('.composer textarea').setValue('我想学 25 分钟数学')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(wrapper.text()).toContain('确认开启专注：数学 · 25 分钟')
  expect(wrapper.text()).toContain('高数第三章')
  await wrapper
    .findAll('.focus-suggest button')
    .find((b) => b.text() === '暂不')
    .trigger('click')
  expect(wrapper.find('.focus-suggest').exists()).toBe(false)
  expect(mocks.push).not.toHaveBeenCalled()
})

it('AI 建议的专注方案：点立即前往只导航不计时，重复点击只导航一次', async () => {
  useSubjectsStore().list = [{ id: 'math', name: '数学', archived: 0, order: 0 }]
  aiApi.chatStream.mockImplementationOnce(async (_body, cb) => {
    cb({ type: 'delta', text: '方案已备好。' })
    cb({
      type: 'done',
      message_id: 109,
      suggested_focus: { subject: '英语', duration_min: 45, mode: 'stopwatch', content: '' },
    })
  })
  await render()
  await wrapper.get('.composer textarea').setValue('学 45 分钟英语')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  const go = wrapper.findAll('.focus-suggest button').find((b) => b.text() === '立即前往专注')
  // 模拟真实双击：两次点击之间不等待，让第二次落在第一次的导航进行中。
  await Promise.all([go.trigger('click'), go.trigger('click')])
  await flushPromises()
  expect(mocks.push).toHaveBeenCalledTimes(1)
  expect(mocks.push).toHaveBeenCalledWith({
    path: '/focus',
    query: expect.objectContaining({ subjectId: 'math', mode: 'stopwatch', minutes: '45' }),
  })
})

it('通用问答默认拒绝会附加学习摘要的旧链路，明确授权后才发送', async () => {
  await render({ consent: false })
  await wrapper
    .findAll('.scene-chip')
    .find((b) => b.text() === '通用问答')
    .trigger('click')
  const consent = wrapper.get('.ai-options input[type="checkbox"]')
  expect(consent.element.checked).toBe(false)
  const draft = wrapper.get('.composer textarea')
  await draft.setValue('讲一讲矩阵乘法')
  await draft.trigger('keydown', { key: 'Enter' })
  expect(wrapper.get('.send-btn').attributes('disabled')).toBeDefined()
  expect(aiApi.chatStream).not.toHaveBeenCalled()
  expect(aiApi.createConversation).not.toHaveBeenCalled()
  expect(syncEngine.syncNow).not.toHaveBeenCalled()
  await consent.setValue(true)
  aiApi.chatStream.mockImplementationOnce(async (_body, cb) => cb({ type: 'done' }))
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(aiApi.chatStream).toHaveBeenCalledOnce()
})

it('平台计量门关闭时展示真实授权项和能力，禁用手动调用', async () => {
  aiPlatform.catalog.mockResolvedValue({
    chat_available: false,
    blocked_code: 40920,
    default_model_id: 'm1',
    models: [{ id: 'm1', name: '测试目录响应', capabilities: ['text', 'vision'] }],
  })
  await render({ consent: false })
  await wrapper.get('.model-trigger').trigger('click')
  await flushPromises()
  const model = wrapper.findAll('.model-option').at(-1)
  expect(model.text()).toContain('文本 · 图片 · 暂不可用')
  expect(model.attributes('disabled')).toBeDefined()
  expect(wrapper.text()).toContain('平台模型计量与结算尚未启用')
  expect(wrapper.find('button[aria-label="AI 设置"]').exists()).toBe(false)
  expect(aiApi.key).not.toHaveBeenCalled()
  expect(aiPlatform.chatStream).not.toHaveBeenCalled()
})

it('平台目录授权的手动选择按会话保存，自动使用平台默认模型，不读取学习摘要', async () => {
  aiPlatform.catalog.mockResolvedValue({
    chat_available: true,
    learning_records_opt_out: true,
    default_model_id: 'm1',
    models: [
      { id: 'm1', name: '测试默认项', capabilities: ['text'] },
      { id: 'm2', name: '测试手动项', capabilities: ['text', 'vision'] },
    ],
  })
  aiPlatform.chatStream.mockImplementation(async (_body, cb) => cb({ type: 'done' }))
  aiApi.conversations.mockResolvedValue([
    { id: 41, title: '历史甲' },
    { id: 52, title: '历史乙' },
  ])
  aiApi.conversation.mockImplementation(async (id) => ({ id, title: String(id), messages: [] }))
  await render({ consent: false })
  await wrapper.get('.model-trigger').trigger('click')
  await flushPromises()
  await wrapper.findAll('.model-option').at(-1).trigger('click')
  await wrapper.get('.composer textarea').setValue('第一问')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(aiPlatform.chatStream.mock.calls[0][0]).toMatchObject({
    modelId: 'm2',
    learningRecords: false,
    conversationId: 41,
    useTools: false,
    useSearch: false,
  })
  expect(syncEngine.syncNow).not.toHaveBeenCalled()
  expect(aiApi.chatStream).not.toHaveBeenCalled()
  await wrapper.get('button[aria-label="历史对话"]').trigger('click')
  await flushPromises()
  await wrapper.findAll('.hist-row')[1].trigger('click')
  await flushPromises()
  await vi.waitFor(() => expect(wrapper.get('.model-trigger').text()).toBe('自动选择'))
  await wrapper.get('.composer textarea').setValue('第二问')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(aiPlatform.chatStream.mock.calls[1][0]).toMatchObject({
    modelId: 'm1',
    conversationId: 52,
  })
  await wrapper.get('button[aria-label="历史对话"]').trigger('click')
  await flushPromises()
  await wrapper.findAll('.hist-row')[0].trigger('click')
  await flushPromises()
  await vi.waitFor(() => expect(wrapper.get('.model-trigger').text()).toBe('测试手动项'))
})

it('输出长度不足时保留片段，在同一会话继续，保留下一个问题的草稿', async () => {
  aiApi.chatStream
    .mockImplementationOnce(async (_body, cb) => {
      cb({ type: 'delta', text: '第一步' })
      cb({ type: 'error', message_id: 10, message: '回答达到模型输出上限，内容未完整生成。' })
    })
    .mockImplementationOnce(async (_body, cb) => cb({ type: 'done' }))
  await render()
  await wrapper.get('.composer textarea').setValue('请完整推导')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(wrapper.get('.retry-row').text()).toContain('回复已达到模型输出上限')
  expect(wrapper.get('.answer').text()).toContain('第一步')
  await wrapper.get('.composer textarea').setValue('我另外有个问题')
  await wrapper.get('.retry-row button').trigger('click')
  await flushPromises()
  expect(aiApi.chatStream.mock.calls[1][0]).toMatchObject({
    conversation_id: 41,
    content: expect.stringContaining('中断的位置继续'),
  })
  expect(wrapper.get('.composer textarea').element.value).toBe('我另外有个问题')
})

it('文本文件经本地读取后进入可编辑草稿，快速离开也保留草稿', async () => {
  await render()
  const fileInput = wrapper.get('input[accept=".txt,.md,.csv"]')
  Object.defineProperty(fileInput.element, 'files', {
    configurable: true,
    value: [new File(['矩阵笔记'], 'note.txt')],
  })
  await fileInput.trigger('change')
  await flushPromises()
  expect(wrapper.get('.composer textarea').element.value).toContain('矩阵笔记')
  expect(attachmentApi.uploadImage).not.toHaveBeenCalled()
  await wrapper.get('.composer textarea').setValue('加入草稿')
  wrapper.unmount()
  wrapper = null
  await render({ consent: false })
  await vi.waitFor(() => expect(wrapper.get('.composer textarea').element.value).toBe('加入草稿'))
})

it('历史长回答保留公式、表格和代码高亮，逐字内容完整', async () => {
  const prose = '长回答用来覆盖段落滚动和完整文本展示。'.repeat(100)
  aiApi.conversations.mockResolvedValue([{ id: 60, title: '历史长问答' }])
  aiApi.conversation.mockResolvedValue({
    id: 60,
    messages: [
      {
        id: 90,
        role: 'assistant',
        content: [
          '## 矩阵',
          '$$ Ax = \\lambda x $$',
          '|科目|内容|\n|---|---|\n|数学|矩阵|',
          '```python\nreturn "test"\n```',
          prose,
        ].join('\n\n'),
      },
    ],
  })
  await render()
  await wrapper.get('button[aria-label="历史对话"]').trigger('click')
  await flushPromises()
  await wrapper.get('.hist-row').trigger('click')
  await vi.waitFor(() => expect(wrapper.get('.answer .katex-display').exists()).toBe(true))
  expect(wrapper.get('.answer .md-table td').text()).toBe('数学')
  expect(wrapper.get('.answer pre .code-token-keyword').text()).toBe('return')
  expect(wrapper.get('.answer pre code').text()).toBe('return "test"')
  expect(wrapper.get('.answer').text()).toContain(prose)
})

it('服务端撤销个人 API 后目录刷新失败也不会回退到个人服务', async () => {
  aiPlatform.catalog.mockResolvedValueOnce({
    models: [],
    chat_available: false,
    blocked_code: 40920,
  })
  aiPlatform.catalog.mockRejectedValueOnce(new Error('目录故障'))
  await render({ consent: false })
  expect(wrapper.find('button[aria-label="AI 设置"]').exists()).toBe(false)
  expect(aiApi.key).not.toHaveBeenCalled()
  await wrapper.get('.model-trigger').trigger('click')
  await flushPromises()
  await wrapper.get('.composer textarea').setValue('测试授权撤销')
  expect(wrapper.get('.send-btn').attributes('disabled')).toBeDefined()
  expect(aiApi.chatStream).not.toHaveBeenCalled()
  expect(aiPlatform.chatStream).not.toHaveBeenCalled()
})

it('平台适配器使用正式 run 路径，只发送用户端允许的字段', async () => {
  const { aiPlatform: client } = await vi.importActual('../src/api/aiPlatform')
  const fetch = vi.fn().mockResolvedValue(new Response('data: {"type":"done"}\n\n'))
  vi.stubGlobal('fetch', fetch)
  const onEvent = vi.fn()
  const { signal } = new AbortController()
  await client.chatStream(
    {
      modelId: 'platform-model-id',
      learningRecords: false,
      supportsLearningOptOut: true,
      scene: 'general',
      content: '合成测试素材',
      conversationId: 41,
      imageKeys: [],
      useTools: true,
      useSearch: true,
      provider: 'ignored',
      api_key: 'ignored',
      base_url: 'ignored',
    },
    onEvent,
    { signal },
  )
  expect(fetch).toHaveBeenCalledOnce()
  const [path, options] = fetch.mock.calls[0]
  expect(path).toBe('/api/v1/ai/runs')
  expect(options.signal).toBe(signal)
  expect(JSON.parse(options.body)).toEqual({
    model_id: 'platform-model-id',
    scene: 'general',
    content: '合成测试素材',
    conversation_id: 41,
    image_keys: [],
    use_tools: false,
    use_search: false,
    use_learning_records: false,
  })
  expect(onEvent).toHaveBeenCalledWith({ type: 'done' })
})

it('平台适配器未确认关闭学习记录时不会发出请求', async () => {
  const { aiPlatform: client } = await vi.importActual('../src/api/aiPlatform')
  const fetch = vi.fn()
  vi.stubGlobal('fetch', fetch)
  await expect(
    client.chatStream({ modelId: 'known', learningRecords: false }, vi.fn()),
  ).rejects.toThrow('当前服务无法关闭学习记录')
  expect(fetch).not.toHaveBeenCalled()
})

it('键盘关闭附件和模型菜单时恢复各自触发器焦点，菜单关闭时 Escape 不抢焦点', async () => {
  wrapper = mount(AiView, { attachTo: document.body })
  await flushPromises()
  vi.spyOn(wrapper.get('.composer-controls').element, 'getBoundingClientRect').mockReturnValue({
    left: 26,
    top: 220,
    width: 200,
  })
  for (const [selector, id] of [
    ['.attachment-trigger', 'ai-attachment-menu'],
    ['.model-trigger', 'ai-model-menu'],
  ]) {
    const trigger = wrapper.get(selector)
    await trigger.trigger('click')
    await flushPromises()
    const vp = window.visualViewport
    expect(wrapper.element.style.getPropertyValue('--ai-menu-width')).toBe(
      Math.floor((vp?.offsetLeft || 0) + (vp?.width || window.innerWidth) - 26 - 8) + 'px',
    )
    const firstOption = wrapper.get('#' + id + ' button:not([disabled])')
    firstOption.element.focus()
    expect(trigger.element.nextElementSibling.id).toBe(id)
    await firstOption.trigger('keydown', { key: 'Escape' })
    expect(wrapper.find('#' + id).exists()).toBe(false)
    expect(document.activeElement).toBe(trigger.element)
  }
  const composer = wrapper.get('.composer textarea')
  composer.element.focus()
  await composer.trigger('keydown', { key: 'Escape' })
  expect(document.activeElement).toBe(composer.element)
})

it('历史抽屉打开后获得焦点，Tab 在抽屉内循环，Escape 返回触发器', async () => {
  aiApi.conversations.mockResolvedValue([{ id: 87, title: '键盘访问历史', scene: 'general' }])
  wrapper = mount(AiView, { attachTo: document.body })
  await flushPromises()
  const trigger = wrapper.get('button[aria-label="历史对话"]')
  await trigger.trigger('click')
  await flushPromises()
  const dialog = wrapper.get('[role="dialog"][aria-labelledby="ai-history-title"]')
  const close = dialog.get('button[aria-label="关闭历史对话"]')
  const last = dialog.get('button[aria-label="删除对话：键盘访问历史"]')
  expect(document.activeElement).toBe(close.element)
  await close.trigger('keydown', { key: 'Tab', shiftKey: true })
  expect(document.activeElement).toBe(last.element)
  await last.trigger('keydown', { key: 'Tab' })
  expect(document.activeElement).toBe(close.element)
  await close.trigger('keydown', { key: 'Escape' })
  expect(wrapper.find('#ai-history-dialog').exists()).toBe(false)
  expect(document.activeElement).toBe(trigger.element)
})

it.each(reviewWidths)('%ipx 点击停止立即关闭 SSE，重开历史仍保留停止和重试状态', async (width) => {
  window.happyDOM.setViewport({ width, height: 844 })
  const session = { id: 41, title: '用户主动停止的回复', scene: 'general' }
  aiApi.conversations.mockResolvedValue([session])
  const historical = {
    ...session,
    messages: [
      { id: 71, role: 'user', content: '说明推导' },
      { id: 72, role: 'assistant', state: 'streaming', run_id: 'run-72', content: '已生成的推导' },
    ],
  }
  aiApi.conversation.mockResolvedValue(historical)
  let signal
  aiApi.chatStream.mockImplementationOnce(async (_body, onEvent, options) => {
    signal = options.signal
    onEvent({ type: 'status', state: 'waiting_first_token', message_id: 72, run_id: 'run-72' })
    onEvent({ type: 'delta', text: '已生成的推导' })
    await new Promise((resolve) => signal.addEventListener('abort', resolve, { once: true }))
  })
  let confirmCancellation
  aiPlatform.cancel.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        confirmCancellation = resolve
      }),
  )
  await render()
  await wrapper.get('.composer textarea').setValue('说明推导')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  await wrapper.get('.send-btn.stop').trigger('click')
  expect(aiPlatform.cancel).toHaveBeenCalledExactlyOnceWith(72, 'run-72')
  expect(signal.aborted).toBe(true)
  await vi.waitFor(() => expect(wrapper.get('.retry-row').text()).toContain('已停止生成'))
  expect(wrapper.find('.send-btn.stop').exists()).toBe(false)
  expect(wrapper.get('.answer').text()).toBe('已生成的推导')
  await vi.waitFor(async () => expect((await db.kv.get('ai:stopped:41'))?.value).toEqual([72]))
  wrapper.unmount()
  await render()
  await openHistoryItem(session.title)
  expect(wrapper.get('.retry-state-title').text()).toBe('已停止接收，服务端状态未确认')
  expect(wrapper.text()).not.toContain('该会话仍在生成')
  expect(wrapper.get('.retry-row button').attributes('disabled')).toBeDefined()
  confirmCancellation({ state: 'canceled', message_id: 72, run_id: 'run-72' })
  expect(aiPlatform.cancel).toHaveBeenCalledTimes(2)
  aiApi.conversation.mockResolvedValue({
    ...session,
    messages: historical.messages.map((row) =>
      row.id === 72 ? { ...row, state: 'canceled' } : row,
    ),
  })
  await openHistoryItem(session.title)
  await vi.waitFor(() => expect(wrapper.get('.retry-state-title').text()).toBe('已停止生成'))
  await vi.waitFor(() =>
    expect(wrapper.get('.retry-row button').attributes('disabled')).toBeUndefined(),
  )
})

it.each(reviewWidths)(
  '%ipx 发出请求后未收到运行标识就停止，重开后按原请求 ID 重试',
  async (width) => {
    window.happyDOM.setViewport({ width, height: 844 })
    isolatedCatalog()
    const session = { id: 41, title: '还未收到运行标识', scene: 'kaoyan', messages: [] }
    aiApi.conversations.mockResolvedValue([session])
    aiApi.conversation.mockResolvedValue(session)
    aiPlatform.chatStream
      .mockImplementationOnce(
        (_body, _onEvent, { signal }) =>
          new Promise((resolve) => signal.addEventListener('abort', resolve, { once: true })),
      )
      .mockImplementationOnce(async (_body, onEvent) => onEvent({ type: 'done', message_id: 73 }))
    await render({ consent: false })
    await wrapper.get('.composer textarea').setValue('首个状态到达前停止')
    await wrapper.get('.send-btn').trigger('click')
    await vi.waitFor(() => expect(aiPlatform.chatStream).toHaveBeenCalledOnce())
    await wrapper.get('.send-btn.stop').trigger('click')
    await vi.waitFor(() => expect(wrapper.get('.retry-row').text()).toContain('已停止生成'))
    await vi.waitFor(async () =>
      expect((await db.kv.get('ai:pending-wallet:41'))?.value.stopRequested).toBe(true),
    )
    wrapper.unmount()
    await render({ consent: false })
    await openHistoryItem(session.title)
    const recovery = wrapper.get('.wallet-recovery')
    expect(recovery.text()).toContain('已停止生成')
    await recovery.get('button').trigger('click')
    await vi.waitFor(() => expect(aiPlatform.chatStream).toHaveBeenCalledTimes(2))
    expect(aiPlatform.chatStream.mock.calls[1][0]).toEqual(aiPlatform.chatStream.mock.calls[0][0])
    expect(aiPlatform.quote).toHaveBeenCalledOnce()
    await vi.waitFor(async () => expect(await db.kv.get('ai:pending-wallet:41')).toBeUndefined())
  },
)

it('服务端报告结构化截断状态时提供续答，任务转换保留已有草稿', async () => {
  aiApi.chatStream
    .mockImplementationOnce(async (_body, onEvent) => {
      onEvent({ type: 'delta', text: '完整建议' })
      onEvent({ type: 'done', message_id: 72 })
    })
    .mockImplementationOnce(async (_body, onEvent) => {
      onEvent({ type: 'delta', text: '部分任务' })
      onEvent({ type: 'error', state: 'truncated', message: '文本未写完', message_id: 73 })
    })
  await render()
  const draft = wrapper.get('.composer textarea')
  await draft.setValue('给我建议')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  await draft.setValue('我还要写下一条问题')
  await wrapper
    .findAll('button')
    .find((button) => button.text() === '将建议转为练习任务')
    .trigger('click')
  await flushPromises()
  expect(aiApi.chatStream.mock.calls[1][0]).toMatchObject({
    scene: 'plan',
    content: expect.stringContaining('完整建议'),
  })
  expect(draft.element.value).toBe('我还要写下一条问题')
  expect(wrapper.get('.retry-row button').text()).toBe('继续回答')
})

function platformFileCatalog(capabilities = ['text']) {
  aiPlatform.catalog.mockResolvedValue({
    chat_available: true,
    personal_api_enabled: false,
    learning_records_opt_out: true,
    default_model_id: 'platform-model',
    models: [{ id: 'platform-model', name: '平台模型', capabilities }],
  })
}

it('目录已开放且钱包明确关闭时，可直接使用授权模型发送', async () => {
  platformFileCatalog()
  aiPlatform.wallet.mockRejectedValueOnce(
    Object.assign(new Error('隔离钱包未启用'), { status: 409, code: 40920 }),
  )
  aiPlatform.chatStream.mockImplementationOnce(async (_body, onEvent) => {
    onEvent({ type: 'delta', text: '平台模型的回答' })
    onEvent({ type: 'done', message_id: 73 })
  })

  await render({ consent: false })
  await wrapper.get('.composer textarea').setValue('免费阶段的普通问答')
  expect(wrapper.get('.send-btn').attributes('disabled')).toBeUndefined()
  expect(wrapper.text()).not.toContain('研时额度暂不可读')
  await wrapper.get('.send-btn').trigger('click')
  await vi.waitFor(() => expect(wrapper.get('.answer').text()).toBe('平台模型的回答'))

  const [payload] = aiPlatform.chatStream.mock.calls[0]
  expect(payload).toMatchObject({ modelId: 'platform-model', learningRecords: false })
  expect(payload).not.toHaveProperty('quoteId')
  expect(aiPlatform.quote).not.toHaveBeenCalled()
  expect(aiApi.key).not.toHaveBeenCalled()
})

it.each([
  [390, false],
  [1280, true],
])('%ipx 免费模式停止新回答时保留旧隔离请求（已收到运行标识 %s）', async (width, receivedRunId) => {
  window.happyDOM.setViewport({ width, height: 844 })
  platformFileCatalog()
  aiPlatform.wallet.mockRejectedValue(
    Object.assign(new Error('隔离钱包未启用'), { status: 409, code: 40920 }),
  )
  const session = { id: 41, title: '切换前的对话', scene: 'general', messages: [] }
  aiApi.conversations.mockResolvedValue([session])
  aiApi.conversation.mockResolvedValue(session)
  const pending = {
    request: {
      requestId: 'old-request',
      conversationId: session.id,
      quoteId: 'old-quote',
      content: '旧问题',
    },
    runId: 'old-run',
  }
  await db.kv.put({ key: 'ai:pending-wallet:41', value: pending })
  aiPlatform.chatStream.mockImplementationOnce(async (_body, onEvent, { signal }) => {
    if (receivedRunId)
      onEvent({ type: 'status', state: 'streaming', message_id: 15, run_id: 'new-run' })
    await new Promise((resolve) => signal.addEventListener('abort', resolve, { once: true }))
  })
  aiPlatform.cancel.mockResolvedValueOnce({ state: 'canceled' })

  await render({ consent: false })
  await openHistoryItem(session.title)
  const draft = wrapper.get('.composer textarea')
  await draft.setValue('新的免费问题')
  expect(wrapper.text()).toContain('上一条隔离请求尚未确认，免费问答可继续')
  expect(wrapper.get('.send-btn').attributes('disabled')).toBeUndefined()
  await wrapper.get('.send-btn').trigger('click')
  await vi.waitFor(() => expect(aiPlatform.chatStream).toHaveBeenCalledOnce())
  expect(aiPlatform.chatStream.mock.calls[0][0]).toMatchObject({
    conversationId: 41,
    content: '新的免费问题',
  })
  expect(aiPlatform.quote).not.toHaveBeenCalled()
  await wrapper.get('button[aria-label="停止生成"]').trigger('click')
  await vi.waitFor(() => expect(wrapper.get('button[aria-label="发送问题"]').exists()).toBe(true))

  if (receivedRunId) expect(aiPlatform.cancel).toHaveBeenCalledExactlyOnceWith(15, 'new-run')
  else expect(aiPlatform.cancel).not.toHaveBeenCalled()
  expect((await db.kv.get('ai:pending-wallet:41')).value).toEqual(pending)
})

it('钱包关闭时仍等待服务端记录的进行中回答', async () => {
  platformFileCatalog()
  aiPlatform.wallet.mockRejectedValue(
    Object.assign(new Error('隔离钱包未启用'), { status: 409, code: 40920 }),
  )
  const session = {
    id: 41,
    title: '正在处理的对话',
    scene: 'general',
    messages: [
      {
        id: 12,
        role: 'assistant',
        state: 'streaming',
        run_id: 'active-run',
        content: '已接收的片段',
      },
    ],
  }
  aiApi.conversations.mockResolvedValue([session])
  aiApi.conversation.mockResolvedValue(session)
  await db.kv.put({
    key: 'ai:pending-wallet:41',
    value: {
      request: {
        requestId: 'active-request',
        conversationId: session.id,
        quoteId: 'active-quote',
        content: '正在回答的问题',
      },
      runId: 'active-run',
    },
  })

  await render({ consent: false })
  await openHistoryItem(session.title)
  await wrapper.get('.composer textarea').setValue('等待中的草稿')
  expect(wrapper.get('.send-btn').attributes('disabled')).toBeDefined()
  expect(wrapper.text()).not.toContain('免费问答可继续')
  expect(aiPlatform.chatStream).not.toHaveBeenCalled()
})

it('钱包查询发生其他冲突时保留草稿并禁用发送', async () => {
  platformFileCatalog()
  aiPlatform.wallet.mockRejectedValueOnce(
    Object.assign(new Error('钱包状态冲突'), { status: 409, code: 40922 }),
  )

  await render({ consent: false })
  const draft = wrapper.get('.composer textarea')
  await draft.setValue('这条问题应保留')
  expect(wrapper.text()).toContain('研时额度暂不可读')
  expect(wrapper.get('.send-btn').attributes('disabled')).toBeDefined()
  await draft.trigger('keydown', { key: 'Enter' })

  expect(draft.element.value).toBe('这条问题应保留')
  expect(aiPlatform.chatStream).not.toHaveBeenCalled()
})

async function selectFiles(selector, files) {
  const picker = wrapper.get(selector)
  Object.defineProperty(picker.element, 'files', { configurable: true, value: files })
  await picker.trigger('change')
  await flushPromises()
}

it('文档只在发送时使用请求级 multipart 问答，跳过学习摘要并保留真实回复', async () => {
  platformFileCatalog()
  vi.spyOn(syncEngine, 'syncNow')
  aiPlatform.documentChat.mockResolvedValue({
    reply: '这是文档要点。',
    message_id: 73,
    conversation_id: 41,
    title: '文档问答',
  })
  await render()
  const pdf = new File(['%PDF-1.6'], 'matrix.pdf', { type: 'application/pdf' })
  await selectFiles('input[accept=".pdf,.docx,.pptx,.xlsx"]', [pdf])
  expect(wrapper.get('.ai-document-list').text()).toContain('matrix.pdf')
  expect(aiPlatform.documentChat).not.toHaveBeenCalled()
  expect(wrapper.get('.ai-options input[type=checkbox]').attributes('disabled')).toBeDefined()
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(aiPlatform.documentChat).toHaveBeenCalledOnce()
  expect(aiPlatform.documentChat.mock.calls[0][0]).toMatchObject({
    content: '请概括这些文档的要点。',
    conversationId: 41,
    learningRecords: false,
    useTools: false,
  })
  expect(aiPlatform.documentChat.mock.calls[0][1]).toEqual([
    expect.objectContaining({ name: pdf.name, blob: pdf }),
  ])
  expect(aiPlatform.chatStream).not.toHaveBeenCalled()
  expect(syncEngine.syncNow).not.toHaveBeenCalled()
  expect(wrapper.get('.answer').text()).toBe('这是文档要点。')
})

it('平台计量门关闭时选择文档和音频都不会发出请求', async () => {
  aiPlatform.catalog.mockResolvedValue({
    chat_available: false,
    blocked_code: 40920,
    personal_api_enabled: false,
    learning_records_opt_out: true,
    default_model_id: 'platform-model',
    models: [
      { id: 'platform-model', name: '平台模型', capabilities: ['text', 'audio_transcription'] },
    ],
  })
  await render({ consent: false })
  await selectFiles('input[accept=".pdf,.docx,.pptx,.xlsx"]', [new File(['x'], 'sample.pdf')])
  await selectFiles('input[accept=".wav,.mp3,.webm,.m4a,.mp4"]', [new File(['x'], 'sample.wav')])
  expect(wrapper.find('.ai-document-list').exists()).toBe(false)
  expect(aiPlatform.documentChat).not.toHaveBeenCalled()
  expect(aiPlatform.transcribe).not.toHaveBeenCalled()
})

it('授权音频模型将服务端转写放入草稿，不自动发送问题', async () => {
  platformFileCatalog(['text', 'audio_transcription'])
  aiPlatform.transcribe.mockResolvedValue({ text: '转写文字', run_id: 'audio-run' })
  await render({ consent: false })
  await wrapper.get('.composer textarea').setValue('已有草稿')
  const recording = new File(['audio'], 'sample.wav', { type: 'audio/wav' })
  await selectFiles('input[accept=".wav,.mp3,.webm,.m4a,.mp4"]', [recording])
  expect(aiPlatform.transcribe).toHaveBeenCalledExactlyOnceWith(recording, 'platform-model')
  expect(wrapper.get('.composer textarea').element.value).toBe('已有草稿\n\n转写文字')
  expect(aiPlatform.chatStream).not.toHaveBeenCalled()
})

it('支持独立公开搜索的平台模型可在学习记录关闭时联网', async () => {
  platformFileCatalog()
  aiApi.enabled.mockResolvedValue({
    enabled: false,
    personal_api_enabled: false,
    search: true,
    tools: false,
  })
  aiPlatform.chatStream.mockImplementation(async (_request, onEvent) =>
    onEvent({ type: 'done', message_id: 74 }),
  )
  await render({ consent: false })
  const search = wrapper.get('.search-btn')
  expect(search.attributes('disabled')).toBeUndefined()
  await search.trigger('click')
  await wrapper.get('.composer textarea').setValue('查一下官方考试公告')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(aiPlatform.chatStream.mock.calls[0][0]).toMatchObject({
    useSearch: true,
    publicSearch: true,
    learningRecords: false,
    useTools: false,
  })
  expect(syncEngine.syncNow).not.toHaveBeenCalled()
})

it('文档和音频适配器生成后端契约要求的 multipart 字段', async () => {
  const { aiPlatform: client } = await vi.importActual('../src/api/aiPlatform')
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(new Response(JSON.stringify({ code: 0, data: { reply: '摘要' } })))
    .mockResolvedValueOnce(new Response(JSON.stringify({ code: 0, data: { text: '转写' } })))
  vi.stubGlobal('fetch', fetch)
  const doc = new File(['document'], 'notes.docx')
  await client.documentChat(
    {
      modelId: 'local-test-id',
      content: '概括文档',
      learningRecords: true,
      supportsLearningOptOut: true,
      useTools: true,
      useSearch: true,
      publicSearch: true,
    },
    [{ name: doc.name, blob: doc }],
  )
  const [path, options] = fetch.mock.calls[0]
  expect(path).toBe('/api/v1/ai/chat/documents')
  expect(options.headers['Content-Type']).toBeUndefined()
  expect(JSON.parse(options.body.get('chat'))).toMatchObject({
    model_id: 'local-test-id',
    use_learning_records: false,
    use_tools: false,
    use_search: true,
  })
  expect(options.body.getAll('file').map((file) => file.name)).toEqual(['notes.docx'])
  await client.transcribe(new File(['recording'], 'notes.wav'), 'audio-model')
  const [audioPath, audioOptions] = fetch.mock.calls[1]
  expect(audioPath).toBe('/api/v1/ai/audio/transcriptions')
  expect(JSON.parse(audioOptions.body.get('selection'))).toEqual({ model_id: 'audio-model' })
  expect(audioOptions.body.get('file').name).toBe('notes.wav')
})

async function openHistoryItem(label) {
  await wrapper.get('button[aria-label="历史对话"]').trigger('click')
  await flushPromises()
  const buttons = wrapper.findAll('.hist-meta')
  await buttons.find((button) => button.text().includes(label)).trigger('click')
  await vi.waitFor(() => expect(wrapper.get('.nav-sub').text()).toBe(label))
}

it('历史会话各自保存草稿，新对话读取原来的默认草稿', async () => {
  const sessions = [
    { id: 70, title: '会话甲' },
    { id: 71, title: '会话乙' },
  ]
  aiApi.conversations.mockResolvedValue(sessions)
  aiApi.conversation.mockImplementation(async (id) => ({
    ...sessions.find((item) => item.id === id),
    messages: [],
  }))
  await db.kv.put({ key: 'ai:draft', value: { content: '旧版保存的新对话草稿', images: [] } })
  await render()
  const composer = wrapper.get('.composer textarea')
  await vi.waitFor(() => expect(composer.element.value).toBe('旧版保存的新对话草稿'))
  await openHistoryItem('会话甲')
  expect(composer.element.value).toBe('')
  await composer.setValue('甲的问题，尚未发送')
  await openHistoryItem('会话乙')
  expect(composer.element.value).toBe('')
  await composer.setValue('乙的问题，尚未发送')
  await openHistoryItem('会话甲')
  expect(composer.element.value).toBe('甲的问题，尚未发送')
  await wrapper.get('.nav-actions button[aria-label="新建对话"]').trigger('click')
  await vi.waitFor(() => expect(composer.element.value).toBe('旧版保存的新对话草稿'))

  wrapper.unmount()
  wrapper = null
  sessionStorage.clear()
  await render()
  await openHistoryItem('会话乙')
  expect(wrapper.get('.composer textarea').element.value).toBe('乙的问题，尚未发送')
})

it('首次创建会话期间写下的下一条草稿随新会话保存，默认草稿槽被清空', async () => {
  let create
  aiApi.createConversation.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        create = resolve
      }),
  )
  aiApi.chatStream.mockImplementation(async (_request, onEvent) =>
    onEvent({ type: 'done', message_id: 53 }),
  )
  await render()
  const composer = wrapper.get('.composer textarea')
  await composer.setValue('要发送的第一问')
  await wrapper.get('.send-btn').trigger('click')
  await vi.waitFor(() => expect(create).toBeTypeOf('function'))
  await composer.setValue('创建会话时写下的下一问')
  create({ id: 41 })
  await flushPromises()
  await vi.waitFor(async () => {
    expect((await db.kv.get('ai:draft:41'))?.value.content).toBe('创建会话时写下的下一问')
    expect(await db.kv.get('ai:draft')).toBeUndefined()
  })
  await wrapper.get('.nav-actions button[aria-label="新建对话"]').trigger('click')
  await vi.waitFor(() => expect(composer.element.value).toBe(''))
})

it.each(['', '创建会话时写下的新草稿'])(
  '免费问答尚未发出时停止会保留草稿（%s）',
  async (nextDraft) => {
    platformFileCatalog()
    aiPlatform.wallet.mockRejectedValueOnce(
      Object.assign(new Error('隔离钱包未启用'), { status: 409, code: 40920 }),
    )
    let create
    aiApi.createConversation.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          create = resolve
        }),
    )
    await render({ consent: false })
    const draft = wrapper.get('.composer textarea')
    const original = '  第一条问题，尚未发送  '
    await draft.setValue(original)
    await wrapper.get('.send-btn').trigger('click')
    await vi.waitFor(() => expect(create).toBeTypeOf('function'))

    if (nextDraft) await draft.setValue(nextDraft)
    await wrapper.get('button[aria-label="停止生成"]').trigger('click')
    create({ id: 41 })
    const expected = nextDraft || original
    await vi.waitFor(async () =>
      expect((await db.kv.get('ai:draft:41'))?.value.content).toBe(expected),
    )

    expect(draft.element.value).toBe(expected)
    expect(aiPlatform.chatStream).not.toHaveBeenCalled()
    expect(aiPlatform.quote).not.toHaveBeenCalled()
    expect(wrapper.findAll('.chat-msg.user')).toHaveLength(nextDraft ? 1 : 0)
    expect(await db.kv.get('ai:draft')).toBeUndefined()
  },
)

it('先点甲后点乙时只恢复最后选中会话的草稿', async () => {
  const sessions = [
    { id: 72, title: '会话甲' },
    { id: 73, title: '会话乙' },
  ]
  aiApi.conversations.mockResolvedValue(sessions)
  const resolveHistory = new Map()
  aiApi.conversation.mockImplementation(
    (id) => new Promise((resolve) => resolveHistory.set(id, resolve)),
  )
  await db.kv.bulkPut([
    { key: 'ai:draft:72', value: { content: '甲的草稿' } },
    { key: 'ai:draft:73', value: { content: '乙的草稿' } },
  ])
  await render()
  await wrapper.get('button[aria-label="历史对话"]').trigger('click')
  await flushPromises()
  const options = wrapper.findAll('.hist-meta')
  await options[0].trigger('click')
  await options[1].trigger('click')
  resolveHistory.get(73)({ ...sessions[1], messages: [] })
  await vi.waitFor(() => expect(wrapper.get('.composer textarea').element.value).toBe('乙的草稿'))
  resolveHistory.get(72)({ ...sessions[0], messages: [] })
  await flushPromises()
  expect(wrapper.get('.nav-sub').text()).toBe('会话乙')
  expect(wrapper.get('.composer textarea').element.value).toBe('乙的草稿')
})

it('切换会话期间完成的图片上传只更新原草稿，重新打开后不重复上传', async () => {
  const sessions = [
    { id: 80, title: '带图的会话' },
    { id: 81, title: '另一会话' },
  ]
  aiApi.conversations.mockResolvedValue(sessions)
  aiApi.conversation.mockImplementation(async (id) => ({
    ...sessions.find((item) => item.id === id),
    messages: [],
  }))
  let completeUpload
  attachmentApi.uploadImage.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        completeUpload = resolve
      }),
  )
  await render()
  await openHistoryItem('带图的会话')
  await selectFiles('input[accept="image/jpeg,image/png,image/webp"]:not([capture])', [
    new NodeFile(['image bytes'], 'queued.png', { type: 'image/png' }),
  ])
  expect(wrapper.text()).toContain('上传中')
  await openHistoryItem('另一会话')
  expect(wrapper.find('.pending-images').exists()).toBe(false)
  completeUpload({ key: 'images/completed-upload.png' })
  await vi.waitFor(async () =>
    expect((await db.kv.get('ai:draft:80'))?.value.images[0].key).toBe(
      'images/completed-upload.png',
    ),
  )
  await openHistoryItem('带图的会话')
  expect(wrapper.find('.pending-images').exists()).toBe(true)
  expect(wrapper.text()).not.toContain('上传/重试')
  expect(attachmentApi.uploadImage).toHaveBeenCalledOnce()
  expect(await db.kv.get('ai:draft:81')).toBeUndefined()
})

it('自动选择仅在默认模型不可用时使用目录授权的备用模型', async () => {
  aiPlatform.catalog.mockResolvedValue({
    chat_available: true,
    personal_api_enabled: false,
    learning_records_opt_out: true,
    default_model_id: 'paused-default',
    fallback_model_id: 'authorized-backup',
    models: [
      { id: 'paused-default', name: '暂停的默认模型', available: false, capabilities: ['text'] },
      { id: 'authorized-backup', name: '授权备用模型', capabilities: ['text'] },
    ],
  })
  aiPlatform.chatStream.mockImplementation(async (_body, onEvent) =>
    onEvent({ type: 'done', message_id: 25 }),
  )
  await render({ consent: false })
  await wrapper.get('.model-trigger').trigger('click')
  await flushPromises()
  const automaticOption = wrapper
    .findAll('.model-option')
    .find((option) => option.text().includes('自动选择'))
  expect(automaticOption.text()).toContain('授权备用模型')
  await automaticOption.trigger('click')
  await wrapper.get('.composer textarea').setValue('合成测试问题')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(aiPlatform.chatStream.mock.calls[0][0]).toMatchObject({ modelId: 'authorized-backup' })
})

it('手动模型从授权目录消失后保留不可用状态，需用户切回自动选择', async () => {
  const defaultModel = { id: 'authorized-default', name: '授权默认模型', capabilities: ['text'] }
  const catalog = {
    chat_available: true,
    personal_api_enabled: false,
    learning_records_opt_out: true,
    default_model_id: defaultModel.id,
    fallback_model_id: defaultModel.id,
    models: [defaultModel, { id: 'restricted', name: '手动模型', capabilities: ['text'] }],
  }
  aiPlatform.catalog.mockResolvedValue(catalog)
  await render({ consent: false })
  await wrapper.get('.model-trigger').trigger('click')
  await flushPromises()
  await wrapper
    .findAll('.model-option')
    .find((option) => option.text().includes('手动模型'))
    .trigger('click')
  aiPlatform.catalog.mockResolvedValue({ ...catalog, models: [defaultModel] })
  await wrapper.get('.model-trigger').trigger('click')
  await flushPromises()
  await wrapper.get('.composer textarea').setValue('授权变更后待发送')
  await wrapper.get('.composer textarea').trigger('keydown', { key: 'Enter' })
  expect(wrapper.get('.send-btn').attributes('disabled')).toBeDefined()
  expect(aiPlatform.chatStream).not.toHaveBeenCalled()
  await wrapper
    .findAll('.model-option')
    .find((option) => option.text().includes('自动选择'))
    .trigger('click')
  expect(wrapper.get('.send-btn').attributes('disabled')).toBeUndefined()
})

const isolatedModel = {
  id: '98dcca54-c116-4406-a9f4-c7f6fe099c33',
  name: '隔离测试模型',
  capabilities: ['text'],
}
function isolatedCatalog() {
  aiPlatform.catalog.mockResolvedValue({
    chat_available: true,
    personal_api_enabled: false,
    learning_records_opt_out: true,
    default_model_id: isolatedModel.id,
    models: [isolatedModel],
  })
  aiPlatform.wallet.mockResolvedValue({
    policy_version: 'isolated-text-v1',
    available: 1230,
    reserved: 0,
  })
  aiPlatform.quote.mockResolvedValue({ quote_id: 'wallet-quote', model_id: isolatedModel.id })
}

it('已确认开启的钱包失去访问时，保留隔离状态并阻止下一次发送', async () => {
  isolatedCatalog()
  aiPlatform.chatStream.mockImplementationOnce(async (_body, onEvent) => {
    onEvent({ type: 'done', message_id: 41, run_id: 'wallet-run' })
  })
  await render({ consent: false })
  aiPlatform.wallet.mockRejectedValue(
    Object.assign(new Error('隔离钱包未启用'), { status: 409, code: 40920 }),
  )
  const draft = wrapper.get('.composer textarea')
  await draft.setValue('已启动的隔离问答')
  await wrapper.get('.send-btn').trigger('click')
  await vi.waitFor(() => expect(wrapper.text()).toContain('研时额度暂不可读'))
  await draft.setValue('下一条草稿')
  expect(wrapper.get('.send-btn').attributes('disabled')).toBeDefined()
  await draft.trigger('keydown', { key: 'Enter' })
  expect(aiPlatform.chatStream).toHaveBeenCalledOnce()
  expect(draft.element.value).toBe('下一条草稿')
})

it('目录仍在读取时先展示已有服务的额度，等待授权目录期间禁止提交', async () => {
  let resolveCatalog
  aiPlatform.catalog.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        resolveCatalog = resolve
      }),
  )
  aiApi.usage.mockResolvedValue({ requests: 3, remaining: 2, daily_limit: 5 })
  await render()
  await wrapper.get('.composer textarea').setValue('目录返回前的问题')
  expect(wrapper.text()).toContain('今日已用 3 次 · 剩余 2 次')
  expect(wrapper.get('.send-btn').attributes('disabled')).toBeDefined()
  expect(aiApi.key).not.toHaveBeenCalled()
  resolveCatalog({ models: [], chat_available: false })
  await vi.waitFor(() => expect(wrapper.get('.send-btn').attributes('disabled')).toBeUndefined())
})

it('隔离钱包只提交普通文本并展示实际扣减收据', async () => {
  isolatedCatalog()
  aiApi.enabled.mockResolvedValue({
    enabled: false,
    personal_api_enabled: false,
    search: true,
    tools: true,
  })
  aiApi.usage.mockResolvedValue({ requests: 3, remaining: 2, daily_limit: 5 })
  aiPlatform.chatStream.mockImplementationOnce(async (_body, onEvent) => {
    onEvent({ type: 'delta', text: '隔离测试回答' })
    onEvent({
      type: 'done',
      message_id: 41,
      run_id: 'wallet-run',
      prompt_tokens: 500,
      completion_tokens: 299,
      receipt: {
        state: 'succeeded',
        quote_units: 132,
        debited_units: 21,
        input_tokens: 500,
        output_tokens: 299,
      },
    })
  })
  await render({ consent: false })
  expect(wrapper.text()).toContain('研时额度可用 1230 · 预占 0')
  expect(wrapper.text()).not.toContain('今日已用 3 次')
  expect(wrapper.get('.search-btn').attributes('disabled')).toBeDefined()
  const consent = wrapper.get('.ai-options input[type=checkbox]')
  expect(consent.attributes('disabled')).toBeDefined()
  expect(consent.element.checked).toBe(false)
  await wrapper.get('.composer textarea').setValue('检查隔离钱包')
  await wrapper.get('.send-btn').trigger('click')
  await vi.waitFor(() => expect(aiPlatform.chatStream).toHaveBeenCalledOnce())
  expect(aiPlatform.chatStream.mock.calls[0][0]).toMatchObject({
    requestId: expect.stringMatching(/^[0-9a-f-]{36}$/i),
    quoteId: 'wallet-quote',
    learningRecords: false,
    imageKeys: [],
    useSearch: false,
    useTools: false,
  })
  expect(aiPlatform.quote).toHaveBeenCalledExactlyOnceWith(
    expect.objectContaining({
      modelId: isolatedModel.id,
      content: '检查隔离钱包',
      conversationId: 41,
    }),
  )
  expect(aiApi.createConversation).toHaveBeenCalledWith({ scene: 'kaoyan', title: '检查隔离钱包' })
  await vi.waitFor(() =>
    expect(wrapper.get('[aria-label="用量收据"] > span').text()).toBe('研时额度消耗 21'),
  )
  expect(wrapper.text()).not.toContain('799 tokens')
})

it.each([
  [0, '研时额度消耗 0'],
  [null, '研时额度待结算'],
])('隔离钱包收据区分零扣减和待结算', async (debitedUnits, label) => {
  isolatedCatalog()
  aiPlatform.chatStream.mockImplementationOnce(async (_body, onEvent) => {
    onEvent({
      type: 'done',
      message_id: 41,
      run_id: 'wallet-run',
      receipt: { quote_units: 132, debited_units: debitedUnits },
    })
  })
  await render({ consent: false })
  await wrapper.get('.composer textarea').setValue('核对收据')
  await wrapper.get('.send-btn').trigger('click')
  await vi.waitFor(() => expect(wrapper.get('[aria-label="用量收据"] > span').text()).toBe(label))
})

it.each([
  [{ state: 'succeeded', served_model: '<b>model-a</b>' }, true],
  [{ state: 'succeeded', served_model: null }, false],
  [{ state: 'failed', reason: 'model_unverified', served_model: 'other' }, false],
])('用量收据只按成功当次的上游回报展示模型文字', async (receipt, visible) => {
  isolatedCatalog()
  aiPlatform.chatStream.mockImplementationOnce(async (_body, onEvent) => {
    onEvent({ type: 'done', message_id: 41, run_id: 'wallet-run', receipt })
  })
  await render({ consent: false })
  await wrapper.get('.composer textarea').setValue('核对本次模型')
  await wrapper.get('.send-btn').trigger('click')
  await vi.waitFor(() => expect(wrapper.find('.receipt-card').exists()).toBe(true))
  const details = wrapper.get('.receipt-card details')
  expect(details.text().includes('上游回报模型')).toBe(visible)
  if (visible) {
    expect(details.text()).toContain('<b>model-a</b>')
    expect(details.find('b').exists()).toBe(false)
  }
})

it('隔离免费报价和收据明确标记免费，隐藏钱包余额并单独展示供应商明细', async () => {
  isolatedCatalog()
  aiPlatform.quote.mockResolvedValueOnce({
    quote_id: 'free-quote',
    model_id: isolatedModel.id,
    policy_version: 'isolated-free-text-v1',
  })
  aiPlatform.chatStream.mockImplementationOnce(async (_body, onEvent) => {
    onEvent({
      type: 'done',
      message_id: 41,
      run_id: 'free-run',
      receipt: { billing_mode: 'free', debited_units: 0, input_tokens: 500, output_tokens: 299 },
    })
  })
  await render({ consent: false })
  await wrapper.get('.composer textarea').setValue('检查免费收据')
  await wrapper.get('.send-btn').trigger('click')

  await vi.waitFor(() =>
    expect(wrapper.get('[aria-label="用量收据"] > span').text()).toBe('本次免费'),
  )
  expect(wrapper.text()).toContain('隔离免费验收')
  expect(wrapper.text()).not.toContain('研时额度可用')
  expect(wrapper.text()).not.toContain('799')
})

it.each([
  [409, 40925, '免费 AI 暂不可用'],
  [429, 42925, '今日免费 AI 用量已达上限'],
  [429, 42926, '免费 AI 服务暂时达到用量上限'],
])('免费网关拒绝请求（%i / %i）时说明原因并保留草稿', async (status, code, message) => {
  platformFileCatalog()
  aiPlatform.wallet.mockRejectedValueOnce(
    Object.assign(new Error('隔离钱包未启用'), { status: 409, code: 40920 }),
  )
  aiPlatform.chatStream.mockRejectedValueOnce(
    Object.assign(new Error('服务拒绝请求'), { status, code }),
  )
  await render({ consent: false })
  const draft = wrapper.get('.composer textarea')
  await draft.setValue('待继续的问题')
  await wrapper.get('.send-btn').trigger('click')

  await vi.waitFor(() => expect(wrapper.get('.retry-row').text()).toContain(message))
  expect(draft.element.value).toBe('待继续的问题')
  expect(aiPlatform.quote).not.toHaveBeenCalled()
})

it.each(reviewWidths)('%ipx 断线后重试复用请求键，页面仅保留一次问答', async (width) => {
  window.happyDOM.setViewport({ width, height: 844 })
  isolatedCatalog()
  aiPlatform.chatStream
    .mockImplementationOnce(async (_body, onEvent) => {
      onEvent({
        type: 'status',
        state: 'waiting_first_token',
        message_id: 57,
        run_id: 'wallet-run',
      })
      onEvent({ type: 'delta', text: '半截回答' })
      throw new Error('连接中断')
    })
    .mockImplementationOnce(async (_body, onEvent) => {
      onEvent({ type: 'delta', text: '完整回答' })
      onEvent({
        type: 'done',
        message_id: 57,
        run_id: 'wallet-run',
        receipt: { state: 'succeeded', quote_units: 100, debited_units: 15 },
      })
    })
  await render({ consent: false })
  const draft = wrapper.get('.composer textarea')
  await draft.setValue('断线验收问题')
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  await draft.setValue('我的下一条草稿')
  await vi.waitFor(() => expect(wrapper.find('.retry-row button').exists()).toBe(true))
  await wrapper.get('.retry-row button').trigger('click')
  await vi.waitFor(() => expect(aiPlatform.chatStream).toHaveBeenCalledTimes(2))
  expect(aiPlatform.chatStream.mock.calls[0][0]).toEqual(aiPlatform.chatStream.mock.calls[1][0])
  expect(aiPlatform.quote).toHaveBeenCalledOnce()
  expect(wrapper.findAll('.chat-msg.user')).toHaveLength(1)
  expect(wrapper.findAll('.chat-msg.assistant')).toHaveLength(1)
  expect(wrapper.get('.answer').text()).toBe('完整回答')
  expect(draft.element.value).toBe('我的下一条草稿')
})

it('重新打开正在生成的历史消息可刷新到终态，草稿不变并可读取历史收据', async () => {
  isolatedCatalog()
  const session = { id: 93, title: '隔离钱包历史', scene: 'general' }
  aiApi.conversations.mockResolvedValue([session])
  aiApi.conversation
    .mockResolvedValueOnce({
      ...session,
      messages: [
        {
          id: 18,
          role: 'assistant',
          state: 'waiting_first_token',
          run_id: 'history-run',
          content: '',
        },
      ],
    })
    .mockResolvedValueOnce({
      ...session,
      messages: [
        {
          id: 18,
          role: 'assistant',
          state: 'succeeded',
          run_id: 'history-run',
          content: '已完成的历史回答',
        },
      ],
    })
  aiPlatform.receipt.mockResolvedValue({ state: 'succeeded', debited_units: 12, quote_units: 90 })
  await render({ consent: false })
  await openHistoryItem(session.title)
  const draft = wrapper.get('.composer textarea')
  await draft.setValue('下一问')
  expect(wrapper.get('.send-btn').attributes('disabled')).toBeDefined()
  const refresh = wrapper.findAll('button').find((button) => button.text() === '刷新状态')
  await refresh.trigger('click')
  await flushPromises()
  expect(wrapper.get('.answer').text()).toBe('已完成的历史回答')
  expect(draft.element.value).toBe('下一问')
  await wrapper
    .findAll('button')
    .find((button) => button.text() === '查看用量收据')
    .trigger('click')
  await flushPromises()
  expect(aiPlatform.receipt).toHaveBeenCalledExactlyOnceWith('history-run')
  expect(wrapper.get('[aria-label="用量收据"]').text()).toContain('研时额度消耗 12')
})

it('刷新前未收到结果时保存原请求，重开历史后恢复同一请求与收据', async () => {
  isolatedCatalog()
  const session = { id: 41, title: '断线后恢复', scene: 'general' }
  aiApi.conversations.mockResolvedValue([session])
  aiApi.conversation.mockResolvedValueOnce({ ...session, messages: [] }).mockResolvedValueOnce({
    ...session,
    messages: [
      { id: 6, role: 'user', content: '等待恢复的问题' },
      {
        id: 7,
        role: 'assistant',
        run_id: 'restored-run',
        state: 'succeeded',
        content: '从历史恢复的回答',
      },
    ],
  })
  aiPlatform.chatStream
    .mockRejectedValueOnce(new Error('浏览器断线'))
    .mockImplementationOnce(async (_body, onEvent) => {
      onEvent({ type: 'delta', text: '从历史恢复的回答' })
      onEvent({ type: 'done', message_id: 7, run_id: 'restored-run' })
    })
  aiPlatform.receipt.mockResolvedValue({ state: 'succeeded', quote_units: 100, debited_units: 15 })
  await render({ consent: false })
  await wrapper.get('.composer textarea').setValue('等待恢复的问题')
  await wrapper.get('.send-btn').trigger('click')
  await vi.waitFor(async () =>
    expect((await db.kv.get('ai:pending-wallet:41'))?.value.request.requestId).toBeTruthy(),
  )
  await wrapper.get('.composer textarea').setValue('原会话的下一条草稿')
  wrapper.unmount()
  wrapper = null
  await render({ consent: false })
  await openHistoryItem(session.title)
  const draft = wrapper.get('.composer textarea')
  expect(draft.element.value).toBe('原会话的下一条草稿')
  expect(wrapper.get('.send-btn').attributes('disabled')).toBeDefined()
  await wrapper
    .findAll('button')
    .find((button) => button.text() === '恢复请求')
    .trigger('click')
  await vi.waitFor(() => expect(wrapper.get('.answer').text()).toBe('从历史恢复的回答'))
  expect(aiPlatform.chatStream.mock.calls[0][0]).toEqual(aiPlatform.chatStream.mock.calls[1][0])
  expect(aiPlatform.quote).toHaveBeenCalledOnce()
  expect(wrapper.findAll('.chat-msg.user')).toHaveLength(1)
  expect(wrapper.findAll('.chat-msg.assistant')).toHaveLength(1)
  expect(draft.element.value).toBe('原会话的下一条草稿')
  expect(await db.kv.get('ai:pending-wallet:41')).toBeUndefined()
  await wrapper
    .findAll('button')
    .find((button) => button.text() === '查看用量收据')
    .trigger('click')
  await flushPromises()
  expect(wrapper.get('[aria-label="用量收据"]').text()).toContain('研时额度消耗 15')
})

it.each([
  [402, 40220, '研时额度不足', '新草稿'],
  [404, 40421, '研时额度报价不存在', ''],
  [409, 40923, '研时额度报价已失效', ''],
  [409, 40925, '免费 AI 暂不可用', '新草稿'],
  [429, 42925, '今日免费 AI 用量已达上限', ''],
  [429, 42926, '免费 AI 服务暂时达到用量上限', ''],
])(
  '恢复隔离请求明确被拒绝（%i / %i）时释放会话并保留草稿',
  async (status, code, message, draftText) => {
    isolatedCatalog()
    const session = { id: 41, title: '待恢复的对话', scene: 'general', messages: [] }
    const request = {
      requestId: 'undispatched-request',
      conversationId: session.id,
      quoteId: 'saved-quote',
      content: '原问题',
    }
    aiApi.conversations.mockResolvedValue([session])
    aiApi.conversation.mockResolvedValue(session)
    await db.kv.put({ key: 'ai:pending-wallet:41', value: { request } })
    aiPlatform.chatStream.mockRejectedValueOnce(Object.assign(new Error(message), { status, code }))
    await render({ consent: false })
    await openHistoryItem(session.title)
    const draft = wrapper.get('.composer textarea')
    await draft.setValue(draftText)
    await wrapper
      .findAll('button')
      .find((button) => button.text() === '恢复请求')
      .trigger('click')
    await vi.waitFor(() => expect(draft.element.value).toBe(draftText || request.content))
    await vi.waitFor(() => expect(wrapper.get('.send-btn').attributes('disabled')).toBeUndefined())
    expect(await db.kv.get('ai:pending-wallet:41')).toBeUndefined()
    expect(aiPlatform.chatStream.mock.calls.map(([payload]) => payload)).toEqual([request])
    expect(aiPlatform.quote).not.toHaveBeenCalled()
    expect(mocks.toast).toHaveBeenCalledWith(expect.stringContaining(message))
  },
)

it('恢复隔离请求仍在处理时保留原请求键并禁止重复发送', async () => {
  isolatedCatalog()
  const session = { id: 41, title: '仍在处理的对话', scene: 'general', messages: [] }
  const request = {
    requestId: 'processing-request',
    conversationId: session.id,
    quoteId: 'saved-quote',
    content: '原问题',
  }
  aiApi.conversations.mockResolvedValue([session])
  aiApi.conversation.mockResolvedValue(session)
  await db.kv.put({ key: 'ai:pending-wallet:41', value: { request } })
  aiPlatform.chatStream.mockRejectedValueOnce(
    Object.assign(new Error('该请求正在处理'), { status: 409, code: 40922 }),
  )
  await render({ consent: false })
  await openHistoryItem(session.title)
  await wrapper.get('.composer textarea').setValue('新草稿')
  await wrapper
    .findAll('button')
    .find((button) => button.text() === '恢复请求')
    .trigger('click')
  await vi.waitFor(() => expect(wrapper.text()).toContain('该请求正在处理'))
  expect(await db.kv.get('ai:pending-wallet:41')).toEqual({
    key: 'ai:pending-wallet:41',
    value: { request },
  })
  expect(wrapper.get('.send-btn').attributes('disabled')).toBeDefined()
  expect(aiPlatform.quote).not.toHaveBeenCalled()
})

it.each(reviewWidths)(
  '%ipx 网关拒绝过期或上下文变化的报价后，显式重试保留请求 ID 并换报价',
  async (width) => {
    window.happyDOM.setViewport({ width, height: 844 })
    isolatedCatalog()
    aiPlatform.quote.mockResolvedValueOnce({
      quote_id: 'expired-quote',
      model_id: isolatedModel.id,
    })
    aiPlatform.chatStream
      .mockRejectedValueOnce(Object.assign(new Error('报价已失效'), { status: 409, code: 40923 }))
      .mockImplementationOnce(async (_body, onEvent) => onEvent({ type: 'done', message_id: 82 }))
    await render({ consent: false })
    await wrapper.get('.composer textarea').setValue('报价过期测试')
    await wrapper.get('.send-btn').trigger('click')
    await vi.waitFor(() => expect(wrapper.get('.retry-row').text()).toContain('报价已失效'))
    expect(await db.kv.get('ai:pending-wallet:41')).toBeUndefined()
    await vi.waitFor(() =>
      expect(wrapper.get('.retry-row button').attributes('disabled')).toBeUndefined(),
    )
    await wrapper.get('.retry-row button').trigger('click')
    await vi.waitFor(() => expect(aiPlatform.chatStream).toHaveBeenCalledTimes(2))
    const [first, second] = aiPlatform.chatStream.mock.calls.map(([body]) => body)
    expect(first.quoteId).toBe('expired-quote')
    expect(second.quoteId).toBe('wallet-quote')
    expect(second.requestId).toBe(first.requestId)
    expect(second.conversationId).toBe(first.conversationId)
    expect(aiPlatform.quote).toHaveBeenCalledTimes(2)
  },
)

it.each(reviewWidths)('%ipx 本地识别超过两分钟的报价并在重试时保留请求 ID', async (width) => {
  window.happyDOM.setViewport({ width, height: 844 })
  isolatedCatalog()
  aiPlatform.quote.mockResolvedValueOnce({
    quote_id: 'already-expired',
    model_id: isolatedModel.id,
    expires_at: new Date(Date.now() - 1).toISOString(),
  })
  aiPlatform.chatStream.mockImplementationOnce(async (_body, onEvent) =>
    onEvent({ type: 'done', message_id: 83 }),
  )
  await render({ consent: false })
  await wrapper.get('.composer textarea').setValue('用已经失效的报价')
  await wrapper.get('.send-btn').trigger('click')
  await vi.waitFor(() => expect(wrapper.get('.retry-row').text()).toContain('有效期两分钟'))
  expect(aiPlatform.chatStream).not.toHaveBeenCalled()
  await vi.waitFor(() =>
    expect(wrapper.get('.retry-row button').attributes('disabled')).toBeUndefined(),
  )
  await wrapper.get('.retry-row button').trigger('click')
  await vi.waitFor(() => expect(aiPlatform.chatStream).toHaveBeenCalledOnce())
  const [[firstQuote], [replacementQuote]] = aiPlatform.quote.mock.calls
  expect(replacementQuote.requestId).toBe(firstQuote.requestId)
  expect(aiPlatform.chatStream.mock.calls[0][0]).toMatchObject({
    requestId: firstQuote.requestId,
    quoteId: 'wallet-quote',
  })
})

it.each(reviewWidths)(
  '%ipx 历史恢复确认原报价失效后，重发恢复的草稿仍使用原请求 ID',
  async (width) => {
    window.happyDOM.setViewport({ width, height: 844 })
    isolatedCatalog()
    const session = { id: 94, title: '恢复后报价失效', scene: 'general', messages: [] }
    const request = {
      requestId: 'original-request',
      conversationId: session.id,
      modelId: isolatedModel.id,
      learningRecords: false,
      supportsLearningOptOut: true,
      scene: 'general',
      content: '等待恢复的原问题',
      imageKeys: [],
      useTools: false,
      useSearch: false,
      quoteId: 'stored-expired-quote',
    }
    aiApi.conversations.mockResolvedValue([session])
    aiApi.conversation.mockResolvedValue(session)
    await db.kv.put({ key: 'ai:pending-wallet:94', value: { request } })
    aiPlatform.chatStream
      .mockRejectedValueOnce(Object.assign(new Error('报价已失效'), { status: 409, code: 40923 }))
      .mockImplementationOnce(async (_body, onEvent) => onEvent({ type: 'done', message_id: 84 }))
    await render({ consent: false })
    await openHistoryItem(session.title)
    await wrapper.get('.wallet-recovery button').trigger('click')
    await vi.waitFor(() =>
      expect(wrapper.get('.composer textarea').element.value).toBe(request.content),
    )
    await vi.waitFor(() => expect(wrapper.get('.send-btn').attributes('disabled')).toBeUndefined())
    expect(aiPlatform.quote).not.toHaveBeenCalled()
    await wrapper.get('.send-btn').trigger('click')
    await vi.waitFor(() => expect(aiPlatform.chatStream).toHaveBeenCalledTimes(2))
    expect(aiPlatform.chatStream.mock.calls[1][0]).toMatchObject({
      requestId: request.requestId,
      quoteId: 'wallet-quote',
      content: request.content,
    })
  },
)

it.each(reviewWidths)('%ipx 收据分别呈现研时额度、供应商 Token、成本与已核账单', async (width) => {
  window.happyDOM.setViewport({ width, height: 844 })
  isolatedCatalog()
  aiPlatform.chatStream.mockImplementationOnce(async (_request, onEvent) => {
    onEvent({
      type: 'done',
      message_id: 81,
      receipt: { debited_units: 15, input_tokens: 0, output_tokens: 299 },
    })
  })
  await render({ consent: false })
  await wrapper.get('.composer textarea').setValue('收据测试')
  await wrapper.get('.send-btn').trigger('click')
  await vi.waitFor(() =>
    expect(wrapper.get('[aria-label="用量收据"] > span').text()).toBe('研时额度消耗 15'),
  )
  expect(
    wrapper
      .get('.ai-receipt-details')
      .findAll('div')
      .map((row) => row.text()),
  ).toEqual(['供应商用量：输入 0，输出 299 Token', '供应商成本：未提供', '已核账单：未提供'])
})

it('报价失败时保留草稿，并且不发起生成请求', async () => {
  isolatedCatalog()
  aiPlatform.quote.mockRejectedValueOnce(
    Object.assign(new Error('报价暂时不可用'), { status: 503 }),
  )
  await render({ consent: false })
  const draft = wrapper.get('.composer textarea')
  await draft.setValue('待发送的问题')
  await wrapper.get('.send-btn').trigger('click')
  await vi.waitFor(() => expect(wrapper.get('.retry-row').text()).toContain('报价暂时不可用'))
  await vi.waitFor(() => expect(draft.element.value).toBe('待发送的问题'))
  expect(aiPlatform.chatStream).not.toHaveBeenCalled()
  expect(await db.kv.get('ai:pending-wallet:41')).toBeUndefined()
})

it('获取隔离报价期间停止时恢复草稿，无待恢复记录或出站生成', async () => {
  isolatedCatalog()
  let resolveQuote
  aiPlatform.quote.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        resolveQuote = resolve
      }),
  )
  await render({ consent: false })
  const draft = wrapper.get('.composer textarea')
  await draft.setValue('取消前的问题')
  await wrapper.get('.send-btn').trigger('click')
  await vi.waitFor(() => expect(aiPlatform.quote).toHaveBeenCalledOnce())
  await wrapper.get('.send-btn.stop').trigger('click')
  resolveQuote({ quote_id: 'wallet-quote', model_id: isolatedModel.id })
  await vi.waitFor(() => expect(draft.element.value).toBe('取消前的问题'))
  expect(aiPlatform.chatStream).not.toHaveBeenCalled()
  expect(await db.kv.get('ai:pending-wallet:41')).toBeUndefined()
})

it.each(
  reviewWidths.flatMap((width) => [
    [width, { state: 'succeeded' }],
    [width, { state: 'truncated' }],
    [width, { truncated: true }],
  ]),
)('%ipx 历史已有同一钱包请求的终态 %j 时清理待恢复记录', async (width, terminal) => {
  window.happyDOM.setViewport({ width, height: 844 })
  isolatedCatalog()
  const session = { id: 88, title: '已经结算的会话', scene: 'general' }
  aiApi.conversations.mockResolvedValue([session])
  aiApi.conversation.mockResolvedValue({
    ...session,
    messages: [
      { id: 9, role: 'assistant', ...terminal, run_id: 'confirmed-run', content: '已结算的回答' },
    ],
  })
  await db.kv.put({
    key: 'ai:pending-wallet:88',
    value: {
      request: { requestId: 'confirmed-request', conversationId: 88 },
      runId: 'confirmed-run',
    },
  })
  await render({ consent: false })
  await openHistoryItem(session.title)
  await vi.waitFor(async () => expect(await db.kv.get('ai:pending-wallet:88')).toBeUndefined())
  expect(wrapper.text()).not.toContain('恢复请求')
  if (terminal.truncated || terminal.state === 'truncated')
    expect(wrapper.get('.retry-row').text()).toContain('继续回答')
  expect(aiPlatform.chatStream).not.toHaveBeenCalled()
})

it('长问不静默截断：8k中文完整发出，超过8192个字符时保留草稿、不调用模型', async () => {
  await render()
  const editor = wrapper.get('.composer textarea')
  const oversize = '研'.repeat(8193)
  await editor.setValue(oversize)
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(editor.element.value).toBe(oversize)
  expect(aiApi.chatStream).not.toHaveBeenCalled()
  const question = '研'.repeat(7999) + '😀'
  await editor.setValue(question)
  aiApi.chatStream.mockResolvedValueOnce(undefined)
  await wrapper.get('.send-btn').trigger('click')
  await flushPromises()
  expect(aiApi.chatStream.mock.calls[0][0].content).toBe(question)
})

it('文本附件仍在读取时回车不发送残缺问题，读取完成后仅一次提交来源文本', async () => {
  isolatedCatalog()
  await render({ consent: false })
  const draft = wrapper.get('.composer textarea')
  await draft.setValue('请根据记录作答')
  const file = new File(['合成观测值：23'], 'sample.txt')
  let complete
  Object.defineProperty(file, 'text', {
    value: () =>
      new Promise((resolve) => {
        complete = resolve
      }),
  })
  const picker = wrapper.get('input[accept=".txt,.md,.csv"]')
  Object.defineProperty(picker.element, 'files', { configurable: true, value: [file] })
  await picker.trigger('change')
  expect(wrapper.get('.send-btn').attributes('disabled')).toBeDefined()
  await draft.trigger('keydown', { key: 'Enter' })
  await flushPromises()
  expect(aiPlatform.chatStream).not.toHaveBeenCalled()
  expect(aiPlatform.quote).not.toHaveBeenCalled()
  expect(draft.element.value).toBe('请根据记录作答')
  complete('合成观测值：23')
  await flushPromises()
  const expected = '请根据记录作答\n\n文件：sample.txt\n合成观测值：23'
  expect(draft.element.value).toBe(expected)
  aiPlatform.chatStream.mockImplementationOnce(async (body, onEvent) => {
    onEvent({
      type: 'delta',
      text: body.content.includes('合成观测值：23') ? 'sample.txt：23' : '无资料',
    })
    onEvent({ type: 'done' })
  })
  await draft.trigger('keydown', { key: 'Enter' })
  await flushPromises()
  expect(aiPlatform.quote).toHaveBeenCalledTimes(1)
  expect(aiPlatform.quote.mock.calls[0][0].content).toBe(expected)
  await vi.waitFor(() => expect(aiPlatform.chatStream).toHaveBeenCalledTimes(1))
  expect(aiPlatform.chatStream.mock.calls[0][0].content).toBe(expected)
  expect(wrapper.get('.answer').text()).toContain('sample.txt：23')
  expect(attachmentApi.uploadImage).not.toHaveBeenCalled()
})

it('本地文字读取失败不报价、不上传，保留草稿并说明文件未附上', async () => {
  isolatedCatalog()
  await render({ consent: false })
  const draft = wrapper.get('.composer textarea')
  await draft.setValue('原草稿')
  const file = new File(['fixture'], 'local.md')
  Object.defineProperty(file, 'text', {
    value: async () => {
      throw new Error('synthetic local read')
    },
  })
  await selectFiles('input[accept=".txt,.md,.csv"]', [file])
  expect(draft.element.value).toBe('原草稿')
  expect(mocks.toast).toHaveBeenCalledWith(expect.stringContaining('未附入正文'))
  expect(aiPlatform.quote).not.toHaveBeenCalled()
  expect(aiPlatform.chatStream).not.toHaveBeenCalled()
  expect(aiPlatform.documentChat).not.toHaveBeenCalled()
})

it('专心阅读是可逆的视图状态，保留草稿且不跨对话继承', async () => {
  const sessions = [
    { id: 70, title: '合成阅读甲' },
    { id: 71, title: '合成阅读乙' },
  ]
  aiApi.conversations.mockResolvedValue(sessions)
  aiApi.conversation.mockImplementation(async (id) => ({
    ...sessions.find((item) => item.id === id),
    messages: [{ id: id + 20, role: 'assistant', content: '合成阅读正文' }],
  }))
  await render()
  await openHistoryItem('合成阅读甲')
  await wrapper.get('.composer textarea').setValue('未发的草稿')
  const toggle = wrapper.get('.reading-toggle')
  await toggle.trigger('click')
  expect(toggle.attributes('aria-pressed')).toBe('true')
  expect(wrapper.get('.composer textarea').element.value).toBe('未发的草稿')
  await toggle.trigger('click')
  expect(toggle.attributes('aria-pressed')).toBe('false')
  await toggle.trigger('click')
  await openHistoryItem('合成阅读乙')
  expect(wrapper.get('.reading-toggle').attributes('aria-pressed')).toBe('false')
  expect(aiApi.chatStream).not.toHaveBeenCalled()
})

it.each(['interrupted', 'mismatch', 'rejected'])(
  '停止时区分本机接收与同一次服务端回执：%s',
  async (kind) => {
    isolatedCatalog()
    aiPlatform.chatStream.mockImplementationOnce(async (_body, onEvent, { signal }) => {
      onEvent({ type: 'status', message_id: 72, run_id: 'synthetic-run' })
      onEvent({ type: 'delta', text: '保留合成部分回复' })
      await new Promise((resolve) => signal.addEventListener('abort', resolve, { once: true }))
    })
    if (kind === 'rejected') aiPlatform.cancel.mockRejectedValueOnce(new Error('离线'))
    else
      aiPlatform.cancel.mockResolvedValueOnce({
        state: 'interrupted',
        run_id: kind === 'mismatch' ? 'different-run' : 'synthetic-run',
        message_id: 72,
      })
    await render({ consent: false })
    await wrapper.get('.composer textarea').setValue('请回答合成问题')
    await wrapper.get('.send-btn').trigger('click')
    await vi.waitFor(() => expect(wrapper.get('.answer').text()).toBe('保留合成部分回复▍'))
    await wrapper.get('.send-btn.stop').trigger('click')
    await vi.waitFor(() => {
      const label = kind === 'interrupted' ? '服务端已记录中断' : '服务端状态未确认'
      expect(wrapper.get('.retry-row').text()).toContain(label)
      expect(wrapper.get('.wallet-recovery').text()).toContain(label)
    })
    expect(wrapper.get('.answer').text()).toBe('保留合成部分回复')
    expect(aiPlatform.chatStream).toHaveBeenCalledTimes(1)
  },
)

it.each(['matching', 'wrong run', 'wrong conversation'])(
  'live task preview reads the saved reply only: %s',
  async (mode) => {
    const run = 'saved-run'
    aiApi.chatStream.mockImplementationOnce(async (_body, cb) => {
      cb({ type: 'delta', text: '建议\n```yanshi_tasks\n{}\n```' })
      cb({
        type: 'done',
        message_id: 701,
        conversation_id: 41,
        run_id: run,
        receipt: { state: 'succeeded', run_id: run },
      })
    })
    aiApi.conversation.mockResolvedValue({
      id: mode === 'wrong conversation' ? 99 : 41,
      messages: [
        {
          id: 701,
          role: 'assistant',
          state: 'succeeded',
          run_id: mode === 'wrong run' ? 'different' : run,
          suggested_tasks: [{ title: '只读服务端建议', estimated_min: 10 }],
          task_source: 'code_block',
          task_import: { state: 'not_imported' },
        },
      ],
    })
    await render()
    await wrapper.get('.composer textarea').setValue('为我提议计划')
    await wrapper.get('.send-btn').trigger('click')
    await flushPromises()
    await wrapper
      .findAll('button')
      .find((x) => x.text() === '预览已保存的任务草稿')
      .trigger('click')
    await flushPromises()
    expect(wrapper.find('.import-task-editor').exists()).toBe(mode === 'matching')
    if (mode === 'matching')
      expect(wrapper.get('.import-task-editor input[maxlength="200"]').element.value).toBe(
        '只读服务端建议',
      )
    expect(aiApi.importTasks).not.toHaveBeenCalled()
    expect(aiApi.chatStream).toHaveBeenCalledTimes(1)
  },
)

it('连续附入 Markdown 和 CSV 后，报价和发送都保留首行代码缩进', async () => {
  isolatedCatalog()
  await render({ consent: false })
  const editor = wrapper.get('.composer textarea')
  await editor.setValue('比较记录')
  for (const [name, text] of [
    ['algebra.md', '    y = 2x'],
    ['steps.csv', 'A,3'],
  ]) {
    await selectFiles('input[accept=".txt,.md,.csv"]', [new File([text], name)])
  }
  const expected = '比较记录\n\n文件：algebra.md\n    y = 2x\n\n文件：steps.csv\nA,3'
  expect(editor.element.value).toBe(expected)
  await wrapper.get('.send-btn').trigger('click')
  await vi.waitFor(() => expect(aiPlatform.chatStream).toHaveBeenCalledTimes(1))
  expect(aiPlatform.quote.mock.calls[0][0].content).toBe(expected)
  expect(aiPlatform.chatStream.mock.calls[0][0].content).toBe(expected)
})

it('报价及首段前只报告等待，收到回答片段才报告正在输出', async () => {
  isolatedCatalog()
  let acceptQuote, finishStream
  aiPlatform.quote.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        acceptQuote = resolve
      }),
  )
  aiPlatform.chatStream.mockImplementationOnce(async (_body, emit) => {
    emit({ type: 'delta', text: '合成答案首段' })
    await new Promise((resolve) => {
      finishStream = resolve
    })
    emit({ type: 'done' })
  })
  await render({ consent: false })
  await wrapper.get('.composer textarea').setValue('合成问题')
  await wrapper.get('.send-btn').trigger('click')
  await vi.waitFor(() => expect(acceptQuote).toBeTypeOf('function'))
  expect(aiPlatform.chatStream).not.toHaveBeenCalled()
  expect(wrapper.get('.thinking-row').text()).toContain('正在等待回答')
  expect(wrapper.get('.composer-state').text()).toBe('等待回答')
  acceptQuote({ quote_id: 'fixture', model_id: isolatedModel.id })
  await vi.waitFor(() => expect(wrapper.get('.thinking-row').text()).toContain('正在输出回答'))
  finishStream()
  await vi.waitFor(() => expect(wrapper.find('.thinking-row').exists()).toBe(false))
})

it('报价确证历史未带入时先返回补充，保留已附入的文本且不派发或二次报价', async () => {
  isolatedCatalog()
  await render({ consent: false })
  const draft = wrapper.get('.composer textarea')
  await draft.setValue('请参考资料')
  const file = new File(['  合成练习'], 'sample.md')
  Object.defineProperty(file, 'text', { value: async () => '  合成练习' })
  await selectFiles('input[accept=".txt,.md,.csv"]', [file])
  const expected = '请参考资料\n\n文件：sample.md\n  合成练习'
  expect(draft.element.value).toBe(expected)
  aiPlatform.quote.mockResolvedValueOnce({
    quote_id: 'coverage-only',
    model_id: isolatedModel.id,
    history_coverage: { included_turns: 0, omitted_by: 'byte_limit' },
  })
  mocks.askConfirm.mockResolvedValueOnce(false)
  await wrapper.get('.send-btn').trigger('click')
  await vi.waitFor(() => expect(draft.element.value).toBe(expected))
  expect(mocks.askConfirm).toHaveBeenCalledWith(expect.stringContaining('本次未带入之前的问答'), {
    confirmLabel: '继续发送',
    cancelLabel: '返回补充',
  })
  expect(aiPlatform.quote).toHaveBeenCalledTimes(1)
  expect(aiPlatform.chatStream).not.toHaveBeenCalled()
})

it.each(['succeeded', 'interrupted', 'streaming'])(
  '钱包历史以服务端状态而非本地停止标记显示同一请求：%s',
  async (state) => {
    isolatedCatalog()
    const session = { id: 191, title: '核对停止后的历史' }
    aiApi.conversations.mockResolvedValue([session])
    aiApi.conversation.mockResolvedValue({
      ...session,
      messages: [
        {
          role: 'assistant',
          id: 192,
          state,
          run_id: 'synthetic-wallet-run',
          content: '服务端已保存的文字',
        },
      ],
    })
    await render({ consent: false })
    await db.kv.put({ key: 'ai:stopped:191', value: [192] })
    await openHistoryItem(session.title)
    expect(wrapper.get('.answer').text()).toBe('服务端已保存的文字')
    if (state === 'succeeded') expect(wrapper.find('.retry-row').exists()).toBe(false)
    else
      expect(wrapper.get('.retry-state-title').text()).toBe(
        state === 'interrupted' ? '回复中断，可重试' : '已停止接收，服务端状态未确认',
      )
    expect(aiPlatform.chatStream).not.toHaveBeenCalled()
    expect(aiPlatform.quote).not.toHaveBeenCalled()
  },
)

const pendingOutcome = {
  execution_status: 'completed',
  delivery_evidence: 'server_sent_partial',
  billing_status: 'not_debited',
  usage_verification: 'pending',
}

it('已生成但用量待核：实时收据不诱导重试，也不回填已发送的问题', async () => {
  isolatedCatalog()
  aiPlatform.chatStream.mockImplementationOnce(async (_body, onEvent) => {
    onEvent({ type: 'delta', text: '完整回答' })
    onEvent({
      type: 'error',
      state: 'failed',
      message_id: 41,
      run_id: 'pending',
      receipt: {
        ...pendingOutcome,
        delivery_evidence: 'server_sent_complete',
        run_id: 'pending',
        state: 'failed',
        reason: 'usage_unverified',
        debited_units: 0,
      },
    })
  })
  await render({ consent: false })
  const draft = wrapper.get('.composer textarea')
  await draft.setValue('检验用量')
  await wrapper.get('.send-btn').trigger('click')
  await vi.waitFor(() => expect(wrapper.find('.receipt-card').exists()).toBe(true))
  await flushPromises()
  expect(wrapper.get('.receipt-card').text()).toContain('用量待核')
  expect(wrapper.text()).toContain('本次未扣研时额度')
  expect(wrapper.find('.retry-row-actions').exists()).toBe(false)
  expect(wrapper.find('.answer.err').exists()).toBe(false)
  expect(draft.element.value).toBe('')
  expect(aiPlatform.chatStream).toHaveBeenCalledOnce()
})

it.each([
  ['completed', 'usage_unverified', '回答已生成，用量待核', false],
  ['completed', 'model_unverified', '无法核实实际应答模型', false],
  ['incomplete', 'provider_incomplete', '回复中断，可重试', true],
  [null, null, '回复中断，可重试', true],
])('钱包历史按执行证据区分待核和断流：%s/%s', async (execution, reason, label, retry) => {
  isolatedCatalog()
  const session = { id: 93, title: '钱包历史', scene: 'general' }
  aiApi.conversations.mockResolvedValue([session])
  aiApi.conversation.mockResolvedValue({
    ...session,
    messages: [
      { id: 17, role: 'user', content: '本机测试' },
      {
        id: 18,
        role: 'assistant',
        state: 'failed',
        failed: true,
        run_id: 'history-run',
        content: '测试回答',
        terminal_reason: reason,
        stream_outcome: execution ? { ...pendingOutcome, execution_status: execution } : undefined,
      },
    ],
  })
  await render({ consent: false })
  await openHistoryItem(session.title)
  expect(wrapper.text()).toContain(label)
  expect(wrapper.find('.retry-row-actions').exists()).toBe(retry)
  expect(wrapper.find('.answer.err').exists()).toBe(retry)
  expect(aiPlatform.chatStream).not.toHaveBeenCalled()
  expect(aiPlatform.receipt).not.toHaveBeenCalled()
})
