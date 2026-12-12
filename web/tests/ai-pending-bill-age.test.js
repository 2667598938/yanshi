// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { aiAdminApi } from '../src/api/aiAdmin'
import Panel from '../src/views/admin-ai/FreeAIPolicyPanel.vue'

vi.mock('../src/api/aiAdmin', () => ({
  aiAdminApi: { freeAIPolicy: vi.fn(), freeAIUsage: vi.fn(), saveFreeAIPolicy: vi.fn() },
}))

it.each([
  [{ count: 2, oldest_utc_day: '2026-01-01' }, '2 笔（最早 2026-01-01 UTC）'],
  [{ count: 0, oldest_utc_day: null }, '0 笔'],
  [undefined, null],
])(
  'distinguishes old pending records from today and does not guess for old APIs',
  async (older, label) => {
    aiAdminApi.freeAIPolicy.mockResolvedValue({
      currency: 'USD',
      daily_minor: 8,
      warning_percent: 80,
    })
    aiAdminApi.freeAIUsage.mockResolvedValue({
      day: '2026-01-04',
      awaiting_statement: 0,
      prior_days_unmatched: older,
    })
    const w = mount(Panel)
    await w.get('form').trigger('submit')
    await flushPromises()
    const item = w.findAll('dt').find((d) => d.text() === '往日仍待对账')
    if (label === null) expect(item).toBeUndefined()
    else expect(item.element.nextElementSibling.textContent.trim()).toBe(label)
    const today = w.findAll('dt').find((d) => d.text() === '今日待匹配账单')
    expect(today.element.nextElementSibling.textContent.trim()).toBe('0')
    expect(aiAdminApi.saveFreeAIPolicy).not.toHaveBeenCalled()
    w.unmount()
  },
)
