// @vitest-environment happy-dom
// P3-d（v3 重做）：配置页三步（选服务商卡片 → 只填 Key → 保存即用），
// 服务地址与默认模型按服务商自动配置好，默认收在“修改服务地址与模型”里。
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import AiSettingsView from '../src/views/AiSettingsView.vue'
import { aiApi } from '../src/api'

vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn(), back: vi.fn() }) }))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ isVip: true }) }))
const askConfirm = vi.hoisted(() => vi.fn())
vi.mock('../src/composables/useConfirm', () => ({ askConfirm }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
vi.mock('../src/api', () => ({
  aiApi: {
    enabled: vi.fn(),
    providers: vi.fn(),
    key: vi.fn(),
    usage: vi.fn(),
    models: vi.fn(),
    deleteKey: vi.fn(),
    saveKey: vi.fn(),
    preferences: vi.fn(),
  },
}))

const providerCatalog = {
  default_provider: 'deepseek',
  providers: [
    { id: 'deepseek', label: 'DeepSeek', base_url: 'https://api.deepseek.com/v1', default_model: 'deepseek-chat', supports_tools: true },
    { id: 'gemini', label: 'Gemini', base_url: 'https://generativelanguage.googleapis.com/v1beta/openai', default_model: 'gemini-2.5-flash', supports_tools: true, supports_images: true },
    { id: 'claude', label: 'Claude', base_url: 'https://api.anthropic.com', default_model: 'claude-sonnet-4-5', supports_tools: false, supports_images: true, note: '仅对话可用，暂不支持工具调用' },
    { id: 'custom', label: '自定义', base_url: '', default_model: '', supports_tools: true, supports_images: true, note: '请填写 OpenAI 兼容的服务地址与模型' },
  ],
}

function setupBase() {
  aiApi.providers.mockResolvedValue(providerCatalog)
  aiApi.enabled.mockResolvedValue({ access: true })
  aiApi.key.mockResolvedValue({ configured: false })
  aiApi.usage.mockResolvedValue({ context_turns: 10 })
}

function pickProvider(wrapper, label) {
  const btn = wrapper.findAll('.provider-card').find((b) => b.text().includes(label))
  expect(btn.exists(), `找不到服务商 ${label}`).toBe(true)
  return btn.trigger('click')
}

async function expandAdvanced(wrapper) {
  const toggle = wrapper.findAll('button').find((b) => b.text().includes('修改服务地址与模型'))
  expect(toggle.exists()).toBe(true)
  await toggle.trigger('click')
  await flushPromises()
}

it('三步走通：选 Claude 卡片 → 只填 Key 自动拉取列表 → 展开选模型 → 保存，工具自动标不支持', async () => {
  setupBase()
  aiApi.models.mockResolvedValue({
    models: ['claude-sonnet-4-5', 'claude-haiku-4-5'],
    details: [{ id: 'claude-sonnet-4-5', supports_images: true }],
    fallback: false,
  })
  aiApi.saveKey.mockResolvedValue({
    configured: true, provider: 'claude', model: 'claude-sonnet-4-5',
  })
  const wrapper = mount(AiSettingsView)
  await flushPromises()

  expect(wrapper.text()).toContain('选服务商')
  expect(wrapper.text()).toContain('只填 Key')
  expect(wrapper.text()).toContain('保存即用')
  expect(wrapper.text()).not.toContain('选模型')

  await pickProvider(wrapper, 'Claude')
  await flushPromises()
  expect(wrapper.text()).toContain('暂不支持工具调用')
  // 服务地址与默认模型已自动配置好，不用填。
  expect(wrapper.text()).toContain('已自动配置')
  expect(wrapper.text()).toContain('https://api.anthropic.com')
  expect(wrapper.text()).toContain('claude-sonnet-4-5')

  const keyInput = wrapper.find('input[type="password"]')
  await keyInput.setValue('sk-ant-test-key-12345678')
  await flushPromises()
  // 填 Key 后自动拉取模型列表，不用再点“拉取列表”
  expect(aiApi.models).toHaveBeenCalled()

  await expandAdvanced(wrapper)
  expect(wrapper.findAll('.model-chip')).toHaveLength(2)
  // 列表拉取成功后模型名从列表选，不再手填
  expect(wrapper.get('.model-row input').element.disabled).toBe(true)
  await wrapper.findAll('.model-chip')[1].trigger('click')
  await flushPromises()

  await wrapper.findAll('button').find((b) => b.text().includes('保存设置')).trigger('click')
  await flushPromises()
  expect(aiApi.saveKey).toHaveBeenCalledWith(expect.objectContaining({
    provider: 'claude',
    model: 'claude-haiku-4-5',
    supports_tools: false,
    api_key: 'sk-ant-test-key-12345678',
  }))
  wrapper.unmount()
})

it('列表拉取失败时才允许手填模型名，并明确提示', async () => {
  setupBase()
  aiApi.models.mockResolvedValue({
    models: [], details: [], fallback: true,
    error: { code: 'AI_KEY_INVALID', message: 'API密钥无效，或该账号无权读取模型列表，可手动填写模型ID' },
  })
  const wrapper = mount(AiSettingsView)
  await flushPromises()
  await pickProvider(wrapper, 'Gemini')
  const keyInput = wrapper.find('input[type="password"]')
  await keyInput.setValue('bad-key-12345678')
  await flushPromises()

  await expandAdvanced(wrapper)
  expect(wrapper.findAll('.model-chip')).toHaveLength(0)
  expect(wrapper.text()).toContain('手动填写模型名')
  const modelInput = wrapper.get('.model-row input')
  expect(modelInput.element.disabled).toBe(false)
  await modelInput.setValue('gemini-2.5-flash')
  expect(wrapper.get('.model-row input').element.value).toBe('gemini-2.5-flash')
  wrapper.unmount()
})

it('服务地址与默认模型自动配置好：默认收起只读展示，展开后才能改；自定义服务商才自填地址', async () => {
  setupBase()
  const wrapper = mount(AiSettingsView)
  await flushPromises()
  // 默认不展开：自动配置区只读展示地址与模型，没有可改的输入框。
  expect(wrapper.text()).toContain('已自动配置')
  expect(wrapper.text()).toContain('https://api.deepseek.com/v1')
  expect(wrapper.text()).toContain('deepseek-chat')
  expect(wrapper.find('.advanced').exists()).toBe(false)
  await expandAdvanced(wrapper)
  const baseInput = wrapper.findAll('.advanced input')[0]
  expect(baseInput.element.value).toBe('https://api.deepseek.com/v1')
  await pickProvider(wrapper, '自定义')
  await flushPromises()
  // 自定义没有默认值：选中即自动展开，地址可填。
  expect(wrapper.find('.advanced').exists()).toBe(true)
  const customBase = wrapper.findAll('.advanced input')[0]
  expect(customBase.element.value).toBe('')
  expect(customBase.element.disabled).toBe(false)
  expect(wrapper.text()).toContain('OpenAI 兼容')
  // 自定义端点不再写死能力：图片与工具默认开启，用户仍可手动关闭。
  const capabilityBoxes = wrapper.findAll('input[type="checkbox"]')
  expect(capabilityBoxes).toHaveLength(2)
  expect(capabilityBoxes[0].element.checked).toBe(true)
  expect(capabilityBoxes[1].element.checked).toBe(true)
  wrapper.unmount()
})

it('按服务端目录渲染卡片并选中服务端指定的默认服务商', async () => {
  setupBase()
  const catalog = {
    default_provider: 'test-gateway',
    providers: [
      { id: 'test-gateway', label: '测试网关', base_url: 'https://gateway.example/v1', default_model: 'gateway-chat', supports_tools: true, supports_images: false, note: '网关说明' },
      ...providerCatalog.providers,
    ],
  }
  aiApi.providers.mockResolvedValueOnce(catalog)
  const wrapper = mount(AiSettingsView)
  await flushPromises()

  expect(wrapper.findAll('.provider-name').map((label) => label.text()))
    .toEqual(catalog.providers.map((provider) => provider.label))
  expect(wrapper.get('.provider-card.on').text()).toContain('测试网关')
  expect(wrapper.text()).toContain('https://gateway.example/v1')
  expect(wrapper.text()).toContain('gateway-chat')
  expect(wrapper.text()).toContain('网关说明')
  wrapper.unmount()
})

it('目录失败可以重试，并保留历史配置的地址、模型和能力', async () => {
  setupBase()
  aiApi.key.mockResolvedValue({
    configured: true, provider: 'legacy', base_url: 'https://legacy.example/v1',
    model: 'legacy-model', key_mask: 'sk-***1234', supports_images: true, supports_tools: false,
  })
  aiApi.providers.mockRejectedValueOnce(new Error('网络暂时不可用'))
  const wrapper = mount(AiSettingsView)
  await flushPromises()

  expect(wrapper.get('[role="alert"]').text()).toContain('网络暂时不可用')
  expect(wrapper.text()).toContain('sk-***1234')
  await expandAdvanced(wrapper)
  expect(wrapper.get('.model-row input').element.value).toBe('legacy-model')
  expect(wrapper.findAll('.advanced input')[0].element.value).toBe('https://legacy.example/v1')
  expect(wrapper.findAll('input[type="checkbox"]').map((input) => input.element.checked)).toEqual([true, false])

  await wrapper.findAll('button').find((button) => button.text() === '重试读取服务商').trigger('click')
  await flushPromises()
  expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  expect(wrapper.findAll('.provider-card')).toHaveLength(providerCatalog.providers.length)
  expect(wrapper.get('.model-row input').element.value).toBe('legacy-model')
  wrapper.unmount()
})
