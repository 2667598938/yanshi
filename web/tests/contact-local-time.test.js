// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import AdminContactsView from '../src/admin/operations/AdminContactsView.vue'
import { adminCommerceApi } from '../src/api'

vi.mock('vue-router', () => ({ useRouter: () => ({ back: vi.fn() }) }))
vi.mock('../src/api', () => ({
  adminCommerceApi: { contacts: vi.fn(), updateContact: vi.fn() },
  attachmentApi: {},
}))
vi.mock('../src/shared/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))

it('T151 联系方式用本地时间编辑，未改时段的保存不能改变原始瞬间', async () => {
  const row = {
    id: 1,
    name: '合成客服',
    channel: 'wechat',
    placements: ['support'],
    active: true,
    starts_at: '2026-12-31T23:15:30Z',
    ends_at: '2027-01-01T10:00:00Z',
  }
  adminCommerceApi.contacts.mockResolvedValue([row])
  const view = mount(AdminContactsView, { global: { stubs: { BlobImage: true } } })
  try {
    await flushPromises()
    await view.get('[title="编辑"]').trigger('click')
    const first = view.get('input[type=datetime-local]').element
    const date = new Date(row.starts_at)
    const local = new Date(+date - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
    expect(first.value).toBe(local)
    await view.get('.form-actions .primary').trigger('click')
    await flushPromises()
    const body = adminCommerceApi.updateContact.mock.calls[0][1]
    expect(Date.parse(body.starts_at)).toBe(+date)
    expect(Date.parse(body.ends_at)).toBe(Date.parse(row.ends_at))
  } finally {
    view.unmount()
  }
})
