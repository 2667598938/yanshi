// @vitest-environment happy-dom
import { mount,flushPromises } from '@vue/test-utils'
import { ref } from 'vue'
import { it,expect,vi,beforeEach,afterEach } from 'vitest'
import View from '../src/components/OwnerAnnouncements.vue'
import { ownerOperations } from '../src/api/owner'
vi.mock('../src/api/owner',()=>({ownerOperations:vi.fn()}))
let wrapper,row,drafts
beforeEach(()=>{vi.clearAllMocks();drafts=ref({});row={id:5,content:'原公开正文',is_active:true,revision:1};ownerOperations.mockImplementation(async(p,o)=>o.body?{receipt_id:'publish-r',result:{}}:{items:[{...row}],next_before_id:null})})
afterEach(()=>wrapper?.unmount())
async function show(){wrapper=mount(View,{props:{token:'owner-private',drafts:drafts.value}});await flushPromises()}
async function fill(){await wrapper.get('#owner-announcement-content').setValue('<script>绝不能执行</script>');await wrapper.get('#owner-announcement-reason').setValue('合成发布原因完整')}
async function preview(){await wrapper.findAll('button').find(b=>b.text()==='预览公开效果').trigger('click');await wrapper.get('.announcement-form input[type=checkbox]').setValue(true)}
it('必须预览并确认，使用纯文本和稳定请求号，成功获得回执',async()=>{
 await show();await fill();await wrapper.get('form').trigger('submit');expect(ownerOperations.mock.calls.filter(([,o])=>o.body)).toHaveLength(0)
 await preview();expect(wrapper.find('.announcement-preview script').exists()).toBe(false);expect(wrapper.get('.announcement-preview').text()).toContain('<script>绝不能执行</script>')
 await wrapper.get('form').trigger('submit');await flushPromises();const body=ownerOperations.mock.calls.find(([,o])=>o.body)[1].body
 expect(body).toMatchObject({content:'<script>绝不能执行</script>',confirm_exposure:true,reason:'合成发布原因完整'});expect(body.client_request_id).toMatch(/^[a-f0-9]{32}$/)
 expect(wrapper.text()).toContain('回执：publish-r');expect(wrapper.emitted('processed')).toHaveLength(1);expect(wrapper.html()).not.toContain('owner-private')
})
it('提交结果未知时保留同一个请求号供安全重试，编辑正文取消预览和确认',async()=>{
 await show();await fill();await preview();ownerOperations.mockRejectedValueOnce(new Error('连接中断'));await wrapper.get('form').trigger('submit');await flushPromises()
 const first=ownerOperations.mock.calls.find(([,o])=>o.body)[1].body.client_request_id
 await wrapper.get('form').trigger('submit');await flushPromises();expect(ownerOperations.mock.calls.filter(([,o])=>o.body).at(-1)[1].body.client_request_id).toBe(first)
 await fill();await preview();await wrapper.get('#owner-announcement-content').setValue('改了正文');expect(wrapper.find('.announcement-preview').exists()).toBe(false);expect(wrapper.get('input[type=checkbox]').element.checked).toBe(false)
})
it('刷新后的旧草稿必须明确对比新版本，不静默覆盖',async()=>{
 await show();await wrapper.findAll('button').find(b=>b.text()==='修改公告 #5').trigger('click');await wrapper.get('#owner-announcement-content').setValue('我保留的草稿')
 row.revision=2;row.content='他人新正文';await wrapper.findAll('button').find(b=>b.text()==='刷新公告').trigger('click');await flushPromises();await wrapper.findAll('button').find(b=>b.text()==='修改公告 #5').trigger('click')
 expect(wrapper.text()).toContain('草稿基于旧版本');expect(wrapper.get('#owner-announcement-content').element.value).toBe('我保留的草稿')
 await wrapper.findAll('button').find(b=>b.text()==='已对比最新公告，保留草稿继续编辑').trigger('click');await wrapper.get('#owner-announcement-reason').setValue('对比后继续修改');await preview();await wrapper.get('form').trigger('submit');await flushPromises()
 expect(ownerOperations.mock.calls.find(([,o])=>o.body)[1].body.expected_revision).toBe(2)
})
it('读取失败不冒充零条公告，失效通知父页，离页中止',async()=>{
 ownerOperations.mockRejectedValueOnce(Object.assign(new Error('过期'),{status:401}));await show();expect(wrapper.text()).toContain('公告尚未读取成功');expect(wrapper.text()).not.toContain('暂无公告');expect(wrapper.emitted('session-invalid')).toHaveLength(1)
 const signal=ownerOperations.mock.calls[0][1].signal;wrapper.unmount();expect(signal.aborted).toBe(true)
})
