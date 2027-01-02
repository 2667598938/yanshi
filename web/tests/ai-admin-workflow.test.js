// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import AdminAIView from '../src/views/AdminAIView.vue'
import { useAuthStore } from '../src/stores/auth'
import { confirmOk } from '../src/composables/useConfirm'

const base = '/api/v1/admin/ai'
const envelope = (data) => ({ ok: true, status: 200, json: async () => ({ code: 0, data }) })
const denied = (message, status, detail) => ({
  ok: false,
  status,
  json: async () => ({ code: status, message, detail }),
})
const item = {
  id: 'conn',
  name: '服务商 A',
  protocol: 'openai_compatible',
  base_url: 'https://api.example.com/v1',
  enabled: true,
  key_configured: true,
}
const draft = {
  id: 'model-uuid',
  connection_id: item.id,
  provider_model_id: 'example-model',
  name: '问答模型',
  status: 'draft',
  access: 'restricted',
  capabilities: ['text', 'vision'],
  verified_capabilities: [],
}
const observation = {
  id: 41,
  model_id: draft.id,
  capability: 'text',
  status: 'succeeded',
  usage_quality: 'reported',
  input_tokens: 12,
  output_tokens: 7,
  provider_request_id: 'trace-safe',
  requested_model: draft.provider_model_id,
  served_model: 'other-model',
  model_matches: false,
  latency_ms: 150,
  cost_minor: null,
  currency: 'CNY',
  estimated_cost_minor: 1,
  reserved_cost_minor: 3,
  reserved_currency: 'CNY',
  usage_details: { cached_input_tokens: 0, reasoning_tokens: 2 },
  created_at: '2026-12-07T06:00:00Z',
}
const supplierRates = { currency: 'CNY', input_minor_per_million: 0, output_minor_per_million: 2 }
const probeBudget = {
  enabled: true,
  attempts: 0,
  daily_limit: 5,
  daily_budget_minor: 20,
  reserved_minor: 0,
  currency: 'CNY',
  estimate_exceeded: false,
  max_concurrency: 2,
}
const overview = {
  connections: 1,
  models: 1,
  billing_ready: false,
  routing: { default_model_id: null, fallback_model_id: null },
  probe_budget: probeBudget,
}
const freeUsage = {
  day: '2026-12-07',
  requests: 0,
  known_tokens: 0,
  held_tokens: 0,
  awaiting_statement: 0,
  held_minor: null,
  currency: null,
  matched_statement_minor: null,
  statement_exceeded: false,
  warning: null,
}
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
  const fetch = vi.fn(async (url, options) =>
    handler(url, options.method, options.body && JSON.parse(options.body)),
  )
  vi.stubGlobal('fetch', fetch)
  wrapper = mount(AdminAIView, { global: { plugins: [pinia] }, attachTo: document.body })
  await flushPromises()
  return fetch
}

beforeEach(() => {
  localStorage.clear()
  vi.stubGlobal('navigator', { locks: { request: async (_, fn) => fn() } })
  vi.spyOn(HTMLDialogElement.prototype, 'showModal').mockImplementation(function () {
    this.open = true
  })
})
afterEach(() => {
  wrapper?.unmount()
  vi.unstubAllGlobals()
})

