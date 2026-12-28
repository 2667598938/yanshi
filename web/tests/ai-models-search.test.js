// @vitest-environment happy-dom
// v3 重做：模型目录收在“修改服务地址与模型”高级设置里；只填 Key 即可保存，
// 服务地址与默认模型自动配置。
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import AiSettingsView from '../src/features/ai/pages/AiSettingsView.vue'
import { aiApi } from '../src/api'

vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn(), back: vi.fn() }) }))
vi.mock('../src/features/account/stores/auth', () => ({ useAuthStore: () => ({ isVip: true }) }))
const askConfirm = vi.hoisted(() => vi.fn())
vi.mock('../src/shared/composables/useConfirm', () => ({ askConfirm }))
const toast = vi.hoisted(() => vi.fn())
vi.mock('../src/shared/composables/useToast', () => ({ useToast: () => ({ toast }) }))
vi.mock('../src/api', () => ({
  aiApi: {
    enabled: vi.fn(),
    key: vi.fn(),
    usage: vi.fn(),
    models: vi.fn(),
    deleteKey: vi.fn(),
    saveKey: vi.fn(),
  },
}))

async function expandAdvanced(wrapper) {
  const toggle = wrapper.findAll('button').find((b) => b.text().includes('修改服务地址与模型'))
  expect(toggle.exists()).toBe(true)
  await toggle.trigger('click')
  await flushPromises()
}

it('模型目录可展示第13项以后并支持搜索，手填模型 ID 保留', async () => {
  aiApi.enabled.mockResolvedValue({ access: true })
  aiApi.key.mockResolvedValue({
    configured: true,
    key_mask: 'sk-***1234',
    provider: 'deepseek',
    base_url: 'https://api.deepseek.com/v1',
    model: 'model-01',
  })
  aiApi.usage.mockResolvedValue({ context_turns: 10 })
  aiApi.models.mockResolvedValue({
    models: Array.from({ length: 20 }, (_, i) => `model-${String(i + 1).padStart(2, '0')}`),
    details: [],
    fallback: false,
  })
  const wrapper = mount(AiSettingsView)
  await flushPromises()
  await expandAdvanced(wrapper)
  const fetchButton = wrapper.findAll('button').find((b) => b.text().includes('拉取列表'))
  await fetchButton.trigger('click')
  await flushPromises()

  expect(wrapper.findAll('.model-chip')).toHaveLength(20)
  expect(wrapper.text()).toContain('20 / 20')
  const search = wrapper.find('.model-filter input')
  await search.setValue('model-19')
  expect(wrapper.findAll('.model-chip')).toHaveLength(1)
  expect(wrapper.find('.model-chip').text()).toContain('model-19')
  expect(wrapper.find('.model-row input').exists()).toBe(true)
  wrapper.unmount()
})

it('只修改模型时可复用已保存Key，无需重新输入明文', async () => {
  aiApi.enabled.mockResolvedValue({ access: true })
  aiApi.key.mockResolvedValue({
    configured: true,
    provider: 'deepseek',
    base_url: 'https://api.deepseek.com/v1',
    model: 'model-a',
  })
  aiApi.usage.mockResolvedValue({ context_turns: 10 })
  aiApi.saveKey.mockResolvedValue({
    configured: true,
    provider: 'deepseek',
    base_url: 'https://api.deepseek.com/v1',
    model: 'model-b',
  })
  const wrapper = mount(AiSettingsView)
  await flushPromises()
  await expandAdvanced(wrapper)
  await wrapper.get('.model-row input').setValue('model-b')
  await wrapper
    .findAll('button')
    .find((b) => b.text().includes('保存设置'))
    .trigger('click')
  await flushPromises()
  expect(aiApi.saveKey).toHaveBeenCalledWith(expect.objectContaining({ model: 'model-b' }))
  expect(aiApi.saveKey.mock.calls.at(-1)[0].api_key).toBeUndefined()
  wrapper.unmount()
})

