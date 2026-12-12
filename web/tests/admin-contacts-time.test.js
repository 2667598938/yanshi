// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi } from 'vitest'
import View from '../src/views/AdminContactsView.vue'
const { contacts, updateContact } = vi.hoisted(() => ({
  contacts: vi.fn(),
  updateContact: vi.fn(),
}))
vi.mock('../src/api', () => ({ adminCommerceApi: { contacts, updateContact }, attachmentApi: {} }))
vi.mock('vue-router', () => ({ useRouter: () => ({}) }))
it('重命名不触碰时间；操作员明确改动一个本地时间才转成UTC', async () => {
  const row = {
    id: 1,
    name: '合成项目',
    version: 3,
    updated_at: '2026-01-01',
    starts_at: '2026-07-05T20:30:54.123456',
    ends_at: '2026-07-08T23:20:22Z',
    placements: ['support'],
  }
  contacts.mockResolvedValue([row])
  updateContact.mockResolvedValue({})
  const w = mount(View)
  await flushPromises()
  const edit = async () => {
    await w.get('[title=编辑]').trigger('click')
  }
  const save = async () => {
    await w.get('.form-actions .primary').trigger('click')
    await flushPromises()
    return updateContact.mock.lastCall[1]
  }
  await edit()
  const shown = w.get('input[type=datetime-local]').element.value
  const d = new Date(row.starts_at + 'Z')
  const pad = (n) => String(n).padStart(2, '0')
  expect(shown).toBe(
    `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`,
  )
  await w.get('input[maxlength="80"]').setValue('合成新名称')
  const renamed = await save()
  expect(renamed.name).toBe('合成新名称')
  for (const field of ['id', 'version', 'updated_at', 'starts_at', 'ends_at'])
    expect(renamed).not.toHaveProperty(field)
  await edit()
  await w.get('input[type=datetime-local]').setValue('2026-07-06T12:45')
  const changed = await save()
  expect(changed.starts_at).toBe(new Date(2026, 6, 6, 12, 45).toISOString())
  expect(changed).not.toHaveProperty('ends_at')
  await edit()
  await w.get('input[type=datetime-local]').setValue('')
  expect((await save()).starts_at).toBeNull()
  w.unmount()
})
