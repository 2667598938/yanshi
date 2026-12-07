// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import AdminAIView from '../src/views/AdminAIView.vue'
import { confirmOk } from '../src/composables/useConfirm'

const base = '/api/v1/admin/ai'
const envelope = (data) => ({ ok: true, status: 200, json: async () => ({ code: 0, data }) })
const denied = (message, status) => ({ ok: false, status, json: async () => ({ code: status, message }) })
const item = { id: 'conn', name: '服务商 A', protocol: 'openai_compatible', base_url: 'https://api.example.com/v1', enabled: true, key_configured: true }
const draft = { id: 'model-uuid', connection_id: item.id, provider_model_id: 'example-model', name: '问答模型', status: 'draft', access: 'restricted', capabilities: ['text', 'vision'], verified_capabilities: [] }
const observation = {
  id: 41, model_id: draft.id, capability: 'text', status: 'success', usage_quality: 'reported', input_tokens: 12,
  output_tokens: 7, provider_request_id: 'trace-safe', latency_ms: 150, cost_minor: null, currency: null,
  created_at: '2026-12-07T06:00:00Z',
}
const overview = { connections: 1, models: 1, routing: { default_model_id: null, fallback_model_id: null }, billing_ready: false }
let wrapper

function button(label) {
  const match = wrapper.findAll('button').find((node) => node.text() === label)
  expect(match, label).toBeDefined()
  return match
}
async function click(label) {
  await button(label).trigger('click')
  await flushPromises()
}
async function submit() {
  await wrapper.get('dialog form').trigger('submit')
  await flushPromises()
}
async function render(handler) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const fetch = vi.fn(async (url, options) => handler(url, options.method, options.body && JSON.parse(options.body)))
  vi.stubGlobal('fetch', fetch)
  wrapper = mount(AdminAIView, { global: { plugins: [pinia] }, attachTo: document.body })
  await flushPromises()
  return fetch
}

beforeEach(() => {
  vi.spyOn(HTMLDialogElement.prototype, 'showModal').mockImplementation(function () { this.open = true })
})
afterEach(() => {
  wrapper?.unmount()
  vi.unstubAllGlobals()
})

describe('AI 管理合同', () => {
  it('按 API 合同保存密钥、发现模型、探测后发布并显示用量', async () => {
    let connectionSaved = false
    let model = null
    let probed = false
    const fetch = await render((url, method, body) => {
      const [path] = url.split('?')
      switch (method + ' ' + path) {
        case 'GET ' + base + '/overview': return envelope(overview)
        case 'GET ' + base + '/connections': return envelope({ items: connectionSaved ? [item] : [] })
        case 'POST ' + base + '/connections':
          expect(body).toEqual({ name: item.name, protocol: item.protocol, base_url: item.base_url, enabled: true, api_key: 'example-secret' })
          connectionSaved = true
          return envelope({ ...item, api_key: 'example-secret' })
        case 'POST ' + base + '/connections/conn/discover':
          expect(body).toBeUndefined()
          model = draft
          return envelope({ items: [model] })
        case 'GET ' + base + '/models': return envelope({ items: model ? [model] : [] })
        case 'POST ' + base + '/models/model-uuid/probe':
          expect(body).toEqual({ capability: 'text' })
          probed = true
          model = { ...model, verified_capabilities: ['text'] }
          return envelope(observation)
        case 'PATCH ' + base + '/models/model-uuid':
          expect(body).toEqual({ status: 'published' })
          expect(probed).toBe(true)
          model = { ...model, ...body }
          return envelope(model)
        case 'GET ' + base + '/usage':
        case 'GET ' + base + '/logs': return envelope({ items: probed ? [observation] : [], next_before_id: null })
        default: throw new Error('Unexpected API request ' + method + ' ' + url)
      }
    })

    await click('渠道与密钥')
    await click('添加服务商')
    const dialog = wrapper.get('dialog')
    await dialog.get('input:not([type])').setValue(item.name)
    await dialog.get('input[type=url]').setValue(item.base_url)
    await dialog.get('input[type=password]').setValue('example-secret')
    await submit()
    expect(wrapper.text()).toContain('已配置 · ••••••••')
    expect(wrapper.html()).not.toContain('example-secret')
    await click('编辑')
    expect(wrapper.get('input[type=password]').element.value).toBe('')
    await click('取消')
    await click('发现模型')
    await click('前往模型与发布')
    expect(button('发布').element.disabled).toBe(true)
    await click('探测')
    await click('开始探测')
    expect(wrapper.get('dialog').text()).toContain('探测结果 成功')
    await wrapper.get('dialog .ai-dialog-actions button').trigger('click')
    await click('发布')
    expect(model.status).toBe('draft')
    confirmOk()
    await flushPromises()
    expect(wrapper.text()).toContain('已发布')
    await click('用量与日志')
    expect(wrapper.get('tbody').text()).toContain('待核')
    expect(wrapper.get('tbody').text()).toContain('12 / 7')
    await click('请求日志')
    await click('详情')
    expect(wrapper.get('dialog').text()).toContain('trace-safe')
    expect(fetch).toHaveBeenCalledWith(base + '/logs?limit=25', expect.objectContaining({ method: 'GET' }))
  })

  it('保留真实游标并按模型从第一页查询', async () => {
    const fetch = await render((url) => {
      const { pathname, searchParams } = new URL(url, 'https://yanshi.example')
      if (pathname === base + '/overview') return envelope(overview)
      if (pathname === base + '/connections') return envelope({ items: [item] })
      if (pathname === base + '/models') return envelope({ items: [draft] })
      if (pathname === base + '/usage') {
        return envelope(searchParams.has('before_id')
          ? { items: [{ ...observation, id: 39, status: 'truncated' }], next_before_id: null }
          : { items: [observation], next_before_id: observation.id })
      }
      throw new Error('Unexpected API request ' + url)
    })
    await click('用量与日志')
    await click('下一页')
    expect(wrapper.text()).toContain('已截断')
    expect(fetch).toHaveBeenCalledWith(base + '/usage?limit=25&before_id=41', expect.objectContaining({ method: 'GET' }))
    await click('上一页')
    await wrapper.get('.ai-filters select').setValue(draft.id)
    await flushPromises()
    expect(fetch).toHaveBeenCalledWith(base + '/usage?model_id=model-uuid&limit=25', expect.objectContaining({ method: 'GET' }))
  })

  it('网关未部署时显示失败状态', async () => {
    await render(() => denied('Not found', 404))
    expect(wrapper.get('[role=alert]').text()).toContain('接口暂不可用')
    expect(wrapper.text()).not.toContain('可访问')
    await click('渠道与密钥')
    expect(wrapper.get('[role=alert]').text()).toContain('接口暂不可用')
    expect(wrapper.text()).not.toContain('尚未配置服务商')
  })
})
