// @vitest-environment happy-dom
import { mount,flushPromises } from '@vue/test-utils'
import { it,expect,vi,beforeEach,afterEach } from 'vitest'
import View from '../src/components/SiteAnnouncements.vue'
import { publicApi } from '../src/api'
vi.mock('../src/api',()=>({publicApi:{announcements:vi.fn()}}))
let wrapper
beforeEach(()=>{vi.clearAllMocks();publicApi.announcements.mockResolvedValue([{id:1,content:'<script>纯文本</script>'}])})
afterEach(()=>{wrapper?.unmount();vi.useRealTimers()})
it('纯文本展示，焦点刷新后下架内容消失',async()=>{
 wrapper=mount(View);await flushPromises();expect(wrapper.text()).toContain('<script>纯文本</script>');expect(wrapper.find('script').exists()).toBe(false)
 publicApi.announcements.mockResolvedValue([]);window.dispatchEvent(new Event('focus'));await flushPromises();expect(wrapper.find('section').exists()).toBe(false)
})
it('更新失败保留上次内容并明确提示，可手动重试',async()=>{
 wrapper=mount(View);await flushPromises();publicApi.announcements.mockRejectedValueOnce(new Error('offline'));await wrapper.get('button').trigger('click');await flushPromises()
 expect(wrapper.text()).toContain('当前为上次读取内容');expect(wrapper.text()).toContain('纯文本')
 publicApi.announcements.mockResolvedValue([]);await wrapper.get('button').trigger('click');await flushPromises();expect(wrapper.find('section').exists()).toBe(false)
})
it('首次失败可见且可重试，离页不再轮询',async()=>{
 vi.useFakeTimers();publicApi.announcements.mockRejectedValueOnce(new Error('offline'));wrapper=mount(View);await flushPromises();expect(wrapper.text()).toContain('公告暂时无法读取')
 wrapper.unmount();const count=publicApi.announcements.mock.calls.length;await vi.advanceTimersByTimeAsync(61000);expect(publicApi.announcements.mock.calls).toHaveLength(count)
})
it('后台标签页仍可明确手动刷新，自动刷新保持可见性限制',async()=>{
 const visibility=vi.spyOn(document,'visibilityState','get').mockReturnValue('visible');wrapper=mount(View);await flushPromises()
 visibility.mockReturnValue('hidden');publicApi.announcements.mockResolvedValue([]);window.dispatchEvent(new Event('focus'));await flushPromises();expect(publicApi.announcements).toHaveBeenCalledTimes(1)
 await wrapper.get('button').trigger('click');await flushPromises();expect(publicApi.announcements).toHaveBeenCalledTimes(2);expect(wrapper.find('section').exists()).toBe(false)
})
