// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'
import { adminSegmentApi } from '../src/api'
import AdminSegmentsView from '../src/admin/operations/AdminSegmentsView.vue'

vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))
vi.mock('../src/api', () => ({ adminSegmentApi: { list: vi.fn(), preview: vi.fn() } }))

beforeEach(() => {
  vi.resetAllMocks()
  adminSegmentApi.list.mockResolvedValue([])
})

async function openEditor() {
  const wrapper = mount(AdminSegmentsView)
  await wrapper.get('.intro button').trigger('click')
  await wrapper.get('.checks label:last-child input').setValue(true)
  return wrapper
}

it('改动命中条件后清除条件修改前的数量与样例', async () => {
  adminSegmentApi.preview.mockResolvedValueOnce({
    member_count: 1,
    sample: [{ nickname: '工单用户' }],
  })
  const wrapper = await openEditor()
  await wrapper.get('.preview button').trigger('click')
  await flushPromises()
  expect(wrapper.get('.preview [role="status"]').text()).toContain('当前命中 1 人')
  await wrapper.get('.checks label:last-child input').setValue(false)
  expect(wrapper.get('.preview [role="status"]').text()).toBe('条件已修改，请重新预览。')
  expect(wrapper.get('.preview').text()).not.toContain('工单用户')
  wrapper.unmount()
})

it('旧请求晚到时保留按新条件计算的结果', async () => {
  let completeOld
  adminSegmentApi.preview
    .mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          completeOld = resolve
        }),
    )
    .mockResolvedValueOnce({ member_count: 2, sample: [] })
  const wrapper = await openEditor()
  await wrapper.get('.preview button').trigger('click')
  await wrapper.get('.checks label:last-child input').setValue(false)
  await wrapper.get('.preview button').trigger('click')
  await flushPromises()
  expect(adminSegmentApi.preview.mock.calls).toEqual([[{ has_support: true }], [{}]])
  completeOld({ member_count: 1, sample: [] })
  await flushPromises()
  expect(wrapper.get('.preview [role="status"]').text()).toContain('当前命中 2 人')
  wrapper.unmount()
})