describe('AI 管理合同', () => {
  it('额度扣减供应商预算复用预算编辑并保持独立接口和用户范围', async () => {
    const policy = { currency: 'USD', daily_minor: 8, warning_percent: 80, paused: false }
    const path = base + '/supplier-budgets/policies/platform/default'
    const fetch = await render((url, method, body) => {
      if (url === base + '/overview') return envelope(overview)
      if (url === path) return envelope(method === 'PUT' ? body : policy)
      if (url === base + '/supplier-budgets/usage/platform/default')
        return envelope({
          ...freeUsage,
          currency: 'USD',
          held_minor: 4,
          matched_statement_minor: 0,
          unverified_requests: 0,
        })
      return envelope({ items: [] })
    })
    await click('供应商支出预算')
    expect(wrapper.text()).toContain('首次保存即启用')
    expect(wrapper.findAll('option').map((option) => option.text())).not.toContain('用户默认额度')
    await wrapper.get('form.ai-filters').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[aria-label="供应商支出"]').text()).toContain('未结成本预留')
    expect(wrapper.get('[aria-label="供应商支出"]').text()).not.toContain('Token')
    await wrapper.get('form.ai-form').trigger('submit')
    await flushPromises()
    expect(fetch.mock.calls.some(([url, opts]) => url === path && opts.method === 'PUT')).toBe(true)
    expect(fetch.mock.calls.some(([url]) => url.includes('/free-ai/'))).toBe(false)
    expect(wrapper.text()).toContain('供应商支出策略已保存')
  })

  it('概览显示固定费率与未配置支出上限并可转到模型价目', async () => {
    await render((url) =>
      url === base + '/overview'
        ? envelope({
            ...overview,
            wallet_configuration: {
              wallet_enabled: true,
              billing_mode: 'credits',
              supplier_limits_configured: false,
              models_with_gaps: [
                {
                  model_id: draft.id,
                  name: draft.name,
                  issues: ['fixed_credit_fallback', 'supplier_budget_not_configured'],
                },
              ],
            },
          })
        : envelope({ items: [] }),
    )
    const configuration = wrapper.get('[aria-label="钱包配置检查"]')
    expect(configuration.text()).toContain('未发布用户价目，沿用固定费率')
    expect(configuration.text()).toContain('额度扣减模式尚无供应商支出上限')
    await click('核对模型价目')
    expect(wrapper.text()).toContain('模型与发布')
  })

  it('编辑单用户 Token 时保留每日调用次数并显示余量', async () => {
    const path = base + '/free-ai/policies/users/17'
    const fetch = await render((url, method, body) => {
      if (url === base + '/overview') return envelope(overview)
      if (url === path && method === 'GET')
        return envelope({ daily_tokens: 300, daily_requests: 5, paused: false })
      if (url === base + '/free-ai/usage/users/17') {
        return envelope({ ...freeUsage, known_tokens: 180, held_tokens: 70, active_requests: 2 })
      }
      if (url === path && method === 'PUT') {
        expect(body).toEqual({ daily_tokens: 900, daily_requests: 5, paused: false })
        return envelope(body)
      }
      throw new Error('Unexpected request: ' + url)
    })
    await click('免费额度与预算')
    const load = wrapper.get('form')
    await load.get('select').setValue('users')
    await load.get('input').setValue('17')
    await load.trigger('submit')
    await flushPromises()
    const edit = wrapper.findAll('form')[1]
    expect(edit.text()).toContain('每日调用次数')
    expect(wrapper.get('[aria-label="免费用量"]').text()).toContain('剩余调用次数3')
    expect(wrapper.get('[aria-label="免费用量"]').text()).toContain('已使用或预留至少 80%')
    await edit.get('input[type="number"]').setValue('900')
    await edit.trigger('submit')
    await flushPromises()
    expect(fetch.mock.calls.filter(([url]) => url === path)).toHaveLength(2)
    expect(wrapper.get('[aria-label="免费用量"]').text()).not.toContain('已使用或预留至少 80%')
  })

  it('独立设置全局默认用户额度，保存时不查询虚构用户的用量', async () => {
    const path = base + '/free-ai/policies/users/default'
    const fetch = await render((url, method, body) => {
      if (url === base + '/overview') return envelope(overview)
      if (url === path && method === 'GET') return envelope(null)
      if (url === path && method === 'PUT') {
        expect(body).toEqual({ daily_tokens: 300, daily_requests: 5, paused: false })
        return envelope(body)
      }
      throw new Error('Unexpected request: ' + url)
    })
    await click('免费额度与预算')
    const load = wrapper.get('form')
    await load.get('select').setValue('user-default')
    expect(load.find('input').exists()).toBe(false)
    await load.trigger('submit')
    await flushPromises()
    const edit = wrapper.findAll('form')[1]
    const [tokens, requests] = edit.findAll('input[type="number"]')
    await tokens.setValue('300')
    await requests.setValue('5')
    await edit.trigger('submit')
    await flushPromises()
    expect(fetch.mock.calls.filter(([url]) => url === path)).toHaveLength(2)
    expect(wrapper.find('[aria-label="免费用量"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('免费 AI 策略已保存')
  })

  it('在后台独立保存平台免费 AI 预算', async () => {
    const path = base + '/free-ai/policies/platform/default'
    const budget = { currency: 'CNY', daily_minor: 150, warning_percent: 80, paused: true }
    const fetch = await render((url, method, body) => {
      if (url === base + '/overview') return envelope(overview)
      if (url === base + '/free-ai/usage/platform/default') return envelope(freeUsage)
      if (url === path && method === 'GET') return envelope(null)
      if (url === path && method === 'PUT') {
        expect(body).toEqual(budget)
        return envelope(budget)
      }
      throw new Error('Unexpected request: ' + url)
    })
    await click('免费额度与预算')
    await wrapper.findAll('form')[0].trigger('submit')
    await flushPromises()
    const edit = wrapper.findAll('form')[1]
    await edit.get('input[type="text"], input[pattern]').setValue('CNY')
    const [daily, threshold] = edit.findAll('input[type="number"]')
    await daily.setValue('150')
    await threshold.setValue('80')
    await edit.get('input[type="checkbox"]').setValue(true)
    await edit.trigger('submit')
    await flushPromises()
    expect(fetch.mock.calls.filter(([url]) => url === path)).toHaveLength(2)
    expect(wrapper.text()).toContain('免费 AI 策略已保存')
  })

  it('按模型保存单次成本上限并拒绝无效值', async () => {
    const path = base + '/free-ai/policies/models/model-uuid'
    const budget = {
      currency: 'CNY',
      daily_minor: 150,
      warning_percent: 80,
      paused: false,
      max_request_minor: 15,
    }
    const fetch = await render((url, method, body) => {
      if (url === base + '/overview') return envelope(overview)
      if (url === path && method === 'GET') return envelope({ ...budget, max_request_minor: 10 })
      if (url === base + '/free-ai/usage/models/model-uuid') return envelope(freeUsage)
      if (url === path && method === 'PUT') {
        expect(body).toEqual(budget)
        return envelope(body)
      }
      throw new Error('Unexpected request: ' + url)
    })
    await click('免费额度与预算')
    const load = wrapper.get('form')
    await load.get('select').setValue('models')
    await load.get('input').setValue('model-uuid')
    await load.trigger('submit')
    await flushPromises()
    const edit = wrapper.findAll('form')[1]
    const ceiling = edit.get('[name="max_request_minor"]')
    expect(ceiling.element.value).toBe('10')
    await ceiling.setValue('0')
    await edit.trigger('submit')
    await flushPromises()
    expect(wrapper.text()).toContain('模型单次成本上限须为')
    expect(fetch.mock.calls.filter(([, options]) => options.method === 'PUT')).toHaveLength(0)
    await ceiling.setValue('15')
    await edit.trigger('submit')
    await flushPromises()
    expect(fetch.mock.calls.filter(([, options]) => options.method === 'PUT')).toHaveLength(1)
    expect(ceiling.element.value).toBe('15')
  })

  it('按网关预警展示预算，并在刷新后显示匹配金额、剩余预留和暂停', async () => {
    let snapshot = {
      ...freeUsage,
      day: '2026-12-07',
      currency: 'CNY',
      held_minor: 80,
      awaiting_statement: 1,
      warning: true,
    }
    await render((url) => {
      if (url === base + '/overview') return envelope(overview)
      if (url === base + '/free-ai/policies/platform/default') {
        return envelope({ currency: 'CNY', daily_minor: 100, warning_percent: 80, paused: false })
      }
      if (url === base + '/free-ai/usage/platform/default') return envelope(snapshot)
      throw new Error('Unexpected request: ' + url)
    })
    await click('免费额度与预算')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    const usage = wrapper.get('[aria-label="免费用量"]')
    expect(usage.text()).toContain('已达到预算预警阈值')
    expect(usage.text()).toContain('已匹配实际金额待核')
    expect(usage.text()).toContain('未结成本预留CNY 80')
    snapshot = {
      ...snapshot,
      held_minor: 0,
      matched_statement_minor: 0,
      awaiting_statement: 0,
      statement_exceeded: true,
      warning: false,
    }
    await click('刷新用量')
    expect(usage.text()).not.toContain('已达到预算预警阈值')
    expect(usage.text()).toContain('已匹配实际金额CNY 0')
    expect(usage.text()).toContain('未结成本预留CNY 0')
    expect(usage.text()).toContain('当前 UTC 日后续免费调用已暂停')
    await click('刷新用量')
    expect(usage.text()).toContain('当前 UTC 日后续免费调用已暂停')
  })

  it('管理员单独保存并确认发布研时 Token 价目', async () => {
    const rates = {
      input_units_per_million: 100000,
      output_units_per_million: 300000,
      max_output: 256,
    }
    const version = 'draft-version'
    const path = base + '/models/model-uuid/user-credit-pricing'
    const fetch = await render((url, method, body) => {
      if (url === base + '/overview') return envelope(overview)
      if (url === base + '/connections') return envelope({ items: [item] })
      if (url === base + '/models')
        return envelope({ items: [{ ...draft, user_credit_pricing: null }] })
      if (url === path + '/draft' && method === 'PUT') {
        expect(body).toEqual(rates)
        return envelope({ draft: { ...rates, version } })
      }
      if (url === path + '/publish' && method === 'POST') {
        expect(body).toEqual({ version })
        return envelope({ draft: null, published: { ...rates, version } })
      }
      throw new Error('Unexpected request: ' + url)
    })
    await click('模型与发布')
    await click('研时 Token 价目')
    expect(button('发布价目').attributes('disabled')).toBeDefined()
    const inputs = wrapper.findAll('dialog input[type="number"]')
    for (const [index, value] of Object.values(rates).entries())
      await inputs[index].setValue(String(value))
    await submit()
    expect(button('发布价目').attributes('disabled')).toBeDefined()
    await wrapper.get('dialog input[type="checkbox"]').setValue(true)
    await click('发布价目')
    expect(fetch.mock.calls.filter(([url]) => url === path + '/publish')).toHaveLength(1)
    expect(wrapper.find('dialog').exists()).toBe(false)
  })

  it('按 API 合同保存密钥、发现模型、探测后发布并显示用量', async () => {
    let connectionSaved = false
    let model = null
    let probed = false
    const fetch = await render((url, method, body) => {
      const [path] = url.split('?')
      switch (method + ' ' + path) {
        case 'GET ' + base + '/overview':
          return envelope(overview)
        case 'GET ' + base + '/connections':
          return envelope({ items: connectionSaved ? [item] : [] })
        case 'POST ' + base + '/connections':
          expect(body).toEqual({
            name: item.name,
            protocol: item.protocol,
            base_url: item.base_url,
            enabled: true,
            api_key: 'example-secret',
          })
          connectionSaved = true
          return envelope({ ...item, api_key: 'example-secret' })
        case 'POST ' + base + '/connections/conn/discover':
          expect(body).toBeUndefined()
          model = { ...draft, capabilities: [] }
          return envelope({ items: [model] })
        case 'GET ' + base + '/models':
          return envelope({ items: model ? [model] : [] })
        case 'POST ' + base + '/models/model-uuid/probe':
          expect(body).toEqual({ capability: 'text' })
          probed = true
          model = { ...model, verified_capabilities: ['text'] }
          return envelope(observation)
        case 'PATCH ' + base + '/models/model-uuid':
          if (body.status) {
            expect(body).toEqual({ status: 'published' })
            expect(probed).toBe(true)
          } else {
            expect(body).toEqual({
              name: draft.name,
              capabilities: draft.capabilities,
              access: 'restricted',
              supplier_rates: supplierRates,
              probe_max_cost_minor: 3,
            })
          }
          model = { ...model, ...body }
          return envelope(model)
        case 'GET ' + base + '/usage':
        case 'GET ' + base + '/logs':
          return envelope({ items: probed ? [observation] : [], next_before_id: null })
        default:
          throw new Error('Unexpected API request ' + method + ' ' + url)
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
    expect(button('开始探测').element.disabled).toBe(true)
    expect(wrapper.get('dialog').text()).toContain('先声明要探测的模型能力')
    await click('编辑能力、费率和探测上限')
    for (const field of wrapper.findAll('dialog fieldset input').slice(0, 2))
      await field.setValue(true)
    for (const [name, value] of Object.entries({
      currency: 'cny',
      inputRate: '0',
      outputRate: '2',
      probeMax: '3',
    })) {
      await wrapper.get(`dialog input[name="${name}"]`).setValue(value)
    }
    await submit()
    await click('探测')
    expect(wrapper.get('dialog').text()).toContain('单次预算预留 CNY 3')
    await click('开始探测')
    expect(wrapper.get('dialog').text()).toContain('探测结果 成功')
    expect(wrapper.get('dialog').text()).toContain('请求模型 example-model · 返回模型 other-model')
    expect(wrapper.get('dialog').text()).toContain('标识不一致')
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
    expect(wrapper.get('dialog').text()).toContain('标识不一致')
    expect(wrapper.get('dialog').text()).toContain('供应商成本待核')
    expect(wrapper.get('dialog').text()).toContain('估算成本CNY 1')
    expect(wrapper.get('dialog').text()).toContain('预算预留CNY 3')
    expect(wrapper.get('dialog').text()).toContain('缓存输入 Token0')
    expect(wrapper.get('dialog').text()).toContain('推理 Token2')
    expect(wrapper.get('dialog').text()).not.toContain('创建缓存 Token')
    expect(fetch).toHaveBeenCalledWith(
      base + '/logs?limit=25',
      expect.objectContaining({ method: 'GET' }),
    )
  })

  it('保留真实游标并按模型从第一页查询', async () => {
    const fetch = await render((url) => {
      const { pathname, searchParams } = new URL(url, 'https://yanshi.example')
      if (pathname === base + '/overview') return envelope(overview)
      if (pathname === base + '/connections') return envelope({ items: [item] })
      if (pathname === base + '/models') return envelope({ items: [draft] })
      if (pathname === base + '/usage') {
        return envelope(
          searchParams.has('before_id')
            ? { items: [{ ...observation, id: 39, status: 'truncated' }], next_before_id: null }
            : { items: [observation], next_before_id: observation.id },
        )
      }
      throw new Error('Unexpected API request ' + url)
    })
    await click('用量与日志')
    await click('下一页')
    expect(wrapper.text()).toContain('已截断')
    expect(fetch).toHaveBeenCalledWith(
      base + '/usage?limit=25&before_id=41',
      expect.objectContaining({ method: 'GET' }),
    )
    await click('上一页')
    await wrapper.get('.ai-filters select').setValue(draft.id)
    await flushPromises()
    expect(fetch).toHaveBeenCalledWith(
      base + '/usage?model_id=model-uuid&limit=25',
      expect.objectContaining({ method: 'GET' }),
    )
  })

  it('使用预算快照拦截探测，并允许清除费率和上限', async () => {
    let model = { ...draft, supplier_rates: supplierRates, probe_max_cost_minor: 3 }
    let budget = { ...probeBudget, reserved_minor: 18, estimate_exceeded: true }
    const fetch = await render((url, method, body) => {
      const [path] = url.split('?')
      if (path === base + '/overview') return envelope({ ...overview, probe_budget: budget })
      if (path === base + '/connections') return envelope({ items: [item] })
      if (path === base + '/models') return envelope({ items: [model] })
      if (method === 'PATCH' && path === base + '/models/model-uuid') {
        expect(body).toMatchObject({ supplier_rates: null, probe_max_cost_minor: null })
        model = { ...model, ...body }
        return envelope(model)
      }
      if (path === base + '/usage')
        return envelope({ items: [observation, { ...observation, id: 42, status: 'dispatching' }] })
      throw new Error('Unexpected API request ' + method + ' ' + url)
    })
    expect(wrapper.text()).toContain('已暂停')
    expect(wrapper.text()).toContain('100%')
    await click('模型与发布')
    await click('探测')
    expect(button('开始探测').element.disabled).toBe(true)
    expect(wrapper.get('dialog').text()).toContain('探测已暂停')
    budget = { ...budget, estimate_exceeded: false }
    await click('刷新预算')
    expect(wrapper.get('dialog').text()).toContain('剩余额度低于')
    expect(button('开始探测').element.disabled).toBe(true)
    budget = { ...budget, currency: 'USD', reserved_minor: null }
    await click('刷新预算')
    expect(wrapper.get('dialog').text()).toContain('币种须与运维预算一致')
    expect(fetch).not.toHaveBeenCalledWith(
      expect.stringContaining('/probe'),
      expect.objectContaining({ method: 'POST' }),
    )
    await click('编辑能力、费率和探测上限')
    for (const name of ['currency', 'inputRate', 'outputRate', 'probeMax']) {
      await wrapper.get(`dialog input[name="${name}"]`).setValue('')
    }
    await submit()
    expect(model).toMatchObject({ supplier_rates: null, probe_max_cost_minor: null })
  })

  it('显示脱敏故障归因并忽略未识别的上游错误正文', async () => {
    const rejected = {
      ...observation,
      id: 42,
      served_model: null,
      model_matches: null,
      status: 'failed',
      error: 'upstream_access_denied',
    }
    const rawError = { ...observation, id: 43, status: 'failed', error: 'sensitive-upstream-text' }
    await render((url) => {
      const [path] = url.split('?')
      if (path === base + '/overview') return envelope(overview)
      if (path === base + '/connections') return envelope({ items: [item] })
      if (path === base + '/models') return envelope({ items: [draft] })
      if (path === base + '/usage')
        return envelope({ items: [rejected, rawError], next_before_id: null })
      throw new Error('Unexpected API request ' + url)
    })
    await click('用量与日志')
    const details = wrapper.findAll('tbody button')
    await details[0].trigger('click')
    expect(wrapper.get('dialog').text()).toContain('供应商拒绝访问')
    expect(wrapper.get('dialog').text()).toContain('无法确认模型身份')
    expect(wrapper.get('dialog').text()).not.toContain('标识不一致')
    await wrapper.get('dialog button[aria-label="关闭"]').trigger('click')
    await details[1].trigger('click')
    expect(wrapper.get('dialog').text()).toContain('未识别的错误类型')
    expect(wrapper.get('dialog').text()).not.toContain('sensitive-upstream-text')
  })

  it('按真实游标读取配置审计，并仅展示经过选择的变更字段', async () => {
    const rotation = {
      id: 79,
      actor_id: 123,
      action: 'connection.rotate',
      resource_id: 'channel-uuid',
      created_at: observation.created_at,
      changes: {
        before: {
          name: '测试渠道',
          enabled: true,
          key_configured: true,
          key_cipher: 'synthetic-ciphertext',
        },
        after: {
          name: '测试渠道',
          enabled: false,
          key_configured: true,
          api_key: 'synthetic-plaintext',
        },
        key_replaced: true,
        invalidated_model_ids: ['model-id'],
      },
    }
    const grant = {
      ...rotation,
      id: 44,
      action: 'model.grant',
      changes: { user_id: 456, before: false, after: true },
    }
    const fetch = await render((url) => {
      const { pathname, searchParams } = new URL(url, 'https://yanshi.example')
      if (pathname === base + '/overview') return envelope(overview)
      if (pathname === base + '/connections') return envelope({ items: [item] })
      if (pathname === base + '/models') return envelope({ items: [draft] })
      if (pathname === base + '/usage') return envelope({ items: [], next_before_id: null })
      if (pathname === base + '/audit') {
        expect(searchParams.has('model_id')).toBe(false)
        return envelope(
          searchParams.has('before_id')
            ? { items: [grant], next_before_id: null }
            : { items: [rotation], next_before_id: 79 },
        )
      }
      throw new Error('Unexpected API request ' + url)
    })
    await click('用量与日志')
    expect(fetch.mock.calls.every(([url]) => !url.includes('/audit'))).toBe(true)
    await click('配置审计')
    expect(wrapper.get('tbody').text()).toContain('轮换密钥')
    await wrapper.get('input[type="search"]').setValue('不存在')
    expect(wrapper.text()).toContain('当前页没有符合条件的记录')
    await wrapper.get('input[type="search"]').setValue('123')
    await click('查看变更')
    const dialog = wrapper.get('dialog')
    expect(dialog.text()).toContain('变更前')
    expect(dialog.text()).toContain('变更后')
    expect(dialog.text()).toContain('渠道状态已停用')
    expect(dialog.text()).toContain('需重新验证的模型1')
    expect(dialog.text()).not.toMatch(/synthetic-ciphertext|synthetic-plaintext/)
    await dialog.get('button[aria-label="关闭"]').trigger('click')
    await wrapper.get('input[type="search"]').setValue('')
    await click('下一页')
    expect(fetch).toHaveBeenCalledWith(
      base + '/audit?limit=25&before_id=79',
      expect.objectContaining({ method: 'GET' }),
    )
    await click('查看变更')
    expect(wrapper.get('dialog').text()).toContain('目标用户 ID456')
    expect(wrapper.get('dialog').text()).toContain('用户权限已授权')
    await wrapper.get('dialog button[aria-label="关闭"]').trigger('click')
    await click('上一页')
    expect(wrapper.get('tbody').text()).toContain('轮换密钥')
  })

  it('校验路由并在下架后读取后端清理的默认模型', async () => {
    let model = { ...draft, status: 'published', verified_capabilities: ['text'] }
    let routes = { default_model_id: null, fallback_model_id: null }
    const fetch = await render((url, method, body) => {
      const [path] = url.split('?')
      if (path === base + '/overview') return envelope({ ...overview, routing: routes })
      if (path === base + '/connections') return envelope({ items: [item] })
      if (path === base + '/models') return envelope({ items: [model] })
      if (method === 'PUT' && path === base + '/routing') {
        expect(body).toEqual({ default_model_id: draft.id, fallback_model_id: null })
        routes = body
        return envelope(routes)
      }
      if (method === 'PATCH' && path === base + '/models/model-uuid') {
        expect(body).toEqual({ status: 'unlisted' })
        model = { ...model, status: body.status }
        routes = { ...routes, default_model_id: null }
        return envelope(model)
      }
      throw new Error('Unexpected API request ' + method + ' ' + url)
    })
    await click('模型与发布')
    await click('默认与备用')
    await wrapper.get('select[name=default_model_id]').setValue(draft.id)
    await wrapper.get('select[name=fallback_model_id]').setValue(draft.id)
    expect(wrapper.get('dialog').text()).toContain('默认模型和备用模型必须不同')
    expect(button('保存').element.disabled).toBe(true)
    await submit()
    expect(
      fetch.mock.calls.some(
        ([path, options]) => path === base + '/routing' && options.method === 'PUT',
      ),
    ).toBe(false)
    await wrapper.get('select[name=fallback_model_id]').setValue('')
    await submit()
    expect(wrapper.get('.ai-notice').text()).toContain('默认模型 问答模型')
    await click('下架')
    expect(model.status).toBe('published')
    confirmOk()
    await flushPromises()
    expect(wrapper.text()).toContain('模型已下架')
    expect(wrapper.get('.ai-notice').text()).toContain('默认模型 未设置')
    expect(fetch.mock.calls.filter(([path]) => path === base + '/overview')).toHaveLength(3)
  })

  it('校验用户 ID 并让撤销授权经过确认', async () => {
    const fetch = await render((url, method, body) => {
      const [path] = url.split('?')
      if (path === base + '/overview') return envelope(overview)
      if (path === base + '/connections') return envelope({ items: [item] })
      if (path === base + '/models') return envelope({ items: [draft] })
      if (method === 'PUT' && path === base + '/models/model-uuid/grants/42')
        return envelope({ allowed: body.allowed })
      throw new Error('Unexpected API request ' + method + ' ' + url)
    })
    const grantRequests = () => fetch.mock.calls.filter(([path]) => path.includes('/grants/'))
    await click('模型与发布')
    await click('用户授权')
    await wrapper.get('dialog input[inputmode=numeric]').setValue('7e2')
    await submit()
    expect(wrapper.get('dialog').text()).toContain('请输入有效的数字用户 ID')
    expect(grantRequests()).toHaveLength(0)
    await wrapper.get('dialog input[inputmode=numeric]').setValue('42')
    await submit()
    expect(wrapper.text()).toContain('用户授权已保存')
    await click('用户授权')
    await wrapper.get('dialog input[inputmode=numeric]').setValue('42')
    await wrapper.get('dialog select').setValue('false')
    await submit()
    expect(grantRequests()).toHaveLength(1)
    await wrapper.get('dialog input[type=checkbox]').setValue(true)
    await submit()
    expect(grantRequests().map(([, options]) => JSON.parse(options.body))).toEqual([
      { allowed: true },
      { allowed: false },
    ])
    expect(wrapper.text()).toContain('用户授权已撤销')
  })

  it('在概览展示各模型能力的最近异常并打开对应观测', async () => {
    const visionFailure = {
      ...observation,
      id: 45,
      capability: 'vision',
      status: 'failed',
      provider_request_id: 'vision-trace',
      error: 'upstream_http_error',
    }
    let recent = [
      { ...observation, id: 46, capability: 'vision', status: 'dispatching' },
      visionFailure,
      { ...observation, id: 44, capability: 'vision', status: 'unknown', error: 'attempt_expired' },
      { ...observation, id: 43, status: 'succeeded' },
      { ...observation, id: 42, status: 'truncated' },
    ]
    await render((url) => {
      const [path] = url.split('?')
      if (path === base + '/overview') return envelope(overview)
      if (path === base + '/connections') return envelope({ items: [item] })
      if (path === base + '/models') return envelope({ items: [draft] })
      if (path === base + '/usage') return envelope({ items: recent, next_before_id: null })
      throw new Error('Unexpected API request ' + url)
    })
    const incidents = wrapper.get('[aria-label^=近期探测异常表格]')
    expect(incidents.findAll('tbody tr')).toHaveLength(1)
    expect(incidents.text()).toContain('图片')
    expect(incidents.text()).toContain('供应商拒绝请求')
    expect(incidents.text()).not.toContain('已截断')
    await click('请求详情')
    expect(wrapper.get('dialog').text()).toContain('vision-trace')
    expect(wrapper.get('dialog').text()).toContain('观测 ID45')
    await wrapper.get('dialog button[aria-label="关闭"]').trigger('click')
    recent = [{ ...visionFailure, id: 47, status: 'succeeded', error: null }, ...recent]
    await click('刷新')
    expect(wrapper.text()).toContain('近期观测中未发现探测异常')
    expect(wrapper.find('[aria-label^=近期探测异常表格]').exists()).toBe(false)
  })

  it('在隔离钱包中按游标对账，发放响应丢失时复用原请求', async () => {
    const wallet = base + '/wallet'
    const runId = '84fc0c84-b03e-4636-abb4-5fc856d136bd'
    const receipt = {
      run_id: runId,
      user_id: 42,
      model_id: draft.id,
      state: 'succeeded',
      quote_units: 200,
      debited_units: 13,
      input_tokens: 10,
      output_tokens: 3,
      ledger_held_units: 200,
      ledger_debited_units: 13,
      ledger_outstanding_units: 0,
      ledger_released_units: 160,
      ledger_expired_units: 27,
      provider_usage_quality: 'exact',
      supplier_cost_minor: null,
      consistent: true,
    }
    const bucket = {
      bucket_id: 12,
      scope: 'local_only',
      expires_at: '2020-02-01T12:00:00Z',
      expired: true,
      available: 200,
      reserved: 0,
      ledger_available: 201,
      ledger_reserved: 0,
      consistent: false,
    }
    const requests = []
    const fetch = await render((url, method, body) => {
      const { pathname, searchParams } = new URL(url, 'https://yanshi.example')
      if (pathname === base + '/overview') return envelope(overview)
      if (pathname === base + '/connections') return envelope({ items: [item] })
      if (pathname === base + '/models') return envelope({ items: [draft] })
      if (pathname === base + '/usage') return envelope({ items: [], next_before_id: null })
      if (pathname === wallet + '/reconciliation') {
        expect(searchParams.get('user_id')).toBe('42')
        return envelope(
          searchParams.get('after_id') === '12'
            ? {
                items: [
                  {
                    ...bucket,
                    bucket_id: 13,
                    scope: 'general',
                    ledger_available: 200,
                    consistent: true,
                  },
                ],
                next_after_id: null,
              }
            : { items: [bucket], next_after_id: 12 },
        )
      }
      if (pathname.startsWith(wallet + '/grants/')) return denied('未查到', 404, 'not_committed')
      if (pathname === wallet + '/grants' && method === 'POST') {
        requests.push(body)
        if (requests.length === 1) throw new Error('连接中断')
        return envelope({ bucket_id: 12 })
      }
      if (pathname === wallet + '/reconciliation/runs/' + runId) return envelope(receipt)
      throw new Error('Unexpected API request ' + method + ' ' + url)
    })
    useAuthStore().user = { id: 17, role: 'admin' }
    await click('用量与日志')
    await click('隔离钱包')
    expect(fetch.mock.calls.every(([url]) => !url.includes('/wallet'))).toBe(true)
    const forms = wrapper.findAll('form.ai-filters')
    await forms[0].get('input').setValue('42')
    await forms[0].trigger('submit')
    await flushPromises()
    expect(wrapper.get('tbody').text()).toContain('有差异')
    expect(wrapper.get('tbody').text()).toContain('已过期')
    await click('下一页')
    expect(wrapper.get('tbody').text()).toContain('一致')
    await click('上一页')
    await click('发放测试额度')
    await wrapper.get('dialog input[name=units]').setValue('200')
    await wrapper.get('dialog select').setValue('local_only')
    const expiresAt = new Date(Date.now() + 2 * 3600000).toISOString().slice(0, 16)
    await wrapper.get('dialog input[type=datetime-local]').setValue(expiresAt)
    expect(wrapper.get('dialog').text()).toContain('本地时间')
    await submit()
    expect(wrapper.get('dialog').text()).toContain('重试会沿用同一个发放键和参数')
    await click('关闭')
    await click('继续发放确认')
    expect(wrapper.get('dialog input[name=units]').attributes('readonly')).toBeDefined()
    await submit()
    expect(requests).toHaveLength(1)
    expect(wrapper.get('dialog').text()).toContain('原键重试确认')
    await submit()
    expect(requests).toHaveLength(2)
    expect(requests[1]).toEqual(requests[0])
    expect(requests[0]).toMatchObject({ user_id: 42, units: 200, scope: 'local_only' })
    expect(requests[0].expires_at).toMatch(/Z$/)
    expect(wrapper.text()).toContain('隔离额度已发放')
    await forms[1].get('input').setValue(runId)
    await forms[1].trigger('submit')
    await flushPromises()
    expect(wrapper.get('.ai-details').text()).toContain('200 / 13 / 0')
    expect(wrapper.get('.ai-details').text()).toContain('退回可用 / 到期作废160 / 27')
    expect(wrapper.get('.ai-details').text()).toContain('供应商实付待核')
    expect(wrapper.get('.ai-details').text()).toContain('模型标识待核')
    Object.assign(receipt, {
      provider_request_id: 'supplier-ref-42',
      supplier_statement_id: 57,
      supplier_statement_status: 'matched_no_estimate',
      requested_model: 'deepseek-v4.1-flash',
      served_model: 'deepseek-v4-1-flash-1017',
      model_matches: false,
      supplier_currency: 'USD',
      supplier_cost_minor: 0,
    })
    await forms[1].trigger('submit')
    await flushPromises()
    expect(wrapper.get('.ai-details').text()).toContain('供应商实付USD 0')
    expect(wrapper.get('.ai-details').text()).toContain('账单明细 ID57')
    const details = wrapper.get('.ai-details').text()
    expect(details).toContain('请求模型deepseek-v4.1-flash')
    expect(details).toContain('返回模型deepseek-v4-1-flash-1017')
    expect(details).toContain('标识不一致，请核对渠道映射')
    expect(details).toContain('已匹配 · 无估算')
    expect(details).toContain('额度账本核对')
    expect(wrapper.get('.ai-details').text()).toContain('供应商请求 IDsupplier-ref-42')
  })

  it('发放中和丢回执后切换面板保留原操作，离开管理员会话后清除', async () => {
    const grants = []
    let fail
    await render((url, method, body) => {
      const { pathname } = new URL(url, 'https://yanshi.example')
      if (pathname === base + '/overview') return envelope(overview)
      if (pathname.startsWith(base + '/wallet/grants/'))
        return denied('未查到', 404, 'not_committed')
      if (pathname === base + '/wallet/grants') {
        grants.push(body)
        if (grants.length === 1)
          return new Promise((_, reject) => {
            fail = reject
          })
        throw new Error('断线')
      }
      return envelope({ items: [], next_before_id: null })
    })
    const auth = useAuthStore()
    auth.user = { id: 17, role: 'admin' }
    async function openWallet() {
      await click('用量与日志')
      await click('隔离钱包')
    }
    await openWallet()
    const form = wrapper.get('form.ai-filters')
    await form.get('input').setValue('42')
    await form.trigger('submit')
    await flushPromises()
    await click('发放测试额度')
    await wrapper.get('dialog input[name=units]').setValue('200')
    const expiry = new Date(Date.now() + 3600000).toISOString().slice(0, 16)
    await wrapper.get('dialog input[type=datetime-local]').setValue(expiry)
    await submit()
    await click('运行概览')
    await openWallet()
    expect(button('继续发放确认').element.disabled).toBe(true)
    fail(new Error('连接中断'))
    await flushPromises()
    await click('运行概览')
    await openWallet()
    expect(grants).toHaveLength(1)
    expect(wrapper.get('form.ai-filters input').element.value).toBe('42')
    await click('继续发放确认')
    expect(wrapper.get('dialog input[name=units]').element.value).toBe('200')
    expect(wrapper.get('dialog input[name=units]').element.readOnly).toBe(true)
    await submit()
    expect(grants).toHaveLength(1)
    expect(wrapper.get('dialog').text()).toContain('原键重试确认')
    await submit()
    expect(grants).toHaveLength(2)
    expect(grants[1]).toEqual(grants[0])
    auth.sessionGeneration++
    await flushPromises()
    expect(wrapper.find('dialog').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('继续发放确认')
    expect(wrapper.get('form.ai-filters input').element.value).toBe('')
    auth.user = { id: 18, role: 'admin' }
    await flushPromises()
    expect(wrapper.text()).not.toContain('用户 ID 42')
  })

  it('回执处理中、来源冲突或错人时只查不发，原记录可分页核对过期状态', async () => {
    const grants = []
    const outcomes = [
      denied('稍候', 409, 'wallet_busy'),
      denied('异常', 409, 'source_conflict'),
      denied('未知', 404),
    ]
    const row = () => ({
      ...grants[0],
      bucket_id: 12,
      actor_id: 17,
      consistent: true,
      source_complete: true,
      expired: true,
      status: 'committed',
    })
    await render((url, method, body) => {
      const { pathname, searchParams } = new URL(url, 'https://yanshi.example')
      if (pathname === base + '/overview') return envelope(overview)
      if (pathname === base + '/wallet/reconciliation') {
        expect(searchParams.get('sources')).toBe('true')
        return envelope({ items: [{ bucket_id: 12, consistent: true, source_complete: false }] })
      }
      if (pathname === base + '/wallet/grants') {
        if (method === 'POST') {
          grants.push(body)
          throw new Error('断线')
        }
        expect(searchParams.get('user_id')).toBe('42')
        return searchParams.get('before_id') === '12'
          ? envelope({ items: [] })
          : envelope({ items: [row()], next_before_id: 12 })
      }
      if (pathname.startsWith(base + '/wallet/grants/')) {
        expect(pathname.endsWith(grants[0].grant_key)).toBe(true)
        expect(searchParams.get('user_id')).toBe('42')
        return outcomes.shift() || envelope(row())
      }
      return envelope({ items: [] })
    })
    useAuthStore().user = { id: 17, role: 'admin' }
    await click('用量与日志')
    await click('隔离钱包')
    const form = wrapper.get('form.ai-filters')
    await form.get('input').setValue('42')
    await form.trigger('submit')
    await flushPromises()
    expect(wrapper.get('tbody').text()).toContain('来源待核')
    await click('发放测试额度')
    await wrapper.get('dialog input[name=units]').setValue('200')
    await wrapper
      .get('dialog input[type=datetime-local]')
      .setValue(new Date(Date.now() + 3600000).toISOString().slice(0, 16))
    await submit()
    outcomes.push(envelope({ ...row(), actor_id: 18 }), envelope({ ...row(), user_id: 43 }))
    for (const notice of ['处理中', '人工核对', '接口暂不可用', '不符', '不符']) {
      await submit()
      expect(wrapper.get('dialog').text()).toContain(notice)
      expect(wrapper.get('dialog').text()).not.toContain('原键重试确认')
    }
    await submit()
    expect(grants).toHaveLength(1)
    expect(wrapper.text()).toContain('已核实原发放回执')
    await click('我的发放记录')
    expect(wrapper.get('[aria-label="我的发放记录"]').text()).toContain('已过期')
    await click('更早的发放')
    expect(wrapper.text()).toContain('暂无已确认的发放记录')
  })
  it('另一标签页先登记发放键时，已打开的表单也不得再提交', async () => {
    const posts = []
    await render((url, method, body) => {
      if (method === 'POST') posts.push(body)
      if (url.endsWith('/overview')) return envelope(overview)
      return envelope({ items: [], next_before_id: null })
    })
    useAuthStore().user = { id: 17, role: 'admin' }
    await click('用量与日志')
    await click('隔离钱包')
    const form = wrapper.get('form.ai-filters')
    await form.get('input').setValue('42')
    await form.trigger('submit')
    await flushPromises()
    await click('发放测试额度')
    await wrapper.get('dialog input[name=units]').setValue('200')
    await wrapper
      .get('dialog input[type=datetime-local]')
      .setValue(new Date(Date.now() + 3600000).toISOString().slice(0, 16))
    localStorage.setItem('yanshi:pending-grant:17:42', 'first-tab')
    await submit()
    expect(wrapper.text()).toContain('已有待核发放')
    expect(wrapper.text()).not.toContain('隔离额度已发放')
    expect(localStorage.getItem('yanshi:pending-grant:17:42')).toBe('first-tab')
    expect(posts).toHaveLength(0)
  })

  it('刷新或新标签页没有原表单时只回查，空历史与 404 不解除待核', async () => {
    const grants = []
    let receipt
    let finish
    const handler = (url, method, body) => {
      const { pathname } = new URL(url, 'https://yanshi.example')
      if (pathname === base + '/overview') return envelope(overview)
      if (pathname.startsWith(base + '/wallet/grants/')) {
        expect(pathname.endsWith(grants[0].grant_key)).toBe(true)
        return receipt ? envelope(receipt) : denied('未查到', 404, 'not_committed')
      }
      if (pathname === base + '/wallet/grants' && method === 'POST') {
        grants.push(body)
        return new Promise((_, reject) => {
          finish = reject
        })
      }
      return envelope({ items: [], next_before_id: null })
    }
    async function open(actor, id) {
      await render(handler)
      useAuthStore().user = { id: actor, role: 'admin' }
      await click('用量与日志')
      await click('隔离钱包')
      const form = wrapper.get('form.ai-filters')
      await form.get('input').setValue(String(id))
      await form.trigger('submit')
      await flushPromises()
    }
    await open(17, 42)
    await click('发放测试额度')
    await wrapper.get('dialog input[name=units]').setValue('200')
    await wrapper
      .get('dialog input[type=datetime-local]')
      .setValue(new Date(Date.now() + 3600000).toISOString().slice(0, 16))
    await submit()
    expect(grants).toHaveLength(1)
    const name = 'yanshi:pending-grant:17:42'
    expect(localStorage.getItem(name)).toBe(grants[0].grant_key)
    wrapper.unmount()
    await open(18, 42)
    expect(wrapper.text()).toContain('发放测试额度')
    wrapper.unmount()
    await open(17, 43)
    expect(wrapper.text()).toContain('发放测试额度')
    wrapper.unmount()
    await open(17, 42)
    await click('我的发放记录')
    await click('回查待核发放')
    expect(wrapper.text()).toContain('尚未查到原回执')
    expect(wrapper.text()).not.toContain('发放测试额度')
    finish(new Error('丢失回执'))
    await flushPromises()
    receipt = {
      ...grants[0],
      actor_id: 17,
      bucket_id: 12,
      status: 'committed',
      consistent: true,
      source_complete: true,
    }
    await click('回查待核发放')
    expect(wrapper.text()).toContain('已核实原发放回执')
    expect(localStorage.getItem(name)).toBeNull()
    expect(grants).toHaveLength(1)
    expect(wrapper.text()).toContain('发放测试额度')
  })

  it('隔离钱包不可用时不会出现发放入口', async () => {
    await render((url) => {
      const [path] = url.split('?')
      if (path === base + '/overview') return envelope(overview)
      if (path === base + '/connections') return envelope({ items: [item] })
      if (path === base + '/models') return envelope({ items: [draft] })
      if (path === base + '/usage') return envelope({ items: [], next_before_id: null })
      if (path === base + '/wallet/reconciliation') return denied('隔离钱包未启用', 409)
      throw new Error('Unexpected API request ' + url)
    })
    await click('用量与日志')
    await click('隔离钱包')
    const form = wrapper.get('form.ai-filters')
    await form.get('input').setValue('42')
    await form.trigger('submit')
    await flushPromises()
    expect(wrapper.get('[role=alert]').text()).toContain('隔离钱包未启用')
    expect(wrapper.text()).not.toContain('发放测试额度')
  })

  it('保存平台额度分档价目并独立清除草稿，保留已生效探测费率', async () => {
    let model = { ...draft, supplier_rates: supplierRates, supplier_pricing_draft: null }
    const edits = []
    const fetch = await render((url, method, body) => {
      const [path] = url.split('?')
      if (path === base + '/overview') return envelope(overview)
      if (path === base + '/connections') return envelope({ items: [item] })
      if (path === base + '/models') return envelope({ items: [model] })
      if (method === 'PATCH' && path === base + '/models/model-uuid') {
        const before = model
        expect(Object.keys(body)).toEqual(['supplier_pricing_draft'])
        model = { ...model, ...body }
        edits.unshift({ before, after: model })
        return envelope(model)
      }
      if (path === base + '/usage') return envelope({ items: [], next_before_id: null })
      if (path === base + '/audit') {
        return envelope({
          items: edits.map((changes, i) => ({
            id: i + 1,
            actor_id: 42,
            action: 'model.update',
            resource_id: model.id,
            created_at: observation.created_at,
            changes,
          })),
          next_before_id: null,
        })
      }
      throw new Error('Unexpected API request ' + method + ' ' + url)
    })
    const fill = (name, value) => wrapper.get(`dialog [name="${name}"]`).setValue(value)
    await click('模型与发布')
    await click('价目草稿')
    await fill('pricing_unit', 'platform_credit')
    await fill('conversion_currency', 'cny')
    await fill('currency_per_credit', '1.00000000')
    await fill('pricing_group', 'DEEPSEEK')
    await fill('group_multiplier', '0.5')
    await fill('pricing_source', '供应商公开价目')
    await click('添加档位')
    await submit()
    expect(wrapper.get('dialog').text()).toContain('多档费率须填写各自不同')
    const tiers = wrapper.findAll('dialog fieldset')
    const prices = [
      { condition: '常规', input: '0.50', output: '1.50000001', cache_read: '0.05' },
      { condition: '其他档', input: '0.75', output: '2.00', cache_write_1h: '0' },
    ]
    for (const [i, tier] of tiers.entries()) {
      for (const [name, value] of Object.entries(prices[i]))
        await tier.get(`[name="${name}"]`).setValue(value)
    }
    await submit()
    expect(model.supplier_pricing_draft).toEqual({
      basis: 'per_million_tokens',
      unit: 'platform_credit',
      tiers: prices,
      credit_conversion: { currency: 'CNY', currency_per_credit: '1.00000000' },
      group: 'DEEPSEEK',
      group_multiplier: '0.5',
      source: '供应商公开价目',
    })
    expect(model.supplier_rates).toEqual(supplierRates)
    expect(fetch).toHaveBeenCalledWith(
      base + '/models/model-uuid',
      expect.objectContaining({ method: 'PATCH' }),
    )

    await click('价目草稿')
    expect(wrapper.findAll('dialog [name="output"]')[0].element.value).toBe('1.50000001')
    await fill('pricing_basis', 'per_request')
    expect(wrapper.findAll('dialog [name="input"]')).toHaveLength(0)
    for (const tier of wrapper.findAll('dialog [name="per_request"]')) await tier.setValue('0.1250')
    await submit()
    expect(model.supplier_pricing_draft.tiers).toEqual(
      prices.map(({ condition }) => ({ condition, per_request: '0.1250' })),
    )
    await click('价目草稿')
    await click('清除草稿')
    expect(model.supplier_pricing_draft).not.toBeNull()
    await click('确认清除')
    expect(model.supplier_pricing_draft).toBeNull()
    expect(model.supplier_rates).toEqual(supplierRates)

    await click('用量与日志')
    await click('配置审计')
    await click('查看变更')
    const audit = wrapper.get('dialog').text()
    expect(audit).toContain('草稿第 1 档每次价格0.1250')
    expect(audit).toContain('供应商价目草稿未设置')
    expect(audit).toContain('每额度换算1.00000000 CNY')
  })

  it('按渠道录入零金额账单、保留匹配状态并按游标读取账单', async () => {
    const path = base + '/connections/conn/statement-entries'
    const row = {
      id: 18,
      statement_ref: 'bill-1',
      line_ref: 'row-1',
      provider_request_id: 'trace-safe',
      currency: 'CNY',
      amount_minor: 0,
      status: 'amount_difference',
      attempt_id: 41,
      created_at: observation.created_at,
    }
    const walletRow = {
      ...row,
      id: 20,
      line_ref: 'row-3',
      status: 'matched',
      attempt_id: null,
      wallet_run_id: 'wallet-20',
    }
    const freeRow = {
      ...row,
      id: 19,
      line_ref: 'row-2',
      amount_minor: 25,
      status: 'ceiling_exceeded',
      attempt_id: null,
      free_run_id: 'free-run-19',
    }
    let saved = false
    const calls = await render((url, method, body) => {
      const { pathname, searchParams } = new URL(url, 'https://yanshi.example')
      if (pathname === base + '/overview') return envelope(overview)
      if (pathname === base + '/connections') return envelope({ items: [item] })
      if (pathname === base + '/models') return envelope({ items: [draft] })
      if (pathname === base + '/usage') return envelope({ items: [], next_before_id: null })
      if (pathname === path && method === 'POST') {
        expect(body).toEqual({
          statement_ref: 'bill-1',
          line_ref: 'row-1',
          provider_request_id: 'trace-safe',
          currency: 'CNY',
          amount_minor: 0,
        })
        saved = true
        return envelope(row)
      }
      if (pathname === path && method === 'GET') {
        if (!saved) return envelope({ items: [], next_before_id: null })
        return envelope(
          searchParams.get('before_id') === '18'
            ? {
                items: [{ ...row, id: 11, status: 'currency_mismatch', attempt_id: null }],
                next_before_id: null,
              }
            : { items: [walletRow, freeRow, row], next_before_id: 18 },
        )
      }
      throw new Error('Unexpected API request ' + method + ' ' + url)
    })

    await click('渠道与密钥')
    await click('账单')
    expect(wrapper.text()).toContain('该渠道暂无账单明细')
    await click('录入账单明细')
    for (const [name, value] of Object.entries({
      statement_ref: 'bill-1',
      line_ref: 'row-1',
      provider_request_id: 'trace-safe',
      statement_currency: 'cny',
    }))
      await wrapper.get(`dialog input[name="${name}"]`).setValue(value)
    await submit()
    expect(wrapper.get('dialog').text()).toContain('账单金额须为')
    expect(saved).toBe(false)
    await wrapper.get('dialog input[name="amount_minor"]').setValue('0')
    await submit()
    expect(wrapper.text()).toContain('账单明细 18 已记录')
    expect(wrapper.get('tbody').text()).toContain('已匹配 · 金额有差异')
    expect(wrapper.get('tbody').text()).toContain('CNY 0')
    expect(wrapper.get('tbody').text()).toContain('观测 ID 41')
    await click('刷新')
    expect(wrapper.get('tbody').text()).toContain('已匹配 · 超出单次成本上限')
    expect(wrapper.get('tbody').text()).toContain('免费运行 ID free-run-19')
    expect(wrapper.get('tbody').text()).toContain('钱包运行 ID wallet-20')
    await click('下一页')
    expect(wrapper.get('tbody').text()).toContain('币种不符')
    expect(calls).toHaveBeenCalledWith(
      path + '?limit=25&before_id=18',
      expect.objectContaining({ method: 'GET' }),
    )
  })

  it('展示账单已匹配的零费用及超预留暂停，并阻止继续探测', async () => {
    const fetch = await render((url) => {
      const [path] = url.split('?')
      if (path === base + '/overview')
        return envelope({ ...overview, probe_budget: { ...probeBudget, statement_exceeded: true } })
      if (path === base + '/connections') return envelope({ items: [item] })
      if (path === base + '/models')
        return envelope({
          items: [{ ...draft, supplier_rates: supplierRates, probe_max_cost_minor: 1 }],
        })
      if (path === base + '/usage')
        return envelope({
          items: [{ ...observation, cost_minor: 0, statement_entry_id: 18 }],
          next_before_id: null,
        })
      throw new Error('Unexpected API request ' + url)
    })
    expect(wrapper.text()).toContain('今日已匹配账单超过探测预留')
    await click('模型与发布')
    await click('探测')
    expect(wrapper.get('dialog').text()).toContain('账单超过探测预留')
    expect(button('开始探测').element.disabled).toBe(true)
    await submit()
    expect(fetch.mock.calls.some(([path]) => path.endsWith('/probe'))).toBe(false)
    await click('取消')
    await click('用量与日志')
    expect(wrapper.get('tbody').text()).toContain('CNY 0')
    await click('详情')
    expect(wrapper.get('dialog').text()).toContain('账单明细 ID18')
  })

  it('管理员动态配置请求兼容项，不需要再次提交已加密的密钥', async () => {
    let configured = { ...item, request_profile: 'standard' }
    let updates = 0
    await render((url, method, body) => {
      const [path] = url.split('?')
      if (path === base + '/overview') return envelope(overview)
      if (path === base + '/connections' && method === 'GET')
        return envelope({ items: [configured] })
      if (path === base + '/connections/conn' && method === 'PATCH') {
        expect(body.request_profile).toBe('completion_tokens_no_thinking')
        expect(body).not.toHaveProperty('api_key')
        configured = { ...configured, ...body }
        updates++
        return envelope(configured)
      }
      throw new Error('Unexpected API request ' + method + ' ' + path)
    })
    await click('渠道与密钥')
    await click('编辑')
    await wrapper
      .get('dialog select[name="request-profile"]')
      .setValue('completion_tokens_no_thinking')
    expect(wrapper.get('input[type=password]').element.value).toBe('')
    await submit()
    expect(updates).toBe(0)
    confirmOk()
    await flushPromises()
    expect(updates).toBe(1)
    expect(wrapper.text()).toContain('普通文本关闭默认思考')
  })

  it('设置渠道限流和冷却策略，无需重发凭据', async () => {
    let updated
    await render((url, method, body) => {
      if (url === base + '/overview') return envelope(overview)
      if (url === base + '/connections') return envelope({ items: [item] })
      if (url === base + '/connections/conn' && method === 'PATCH') {
        updated = body
        return envelope({ ...item, ...body, traffic: { circuit: 'open', remaining_seconds: 17 } })
      }
      throw new Error('Unexpected request')
    })
    await click('渠道与密钥')
    await click('编辑')
    await wrapper.get('[name=channel-rpm]').setValue(80)
    await wrapper.get('[name=channel-failures]').setValue(4)
    await wrapper.get('[name=channel-cooldown]').setValue(90)
    await submit()
    expect(updated.traffic_policy).toEqual({
      requests_per_minute: 80,
      failure_threshold: 4,
      cooldown_seconds: 90,
    })
    expect(updated).not.toHaveProperty('api_key')
    expect(wrapper.text()).toContain('熔断中 · 剩余 17 秒')
  })

  it('删除渠道必须先确认，成功后移除该行', async () => {
    let deleted = 0
    await render((url, method) => {
      if (url === base + '/overview') return envelope(overview)
      if (url === base + '/connections') return envelope({ items: [item] })
      if (url === base + '/connections/conn' && method === 'DELETE') {
        deleted++
        return envelope({ deleted: true })
      }
      throw new Error('Unexpected request')
    })
    await click('渠道与密钥')
    await click('删除渠道')
    expect(deleted).toBe(0)
    confirmOk()
    await flushPromises()
    expect(deleted).toBe(1)
    expect(wrapper.text()).toContain('尚未配置服务商')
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
