// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { reactive } from 'vue'
import { it, expect, vi } from 'vitest'
import CommunityIssues from '../src/features/community/components/CommunityIssues.vue'

const mocks = vi.hoisted(() => ({ resolve: vi.fn(), confirm: vi.fn() }))
const auth = reactive({ user: { id: 1 } })
const state = reactive({ accountId: 1, issues: [] })
vi.mock('../src/features/account/stores/auth', () => ({ useAuthStore: () => auth }))
vi.mock('../src/platform/sync/community', async () => ({
  get communityState() { return state },
  resolveCommunityIssue: mocks.resolve,
}))
vi.mock('../src/platform/sync/engine', () => ({ scheduleSync: vi.fn() }))
vi.mock('../src/shared/composables/useConfirm', () => ({ askConfirm: mocks.confirm }))

it('账号切换时同号冲突不继承草稿，旧确认不能移除新账号的修改', async () => {
  state.issues = [{ id: 1, type: 'postEdit', record: { content: '原文' } }]
  const wrapper = mount(CommunityIssues)
  await wrapper.get('textarea').setValue('旧账号修改')
  let finish
  mocks.confirm.mockImplementation(() => new Promise((resolve) => { finish = resolve }))
  await wrapper.get('button').trigger('click')
  auth.user = { id: 2 }
  state.accountId = 2
  state.issues = [{ id: 1, type: 'postEdit', record: { content: '新账号原文' } }]
  finish(true)
  await flushPromises()
  expect.soft(wrapper.get('textarea').element.value).toBe('新账号原文')
  expect(mocks.resolve).not.toHaveBeenCalled()
  wrapper.unmount()
})
