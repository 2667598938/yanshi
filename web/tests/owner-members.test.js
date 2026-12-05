// @vitest-environment happy-dom
import { mount,flushPromises } from '@vue/test-utils'
import { beforeEach,afterEach,it,expect,vi } from 'vitest'
import View from '../src/components/OwnerMembers.vue'
import { ownerOperations } from '../src/api/owner'
vi.mock('../src/api/owner',()=>({ownerOperations:vi.fn()}))
let wrapper,row
beforeEach(()=>{vi.clearAllMocks();row={id:2,nickname:'合成账号',email_hint:'***@example.invalid',status:'active',role_label:'学习账号',can_manage:true,revision:'r1'};ownerOperations.mockImplementation(async(path)=>path.endsWith('/actions')?{receipt_id:'member-r'}:{items:[row],next_after_id:null})})
afterEach(()=>wrapper?.unmount())
async function show(){wrapper=mount(View,{props:{token:'owner-private',drafts:{}}});await flushPromises()}
async function choose(){await wrapper.findAll('button').find(b=>b.text()==='处理账号 #2').trigger('click')}
it('读取失败不能显示零账号，支持平台编号和邮箱查询',async()=>{
 ownerOperations.mockRejectedValueOnce(new Error('连接失败'));await show();expect(wrapper.text()).toContain('账号列表尚未读取成功');expect(wrapper.text()).not.toContain('没有匹配的账号')
 await wrapper.get('#owner-member-query').setValue('target@example.invalid');await wrapper.get('.member-search').trigger('submit');await flushPromises()
 expect(new URL('http://fixture'+ownerOperations.mock.calls.at(-1)[0]).searchParams.get('q')).toBe('target@example.invalid')
 expect(wrapper.text()).toContain('***@example.invalid');expect(wrapper.html()).not.toContain('owner-private')
})
it('需明确确认目标和会话影响，提交原版本、原因及限定动作',async()=>{
 await show();await choose();await wrapper.get('#owner-member-reason').setValue('合成封禁原因完整');await wrapper.get('.member-action').trigger('submit');await flushPromises()
 expect(ownerOperations.mock.calls.filter(([p])=>p.endsWith('/actions'))).toHaveLength(0)
 await wrapper.get('.member-action input[type=checkbox]').setValue(true);await wrapper.get('.member-action').trigger('submit');await flushPromises()
 expect(ownerOperations.mock.calls.find(([p])=>p.endsWith('/actions'))[1].body).toEqual({action:'ban',reason:'合成封禁原因完整',expected_revision:'r1',confirm_sessions:true})
 expect(wrapper.text()).toContain('回执：member-r');expect(wrapper.emitted('processed')).toHaveLength(1)
})
it('版本冲突保留原因，不能冒充封禁成功',async()=>{
 await show();await choose();await wrapper.get('#owner-member-reason').setValue('保留这份操作说明');await wrapper.get('.member-action input[type=checkbox]').setValue(true)
 ownerOperations.mockRejectedValueOnce(new Error('账号状态已变化'));await wrapper.get('.member-action').trigger('submit');await flushPromises()
 expect(wrapper.get('#owner-member-reason').element.value).toBe('保留这份操作说明');expect(wrapper.get('[role=alert]').text()).toContain('账号状态已变化');expect(wrapper.emitted('processed')).toBeUndefined()
})
it('重新查找立即取消旧目标确认，迟到读取前不能执行旧操作',async()=>{
 await show();await choose();await wrapper.get('.member-action input[type=checkbox]').setValue(true)
 let resolve;ownerOperations.mockImplementationOnce(()=>new Promise(r=>{resolve=r}));await wrapper.get('.member-search').trigger('submit');await flushPromises()
 expect(wrapper.find('.member-action').exists()).toBe(false)
 resolve({items:[row],next_after_id:null});await flushPromises();await choose()
 expect(wrapper.get('.member-action input[type=checkbox]').element.checked).toBe(false)
})
it('旧后台和注销账号仅显示只读状态，不出现处理按钮',async()=>{
 row={...row,can_manage:false,role_label:'旧后台身份（只读）'};await show()
 expect(wrapper.findAll('button').some(b=>b.text()==='处理账号 #2')).toBe(false)
 expect(wrapper.text()).toContain('只读')
})
it('真正失效通知父页，离页中止并忽略迟到结果',async()=>{
 ownerOperations.mockRejectedValueOnce(Object.assign(new Error('会话失效'),{status:401}));await show();expect(wrapper.emitted('session-invalid')).toHaveLength(1)
 let resolve;ownerOperations.mockImplementationOnce(()=>new Promise(r=>{resolve=r}));await wrapper.get('.member-search').trigger('submit');await flushPromises()
 const signal=ownerOperations.mock.calls.at(-1)[1].signal;wrapper.unmount();expect(signal.aborted).toBe(true);resolve({items:[row]});await flushPromises()
})
