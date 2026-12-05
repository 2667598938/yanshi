// @vitest-environment happy-dom
import { mount,flushPromises } from '@vue/test-utils'
import { beforeEach,afterEach,it,expect,vi } from 'vitest'
import View from '../src/components/OwnerContentImage.vue'
import { ownerInspirationImage } from '../src/api/owner'
vi.mock('../src/api/owner',()=>({ownerInspirationImage:vi.fn()}))
const NativeURL=URL
let wrapper,create,revoke
beforeEach(()=>{vi.clearAllMocks();let sequence=0;create=vi.fn(()=>`blob:synthetic-${++sequence}`);revoke=vi.fn();class MockURL extends NativeURL{};MockURL.createObjectURL=create;MockURL.revokeObjectURL=revoke;vi.stubGlobal('URL',MockURL);ownerInspirationImage.mockResolvedValue(new Blob(['synthetic'],{type:'image/jpeg'}))})
afterEach(()=>{wrapper?.unmount();vi.unstubAllGlobals()})
async function show(){wrapper=mount(View,{props:{id:1,token:'owner-private',revision:'r1'}});await flushPromises()}
it('按投稿和独立 Owner token 读取，只在实际 load 后允许通过',async()=>{
 await show();expect(ownerInspirationImage.mock.calls[0].slice(0,2)).toEqual([1,'owner-private'])
 expect(wrapper.emitted('loaded')).toBeUndefined();const image=wrapper.get('img');Object.defineProperty(image.element,'currentSrc',{value:image.attributes('src'),configurable:true});await image.trigger('load')
 expect(wrapper.emitted('loaded')).toHaveLength(1);expect(wrapper.html()).not.toContain('owner-private')
})
it('版本切换取消旧请求、回收 blob，旧图事件不能通过新审核',async()=>{
 await show();const old=wrapper.get('img');Object.defineProperty(old.element,'currentSrc',{value:old.attributes('src'),configurable:true})
 let resolve;ownerInspirationImage.mockImplementationOnce(()=>new Promise(r=>{resolve=r}))
 await wrapper.setProps({revision:'r2'});await flushPromises();expect(revoke).toHaveBeenCalledWith('blob:synthetic-1')
 await old.trigger('load');expect(wrapper.emitted('loaded')).toBeUndefined()
 resolve(new Blob(['new']));await flushPromises();expect(create).toHaveBeenCalledTimes(2)
 wrapper.unmount();expect(revoke).toHaveBeenCalledWith('blob:synthetic-2')
})
it('读取失败不绕回普通用户接口，失效会话通知父页',async()=>{
 ownerInspirationImage.mockRejectedValueOnce(Object.assign(new Error('会话已失效'),{status:401}));await show()
 expect(wrapper.get('[role=alert]').text()).toContain('会话已失效');expect(wrapper.emitted('session-invalid')).toHaveLength(1)
 expect(wrapper.find('img').exists()).toBe(false)
})
it('离页后迟到字节不生成或保留 blob',async()=>{
 let resolve;ownerInspirationImage.mockImplementationOnce(()=>new Promise(r=>{resolve=r}));await show()
 const signal=ownerInspirationImage.mock.calls[0][2];wrapper.unmount();expect(signal.aborted).toBe(true)
 resolve(new Blob(['late']));await flushPromises();expect(create).not.toHaveBeenCalled()
})
