// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { describe, it, vi, expect } from 'vitest'
import Reader from '../src/views/DisclaimerView.vue'
const state = vi.hoisted(() => ({ query: {}, legal: vi.fn() }))
vi.mock('vue-router', () => ({ useRoute: () => state, useRouter: () => ({}) }))
vi.mock('../src/api', () => ({ publicApi: { legal: state.legal } }))
const manifest = {
  version: 'v1',
  privacy: '本次测试隐私正文',
  documents: { privacy: { sha256: 'test-digest' } },
}
const mountReader = () =>
  mount(Reader, { global: { stubs: { RouterLink: { template: '<a><slot/></a>' } } } })
describe('公开协议仅显示匹配版本的原文', () => {
  it('过期链接不显示当前正文', async () => {
    state.query = { doc: 'privacy', version: 'v0' }
    state.legal.mockResolvedValueOnce(manifest)
    const w = mountReader()
    await flushPromises()
    expect(w.text()).toContain('不提供所请求的版本')
    expect(w.find('article').exists()).toBe(false)
    w.unmount()
  })
  it('请求失败后能重试，无假正文；显示原有文本及指纹', async () => {
    state.query = { doc: 'privacy', version: 'v1' }
    state.legal.mockRejectedValueOnce(new Error()).mockResolvedValueOnce(manifest)
    const w = mountReader()
    await flushPromises()
    expect(w.find('article').exists()).toBe(false)
    await w.get('[role=status] button').trigger('click')
    await flushPromises()
    expect(w.get('pre').text()).toBe(manifest.privacy)
    expect(w.text()).toContain('test-digest')
    w.unmount()
  })
})