it('读取已保存配置失败时展示持久重试，不能把故障显示成空白新配置', async () => {
  aiApi.enabled.mockResolvedValue({ access: true })
  aiApi.key.mockRejectedValueOnce(new Error('网络暂时不可用'))
  const wrapper = mount(AiSettingsView)
  await flushPromises()
  expect(wrapper.text()).toContain('重新读取')
  expect(wrapper.find('.form-card').exists()).toBe(false)
  wrapper.unmount()
})

it('用量接口失败仍显示保存的服务商和模型', async () => {
  aiApi.enabled.mockResolvedValue({ access: true })
  aiApi.key.mockResolvedValue({
    configured: true,
    provider: 'custom',
    base_url: 'https://gateway.example/v1',
    model: 'my-model',
    key_mask: 'sk-***1234',
  })
  aiApi.usage.mockRejectedValueOnce(new Error('usage unavailable'))
  const wrapper = mount(AiSettingsView)
  await flushPromises()
  expect(wrapper.text()).toContain('custom')
  await expandAdvanced(wrapper)
  expect(wrapper.get('.model-row input').element.value).toBe('my-model')
  expect(wrapper.findAll('.advanced input')[0].element.value).toBe('https://gateway.example/v1')
  wrapper.unmount()
})

it('删除Key会清空模型目录，迟到的拉取结果不能重新填回', async () => {
  aiApi.enabled.mockResolvedValue({ access: true })
  aiApi.key.mockResolvedValue({
    configured: true,
    provider: 'deepseek',
    base_url: 'https://api.deepseek.com/v1',
    model: 'saved-model',
  })
  aiApi.usage.mockResolvedValue({ context_turns: 10 })
  aiApi.deleteKey.mockResolvedValue({ configured: false })
  let finish
  aiApi.models.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        finish = resolve
      }),
  )
  askConfirm.mockResolvedValue(true)
  const wrapper = mount(AiSettingsView)
  await flushPromises()
  await expandAdvanced(wrapper)
  await wrapper
    .findAll('button')
    .find((b) => b.text().includes('拉取列表'))
    .trigger('click')
  await wrapper
    .findAll('button')
    .find((b) => b.text().includes('删除 Key'))
    .trigger('click')
  await flushPromises()
  finish({ models: ['old-key-only-model'] })
  await flushPromises()
  expect(wrapper.findAll('.model-chip')).toHaveLength(0)
  // 删除后模型回到该服务商的自动默认模型，不留旧值。
  expect(wrapper.get('.model-row input').element.value).toBe('deepseek-chat')
  wrapper.unmount()
})

async function mountSavedCatalogSettings() {
  aiApi.enabled.mockResolvedValue({ access: true })
  aiApi.key.mockResolvedValue({
    configured: true,
    provider: 'deepseek',
    base_url: 'https://api.deepseek.com/v1',
    model: 'saved-model',
  })
  aiApi.usage.mockResolvedValue({ context_turns: 10 })
  const wrapper = mount(AiSettingsView)
  await flushPromises()
  await expandAdvanced(wrapper)
  return wrapper
}

