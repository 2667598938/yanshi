// @vitest-environment happy-dom
import { mount,flushPromises } from '@vue/test-utils'
import { beforeEach,afterEach,it,expect,vi } from 'vitest'
import View from '../src/components/OwnerInspirationQueue.vue'
import { ownerOperations } from '../src/api/owner'
vi.mock('../src/api/owner',()=>({ownerOperations:vi.fn()}))
vi.mock('../src/components/OwnerContentImage.vue',()=>({default:{props:['id','token','revision'],emits:['loaded','failed','session-invalid'],template:'<button type="button" @click="$emit(\'loaded\')">模拟配图加载完成</button>'}}))
let wrapper,row
beforeEach(()=>{
 vi.clearAllMocks();row={id:1,nickname:'合成作者',content:'投稿原文',status:'pending',status_label:'待审核',has_image:false,can_review:true,can_publish:true,can_takedown:false,revision:'r1'}
 ownerOperations.mockImplementation(async(path,options)=>{
  if(path.includes('/review')||path.includes('/takedown')){row={...row,status:'rejected',can_review:false,can_takedown:false};return{receipt_id:'actual-r'}}
  const status=new URL('http://fixture'+path).searchParams.get('status')
  return{items:status==='all'||status===row.status?[row]:[],next_before_id:null}
 })
})
afterEach(()=>wrapper?.unmount())
async function show(){wrapper=mount(View,{props:{token:'owner-private',drafts:{}}});await flushPromises()}
it('失败不冒充零投稿，文本按文本显示而不执行',async()=>{
 ownerOperations.mockRejectedValueOnce(new Error('连接失败'));await show();expect(wrapper.text()).toContain('投稿队列尚未读取成功')
 expect(wrapper.text()).not.toContain('该状态暂无投稿')
 row.content='<script>unsafe()</script>';await wrapper.findAll('button').find(b=>b.text()==='刷新励志投稿').trigger('click');await flushPromises()
 expect(wrapper.text()).toContain('<script>unsafe()</script>');expect(wrapper.find('script').exists()).toBe(false)
})
it('有配图的通过动作等待实际加载，驳回仍可填写说明',async()=>{
 row.has_image=true;await show()
 let button=wrapper.findAll('button').find(b=>b.text()==='提交投稿审核');expect(button.attributes('disabled')).toBeDefined()
 await wrapper.get('#inspiration-action-1').setValue('reject');expect(button.attributes('disabled')).toBeUndefined()
 await wrapper.get('#inspiration-action-1').setValue('approve')
 await wrapper.findAll('button').find(b=>b.text()==='模拟配图加载完成').trigger('click')
 expect(button.attributes('disabled')).toBeUndefined();expect(wrapper.html()).not.toContain('owner-private')
})
it('审核提交原版本并显示真实回执，刷新后移出待办',async()=>{
 await show();await wrapper.get('form').trigger('submit');await flushPromises()
 expect(ownerOperations.mock.calls.find(([p])=>p.endsWith('/review'))[1].body).toEqual({action:'approve',note:'',expected_revision:'r1'})
 expect(wrapper.text()).toContain('投稿审核已处理，回执：actual-r');expect(wrapper.emitted('processed')).toHaveLength(1)
})
it('版本冲突保留说明，不伪造成功',async()=>{
 await show();await wrapper.get('#inspiration-note-1').setValue('保留审核说明')
 ownerOperations.mockRejectedValueOnce(new Error('投稿已变化'));await wrapper.get('form').trigger('submit');await flushPromises()
 expect(wrapper.get('#inspiration-note-1').element.value).toBe('保留审核说明');expect(wrapper.get('[role=alert]').text()).toBe('投稿已变化')
 expect(wrapper.emitted('processed')).toBeUndefined()
})
it('下架需说明和独立确认，不把审核 action 混入下架请求',async()=>{
 row={...row,status:'approved',status_label:'已通过',can_review:false,can_takedown:true};await show()
 await wrapper.get('#owner-inspiration-status').setValue('approved');await flushPromises()
 await wrapper.get('#inspiration-takedown-1').setValue('合成下架理由完整');await wrapper.get('form').trigger('submit');await flushPromises()
 expect(ownerOperations.mock.calls.filter(([p])=>p.endsWith('/takedown'))).toHaveLength(0)
 await wrapper.get('input[type=checkbox]').setValue(true);await wrapper.get('form').trigger('submit');await flushPromises()
 expect(ownerOperations.mock.calls.find(([p])=>p.endsWith('/takedown'))[1].body).toEqual({note:'合成下架理由完整',expected_revision:'r1'})
 expect(wrapper.text()).toContain('投稿下架已处理，回执：actual-r')
})
it('失效会话通知父页，离页中止在途读取',async()=>{
 ownerOperations.mockRejectedValueOnce(Object.assign(new Error('会话失效'),{status:401}));await show()
 expect(wrapper.emitted('session-invalid')).toHaveLength(1)
 let resolve;ownerOperations.mockImplementationOnce(()=>new Promise(r=>{resolve=r}))
 await wrapper.findAll('button').find(b=>b.text()==='刷新励志投稿').trigger('click');await flushPromises()
 const signal=ownerOperations.mock.calls.at(-1)[1].signal;wrapper.unmount();expect(signal.aborted).toBe(true)
 resolve({items:[row]});await flushPromises()
})
