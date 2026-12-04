// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { reactive } from 'vue'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import LoginSessions from '../src/components/LoginSessions.vue'
import { authApi } from '../src/api'
const state=vi.hoisted(()=>({auth:null,epoch:0,replace:vi.fn()}))
vi.mock('../src/api',()=>({authApi:{sessions:vi.fn(),revokeSession:vi.fn()}}))
vi.mock('../src/stores/auth',()=>({useAuthStore:()=>state.auth}))
vi.mock('vue-router',()=>({useRouter:()=>({replace:state.replace})}))
vi.mock('../src/db',()=>({localAccountScope:()=>{const epoch=state.epoch;return{assertCurrent(){if(epoch!==state.epoch)throw new Error('账号已切换')}}}}))
const current={id:'a'.repeat(32),label:'Chrome · Android',current:true,created_at:'2026-12-04T01:00:00Z',refreshed_at:'2026-12-04T02:00:00Z'}
const remote={...current,id:'b'.repeat(32),label:'Safari · iPhone',current:false}
const snapshot=(items=[current,remote],extra={})=>({items,total:items.length,page:1,has_more:false,legacy_sessions_may_be_unlisted:true,...extra})
const receipt=row=>({revoked:true,session_id:row.id,current:row.current,label:row.label,revoked_at:'2026-12-04T03:00:00Z'})
let wrapper
beforeEach(()=>{vi.clearAllMocks();state.epoch=0;state.auth=reactive({user:{id:1},finishSessionRevocation:vi.fn(async()=>{state.auth.user=null;state.epoch++;return true})});authApi.sessions.mockResolvedValue(snapshot())})
afterEach(()=>wrapper?.unmount())
async function show(){wrapper=mount(LoginSessions);await flushPromises()}
const click=text=>wrapper.findAll('button').find(b=>b.text()===text).trigger('click')
async function choose(row=remote){await wrapper.get(`button[aria-label="退出${row.current?'当前':''}会话 ${row.label}"]`).trigger('click')}
async function submit(){await wrapper.get('input').setValue('Synthetic2028');await wrapper.get('form').trigger('submit');await flushPromises()}
it('读取失败不显示虚假的零设备，刷新后显示真实会话及旧版覆盖范围',async()=>{
 authApi.sessions.mockRejectedValueOnce(new Error('连接失败'));await show()
 expect(wrapper.get('[role=alert]').text()).toContain('连接失败');expect(wrapper.text()).not.toContain('0 个')
 await click('刷新登录会话');await flushPromises()
 expect(wrapper.text()).toContain('2 个');expect(wrapper.text()).toContain('当前会话');expect(wrapper.text()).toContain('可能尚未包含全部旧会话')
 expect(wrapper.text()).toContain('09:00:00');expect(wrapper.text()).toContain('10:00:00');expect(wrapper.text()).toContain('不代表当前在线')
})
it('分页读取真实下一页，不能用已有页推断设备数量',async()=>{
 authApi.sessions.mockResolvedValueOnce(snapshot([current],{total:21,has_more:true})).mockResolvedValueOnce(snapshot([remote],{page:2,total:21}))
 await show();await click('下一页');await flushPromises()
 expect(authApi.sessions).toHaveBeenLastCalledWith(2);expect(wrapper.text()).toContain('第 2 页');expect(wrapper.text()).toContain('21 个')
 expect(wrapper.findAll('li')).toHaveLength(1)
})
it('密码错误可重试，输入清空且阻止重复提交',async()=>{
 await show();await choose();let reject
 authApi.revokeSession.mockImplementationOnce(()=>new Promise((_,r)=>{reject=r}));await submit()
 expect(wrapper.get('input').element.value).toBe('');expect(wrapper.get('input').attributes('disabled')).toBeDefined()
 await wrapper.get('form').trigger('submit');expect(authApi.revokeSession).toHaveBeenCalledTimes(1)
 reject(new Error('密码错误'));await flushPromises()
 expect(wrapper.get('[role=alert]').text()).toContain('密码错误');expect(wrapper.get('input').attributes('disabled')).toBeUndefined()
 expect(wrapper.html()).not.toContain('Synthetic2028')
})
it('退出另一会话后有真实回执并刷新列表，不退出当前登录',async()=>{
 await show();await choose();authApi.revokeSession.mockResolvedValue(receipt(remote));authApi.sessions.mockResolvedValue(snapshot([current]));await submit()
 expect(authApi.revokeSession).toHaveBeenCalledWith(remote.id,'Synthetic2028')
 expect(wrapper.get('[role=status]').text()).toContain('已退出 Safari · iPhone');expect(wrapper.text()).toContain('11:00:00')
 expect(wrapper.findAll('li')).toHaveLength(1);expect(state.auth.finishSessionRevocation).not.toHaveBeenCalled()
})
it('退出当前会话明确保留学习数据，完成后回登录页',async()=>{
 await show();await choose(current);expect(wrapper.get('form').text()).toContain('本机未同步数据会保留')
 authApi.revokeSession.mockResolvedValue(receipt(current));await submit()
 expect(state.auth.finishSessionRevocation).toHaveBeenCalledTimes(1);expect(state.replace).toHaveBeenCalledWith('/login')
})
it('A 换 B 再换 A，迟到响应不能退出新登录',async()=>{
 await show();await choose(current);let resolve
 authApi.revokeSession.mockImplementationOnce(()=>new Promise(r=>{resolve=r}));await submit()
 state.auth.user={id:2};state.epoch++;state.auth.user={id:1};state.epoch++;await flushPromises()
 resolve(receipt(current));await flushPromises()
 expect(state.auth.finishSessionRevocation).not.toHaveBeenCalled();expect(state.replace).not.toHaveBeenCalled();expect(wrapper.find('form').exists()).toBe(false)
})
it('同账号本地库变化后拒绝迟到操作并解除忙碌',async()=>{
 await show();await choose(current);let resolve
 authApi.revokeSession.mockImplementationOnce(()=>new Promise(r=>{resolve=r}));await submit();state.epoch++
 resolve(receipt(current));await flushPromises()
 expect(state.auth.finishSessionRevocation).not.toHaveBeenCalled();expect(wrapper.get('[role=alert]').text()).toContain('账号已切换')
 expect(wrapper.get('input').attributes('disabled')).toBeUndefined()
})
it('旧账号迟到列表不覆盖新账号，也不泄露设备名称',async()=>{
 let resolve;authApi.sessions.mockImplementationOnce(()=>new Promise(r=>{resolve=r}));wrapper=mount(LoginSessions)
 authApi.sessions.mockResolvedValue(snapshot([current]));state.auth.user={id:2};state.epoch++;await flushPromises()
 resolve(snapshot());await flushPromises();expect(wrapper.text()).not.toContain('Safari · iPhone')
})
it('卸载后迟到的退出结果不能继续登出或跳转',async()=>{
 await show();await choose(current);let resolve
 authApi.revokeSession.mockImplementationOnce(()=>new Promise(r=>{resolve=r}));await submit();wrapper.unmount()
 resolve(receipt(current));await flushPromises();expect(state.auth.finishSessionRevocation).not.toHaveBeenCalled()
})
it('处理成功但列表刷新失败时保留回执，不展示过期计数',async()=>{
 await show();await choose();authApi.revokeSession.mockResolvedValue(receipt(remote));authApi.sessions.mockRejectedValue(new Error('读取失败'));await submit()
 expect(wrapper.get('[role=status]').text()).toContain('已退出');expect(wrapper.get('[role=alert]').text()).toContain('读取失败')
 expect(wrapper.text()).not.toContain('2 个');expect(wrapper.text()).not.toContain('0 个')
})
it('结果指向其他会话时不能当作操作成功',async()=>{
 await show();await choose(current);authApi.revokeSession.mockResolvedValue(receipt(remote));await submit()
 expect(wrapper.get('[role=alert]').text()).toContain('结果未确认');expect(state.auth.finishSessionRevocation).not.toHaveBeenCalled()
})