it.each(['服务商', '服务地址', 'Key'])(
  '修改%s后，旧目录请求失败不能覆盖新目录或显示旧错误',
  async (setting) => {
    let rejectOldRequest
    aiApi.models.mockImplementationOnce(
      () =>
        new Promise((resolve, reject) => {
          rejectOldRequest = reject
        }),
    )
    aiApi.models.mockResolvedValueOnce({ models: ['current-model'], fallback: false })
    const wrapper = await mountSavedCatalogSettings()
    try {
      await wrapper
        .findAll('button')
        .find((b) => b.text().includes('拉取列表'))
        .trigger('click')
      expect(aiApi.models).toHaveBeenCalledTimes(1)

      if (setting === '服务商') {
        await wrapper
          .findAll('.provider-card')
          .find((b) => b.text().includes('通义千问'))
          .trigger('click')
        await expandAdvanced(wrapper)
      } else if (setting === '服务地址') {
        await wrapper.get('.advanced > input').setValue('https://catalog.example.invalid/v1')
      }
      // 合成Key只传给mock API，不发送任何外部请求。
      await wrapper.get('input[type="password"]').setValue('synthetic-new-key')
      await flushPromises()
      expect(aiApi.models).toHaveBeenCalledTimes(2)
      await wrapper.get('.model-chip').trigger('click')
      expect(wrapper.get('.model-row input').element.value).toBe('current-model')
      toast.mockClear()

      rejectOldRequest(new Error('旧目录请求失败'))
      await flushPromises()

      expect(wrapper.findAll('.model-chip')).toHaveLength(1)
      expect(wrapper.get('.model-chip').text()).toContain('current-model')
      expect(wrapper.get('.model-row input').element.value).toBe('current-model')
      expect(wrapper.get('.model-row input').element.disabled).toBe(true)
      expect(wrapper.text()).not.toContain('模型列表拉取失败')
      expect(toast).not.toHaveBeenCalled()
    } finally {
      wrapper.unmount()
    }
  },
)

it('当前目录请求失败保留真实提示，并允许手填模型', async () => {
  aiApi.models.mockRejectedValueOnce(new Error('当前目录暂时不可用'))
  const wrapper = await mountSavedCatalogSettings()
  try {
    await wrapper
      .findAll('button')
      .find((b) => b.text().includes('拉取列表'))
      .trigger('click')
    await flushPromises()

    expect(toast).toHaveBeenCalledWith('当前目录暂时不可用')
    expect(wrapper.text()).toContain('模型列表拉取失败，可手动填写模型名')
    expect(wrapper.get('.model-row input').element.disabled).toBe(false)
    await wrapper.get('.model-row input').setValue('manually-entered-model')
    expect(wrapper.get('.model-row input').element.value).toBe('manually-entered-model')
  } finally {
    wrapper.unmount()
  }
})

it.each(['服务商', '服务地址', 'Key'])(
  '修改%s后，旧请求失败不能结束新目录加载',
  async (setting) => {
    let rejectOldRequest, finishCurrentRequest
    aiApi.models.mockImplementationOnce(
      () =>
        new Promise((resolve, reject) => {
          rejectOldRequest = reject
        }),
    )
    aiApi.models.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finishCurrentRequest = resolve
        }),
    )
    const wrapper = await mountSavedCatalogSettings()
    try {
      await wrapper.get('.model-row button').trigger('click')
      if (setting === '服务商') {
        await wrapper
          .findAll('.provider-card')
          .find((b) => b.text().includes('通义千问'))
          .trigger('click')
        await expandAdvanced(wrapper)
      } else if (setting === '服务地址') {
        await wrapper.get('.advanced > input').setValue('https://catalog.example.invalid/v1')
      }
      await wrapper.get('input[type="password"]').setValue('synthetic-new-key')
      await flushPromises()
      expect(aiApi.models).toHaveBeenCalledTimes(2)
      toast.mockClear()
      rejectOldRequest(new Error('旧目录请求失败'))
      await flushPromises()
      expect(toast).not.toHaveBeenCalled()
      expect(wrapper.text()).not.toContain('模型列表拉取失败')
      expect(wrapper.get('.model-row button').text()).toContain('拉取中')
      expect(wrapper.get('.model-row button').element.disabled).toBe(true)

      finishCurrentRequest({ models: ['current-model'], fallback: false })
      await flushPromises()
      expect(wrapper.get('.model-row button').element.disabled).toBe(false)
      expect(wrapper.get('.model-chip').text()).toContain('current-model')
      expect(wrapper.get('.model-row input').element.disabled).toBe(true)
    } finally {
      wrapper.unmount()
    }
  },
)
