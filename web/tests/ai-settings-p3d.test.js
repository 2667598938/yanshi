// @vitest-environment happy-dom
// P3-d：配置页四步（选服务商 → 填 Key → 自动拉取模型列表 → 保存），模型名从列表选。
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
    key: vi.fn(),
    usage: vi.fn(),
    models: vi.fn(),
    deleteKey: vi.fn(),
    saveKey: vi.fn(),
    preferences: vi.fn(),
  },
}))

function setupBase() {
  aiApi.enabled.mockResolvedValue({ access: true })
  aiApi.key.mockResolvedValue({ configured: false })
  aiApi.usage.mockResolvedValue({ context_turns: 10 })
}

function pickProvider(wrapper, label) {
  const btn = wrapper.findAll('.provider-pill').find((b) => b.text().includes(label))
  expect(btn.exists(), `找不到服务商 ${label}`).toBe(true)
  return btn.trigger('click')
}

it('四步走通：选 Claude → 填 Key 自动拉取列表 → 从列表选模型 → 保存，工具自动标不支持', async () => {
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
  expect(wrapper.text()).toContain('填 Key')
  expect(wrapper.text()).toContain('选模型')
  expect(wrapper.text()).toContain('保存')

  await pickProvider(wrapper, 'Claude')
  await flushPromises()
  expect(wrapper.text()).toContain('暂不支持工具调用')

  const keyInput = wrapper.find('input[type="password"]')
  await keyInput.setValue('sk-ant-test-key-12345678')
  await flushPromises()
  // 填 Key 后自动拉取模型列表，不用再点“拉取列表”
  expect(aiApi.models).toHaveBeenCalled()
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

  expect(wrapper.findAll('.model-chip')).toHaveLength(0)
  expect(wrapper.text()).toContain('手动填写模型名')
  const modelInput = wrapper.get('.model-row input')
  expect(modelInput.element.disabled).toBe(false)
  await modelInput.setValue('gemini-2.5-flash')
  expect(wrapper.get('.model-row input').element.value).toBe('gemini-2.5-flash')
  wrapper.unmount()
})

it('内置服务商地址自动填好且默认不让改，自定义服务商才自填地址', async () => {
  setupBase()
  const wrapper = mount(AiSettingsView)
  await flushPromises()
  const baseInput = wrapper.get('.form-card > input')
  expect(baseInput.element.value).toBe('https://api.deepseek.com/v1')
  expect(baseInput.element.disabled).toBe(true)
  expect(wrapper.text()).toContain('自动')
  await pickProvider(wrapper, '自定义')
  await flushPromises()
  const customBase = wrapper.get('.form-card > input')
  expect(customBase.element.disabled).toBe(false)
  expect(wrapper.text()).toContain('OpenAI 兼容')
  wrapper.unmount()
})

it('新服务商都在列表里：Gemini、Qwen、豆包', async () => {
  setupBase()
  const wrapper = mount(AiSettingsView)
  await flushPromises()
  const labels = wrapper.findAll('.provider-pill').map((b) => b.text())
  expect(labels).toEqual(expect.arrayContaining(['Gemini', '豆包']))
  expect(labels.some((t) => t.includes('Qwen'))).toBe(true)
  wrapper.unmount()
})
