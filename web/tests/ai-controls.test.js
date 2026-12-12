// @vitest-environment happy-dom
import { readFileSync } from 'node:fs'
import { afterEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import AiModelPicker from '../src/components/ai/AiModelPicker.vue'
import AiAttachmentMenu from '../src/components/ai/AiAttachmentMenu.vue'
import AiMessageState from '../src/components/ai/AiMessageState.vue'

const controlsCSS = readFileSync('src/assets/styles/ai-controls.css', 'utf8')
let styleEl
let hostEl

afterEach(() => {
  styleEl?.remove()
  hostEl?.remove()
  styleEl = null
  hostEl = null
  window.happyDOM?.setViewport?.({ width: 1024, height: 768 })
})

describe('AiModelPicker', () => {
  const sampleModels = [
    {
      id: 'm-1',
      name: 'Yanshi Pro',
      verified_capabilities: ['text', 'vision', 'tools', 'reasoning'],
      description: '综合答疑与识图分析',
      available: true,
    },
    {
      id: 'm-2',
      name: 'Yanshi Fast',
      verified_capabilities: ['text'],
      available: true,
    },
    {
      id: 'm-3',
      name: 'Yanshi Locked',
      capabilities: ['text', 'vision'],
      available: false,
      unavailable_reason: '未获得使用授权',
    },
  ]

  it('只用明确的验证字段标注能力；仅声明或没有验证信息时不暗示可用', async () => {
    const models = [
      {
        id: 'mixed',
        name: '混合',
        capabilities: ['text', 'vision', 'tools'],
        verified_capabilities: ['text'],
      },
      {
        id: 'checked',
        name: '已验',
        capabilities: ['text', 'vision', 'tools'],
        verified_capabilities: ['text', 'vision', 'tools'],
      },
      { id: 'legacy', name: '旧数据', capabilities: ['vision', 'tools'] },
    ]
    const wrapper = mount(AiModelPicker, {
      props: { models, modelValue: 'mixed', autoOption: false },
    })
    expect(wrapper.get('.ai-ctrl-trigger').text()).not.toContain('视觉')
    await wrapper.get('.ai-ctrl-trigger').trigger('click')
    const [mixed, verified, legacy] = wrapper.findAll('[role="option"]')
    expect(mixed.text()).not.toMatch(/图片理解|学习工具/)
    expect(verified.text()).toContain('图片理解')
    expect(verified.text()).toContain('学习工具')
    expect(legacy.text()).toContain('能力待核验')
    expect(legacy.text()).not.toMatch(/图片理解|学习工具/)
  })

  it('展示当前模型、自动选择、真实能力与清晰选中态', async () => {
    const wrapper = mount(AiModelPicker, {
      props: {
        models: sampleModels,
        modelValue: 'auto',
        defaultModelId: 'm-1',
      },
    })

    const trigger = wrapper.get('.ai-ctrl-trigger')
    expect(trigger.text()).toContain('自动选择')
    expect(trigger.text()).toContain('Yanshi Pro')
    expect(trigger.attributes('aria-expanded')).toBe('false')

    await trigger.trigger('click')
    expect(trigger.attributes('aria-expanded')).toBe('true')

    const options = wrapper.findAll('[role="option"]')
    expect(options).toHaveLength(4)
    expect(options[0].classes()).toContain('is-selected')
    expect(options[0].attributes('aria-selected')).toBe('true')

    const proOption = options[1]
    expect(proOption.text()).toContain('Yanshi Pro')
    expect(proOption.text()).toContain('文本对话')
    expect(proOption.text()).toContain('图片理解')
    expect(proOption.text()).toContain('学习工具')
    expect(proOption.text()).toContain('深度推理')

    const fastOption = options[2]
    expect(fastOption.text()).toContain('文本对话')
    expect(fastOption.text()).not.toContain('图片理解')

    await proOption.trigger('click')
    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual(['m-1'])
    expect(wrapper.emitted('select')?.[0]?.[0]).toMatchObject({ id: 'm-1', auto: false })
  })

  it('不可用模型展示原因并禁止选中，空列表不引导普通用户填写 Key', async () => {
    const wrapper = mount(AiModelPicker, {
      props: {
        models: sampleModels,
        modelValue: 'm-1',
        defaultModelId: 'm-1',
      },
    })

    await wrapper.get('.ai-ctrl-trigger').trigger('click')
    const options = wrapper.findAll('[role="option"]')
    const locked = options[3]
    expect(locked.classes()).toContain('is-unavailable')
    expect(locked.attributes('aria-disabled')).toBe('true')
    expect(locked.text()).toContain('未获得使用授权')

    await locked.trigger('click')
    expect(wrapper.emitted('update:modelValue')).toBeUndefined()

    await wrapper.setProps({ models: [], autoOption: false })
    expect(wrapper.text()).toContain('请联系管理员')
    expect(wrapper.text()).not.toContain('API Key')
    expect(wrapper.text()).not.toContain('Base URL')
  })

  it('按 Escape 关闭弹窗并更新展开状态', async () => {
    const wrapper = mount(AiModelPicker, {
      props: { models: sampleModels, modelValue: 'auto' },
    })

    await wrapper.get('.ai-ctrl-trigger').trigger('click')
    expect(wrapper.find('[role="listbox"]').exists()).toBe(true)

    await wrapper.get('.ai-model-picker').trigger('keydown', { key: 'Escape' })
    expect(wrapper.find('[role="listbox"]').exists()).toBe(false)
    expect(wrapper.get('.ai-ctrl-trigger').attributes('aria-expanded')).toBe('false')
  })

  it('打开附件菜单时自动互斥关闭模型菜单，避免弹窗重叠', async () => {
    const picker = mount(AiModelPicker, { props: { models: sampleModels, modelValue: 'auto' } })
    const attach = mount(AiAttachmentMenu, { props: { capabilities: { album: true } } })
    await picker.get('.ai-ctrl-trigger').trigger('click')
    expect(picker.find('[role="listbox"]').exists()).toBe(true)
    await attach.get('.ai-ctrl-icon-trigger').trigger('click')
    expect(attach.find('[role="menu"]').exists()).toBe(true)
    expect(picker.find('[role="listbox"]').exists()).toBe(false)
  })
})

describe('AiAttachmentMenu', () => {
  it('仅渲染真正可用的能力项，不展示未开放入口', async () => {
    const wrapper = mount(AiAttachmentMenu, {
      props: {
        capabilities: {
          camera: false,
          album: true,
          file: false,
          voice: false,
          search: true,
        },
        searchActive: true,
      },
    })

    await wrapper.get('.ai-ctrl-icon-trigger').trigger('click')
    const items = wrapper.findAll('[role="menuitem"]')
    expect(items.map((el) => el.attributes('data-capability'))).toEqual(['album', 'search'])
    expect(wrapper.text()).toContain('相册')
    expect(wrapper.text()).toContain('联网搜索')
    expect(wrapper.text()).toContain('已开启')
    expect(wrapper.text()).not.toContain('拍照')
    expect(wrapper.text()).not.toContain('文件')
    expect(wrapper.text()).not.toContain('语音')

    await items[1].trigger('click')
    expect(wrapper.emitted('toggle-search')).toHaveLength(1)
    expect(wrapper.find('[role="menu"]').exists()).toBe(true)

    await items[0].trigger('click')
    expect(wrapper.emitted('pick-album')).toHaveLength(1)
    expect(wrapper.find('[role="menu"]').exists()).toBe(false)
  })

  it('全部五项可用时完整展示并遵守附件数量上限', async () => {
    const wrapper = mount(AiAttachmentMenu, {
      props: {
        capabilities: {
          camera: true,
          album: true,
          file: true,
          voice: true,
          search: true,
        },
        attachmentCount: 4,
        maxAttachments: 4,
      },
    })

    await wrapper.get('.ai-ctrl-icon-trigger').trigger('click')
    const items = wrapper.findAll('[role="menuitem"]')
    expect(items).toHaveLength(5)
    expect(wrapper.get('[data-capability="camera"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-capability="album"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-capability="file"]').attributes('disabled')).toBeUndefined()
  })

  it('没有任何可用能力时不渲染空按钮', () => {
    const wrapper = mount(AiAttachmentMenu, {
      props: {
        capabilities: { camera: false, album: false, file: false, voice: false, search: false },
      },
    })
    expect(wrapper.find('.ai-attachment-menu').exists()).toBe(false)
  })
})

describe('AiMessageState', () => {
  it('完整支持等待首字、生成中、已完成、已截断、已停止、失败与继续回答', async () => {
    const wrapper = mount(AiMessageState, {
      props: { state: 'waiting', allowStop: true },
    })
    expect(wrapper.text()).toContain('等待首字')
    await wrapper.get('.ai-msg-state-btn').trigger('click')
    expect(wrapper.emitted('stop')).toHaveLength(1)

    await wrapper.setProps({ state: 'streaming', allowStop: false })
    expect(wrapper.text()).toContain('生成中')
    expect(wrapper.find('.ai-msg-state-pulse').exists()).toBe(true)

    await wrapper.setProps({
      state: 'completed',
      modelName: 'Yanshi Pro',
      tokenCount: 512,
      latencyMs: 1400,
    })
    expect(wrapper.text()).toContain('已完成')
    expect(wrapper.text()).toContain('Yanshi Pro')
    expect(wrapper.text()).toContain('512 tokens')
    expect(wrapper.text()).toContain('1.4s')

    await wrapper.setProps({ state: 'truncated' })
    expect(wrapper.text()).toContain('已截断')
    const continueBtn = wrapper.get('.ai-msg-state-btn.is-primary')
    expect(continueBtn.text()).toContain('继续回答')
    await continueBtn.trigger('click')
    expect(wrapper.emitted('continue')).toHaveLength(1)

    await wrapper.setProps({ state: 'stopped' })
    expect(wrapper.text()).toContain('已停止')
    await wrapper.get('.ai-msg-state-btn.is-primary').trigger('click')
    expect(wrapper.emitted('continue')).toHaveLength(2)

    await wrapper.setProps({ state: 'failed', detail: '上游超时' })
    expect(wrapper.attributes('role')).toBe('alert')
    expect(wrapper.text()).toContain('失败')
    expect(wrapper.text()).toContain('上游超时')
    await wrapper.get('.ai-msg-state-btn').trigger('click')
    expect(wrapper.emitted('retry')).toHaveLength(1)
  })
})

describe('ai-controls.css 响应式与双主题', () => {
  it('390px 宽度下浮层采用固定贴边布局且附件网格转为单列，避免横向溢出', () => {
    window.happyDOM.settings.disableComputedStyleRendering = false
    window.happyDOM.setViewport({ width: 390, height: 844 })
    styleEl = document.createElement('style')
    styleEl.textContent = controlsCSS
    document.head.append(styleEl)

    hostEl = document.createElement('div')
    hostEl.className = 'ai-wrap neural theme-light'
    hostEl.innerHTML =
      '<div class="ai-ctrl-root"><div class="ai-ctrl-popover"><div class="ai-attach-grid"></div></div></div>'
    document.body.append(hostEl)

    const popoverStyle = getComputedStyle(hostEl.querySelector('.ai-ctrl-popover'))
    expect(popoverStyle.position).toBe('fixed')
    expect(popoverStyle.left).toBe('12px')
    expect(popoverStyle.right).toBe('12px')

    const gridStyle = getComputedStyle(hostEl.querySelector('.ai-attach-grid'))
    expect(gridStyle.display).toBe('flex')
    expect(gridStyle.flexDirection).toBe('column')
  })
})
