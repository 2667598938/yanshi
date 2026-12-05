// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import View from '../src/components/OwnerWorkQueue.vue'
import { ownerOperations } from '../src/api/owner'
vi.mock('../src/api/owner', () => ({ ownerOperations: vi.fn() }))
let wrapper
const feature = { id: 1, feature_label: '资料功能', user: { nickname: '合成用户' }, reason: '学习资料', status: 'pending' }
const resource = { id: 2, title: '资料标题', intro: '测试介绍', url: 'https://example.invalid', revision: 3 }
let pending, available
beforeEach(() => {
  pending = [feature]; available = [resource]; vi.clearAllMocks()
  ownerOperations.mockImplementation(async (path, options) => {
    if (path === '/work-queue') return { queues: [{ key: 'requests', label: '功能申请待审批', count: pending.length }] }
    if (path === '/requests') return pending
    if (path === '/resources') return { items: available, next: null }
    if (path === '/receipts') return { items: [] }
    if (path.includes('/review')) { if (path.startsWith('/requests')) pending = []; else available = []; return { receipt_id: 'actual-receipt' } }
    throw new Error('unexpected path')
  })
})
afterEach(() => wrapper?.unmount())
async function show() { wrapper = mount(View, { props: { token: 'owner-private' } }); await flushPromises() }
it('加载真实待办并把独立 Owner 令牌用于各请求', async () => {
  await show(); expect(wrapper.text()).toContain('功能申请待审批：1'); expect(wrapper.text()).toContain('资料标题')
  expect(ownerOperations.mock.calls.every(([, options]) => options.token === 'owner-private')).toBe(true)
  expect(wrapper.html()).not.toContain('owner-private')
})
it('失败不能冒充没有待办，其他成功面板仍可用', async () => {
  const original = ownerOperations.getMockImplementation()
  ownerOperations.mockImplementation((path, options) => path === '/requests' ? Promise.reject(new Error('连接失败')) : original(path, options))
  await show(); expect(wrapper.text()).toContain('功能申请尚未读取成功'); expect(wrapper.text()).not.toContain('暂无待审批功能申请')
  expect(wrapper.text()).toContain('资料标题'); expect(wrapper.get('[role=alert]').text()).toContain('功能申请：连接失败')
})
it('审批成功显示真实回执，刷新后从待办中移除', async () => {
  await show(); await wrapper.findAll('form')[0].trigger('submit'); await flushPromises()
  expect(wrapper.text()).toContain('功能审批已处理，回执：actual-receipt')
  expect(wrapper.text()).toContain('暂无待审批功能申请')
  expect(ownerOperations.mock.calls.some(([path, options]) => path === '/requests/1/review' && options.body.action === 'approve')).toBe(true)
})
it('失败保留处理说明，允许刷新和重试', async () => {
  await show(); await wrapper.get('#request-action-1').setValue('reject'); await wrapper.get('#request-note-1').setValue('请补充完整理由')
  const original = ownerOperations.getMockImplementation()
  ownerOperations.mockImplementation((path, options) => path.endsWith('/review') ? Promise.reject(new Error('近期二次验证已过期')) : original(path, options))
  await wrapper.findAll('form')[0].trigger('submit'); await flushPromises()
  expect(wrapper.get('#request-note-1').element.value).toBe('请补充完整理由')
  expect(wrapper.get('[role=alert]').text()).toContain('近期二次验证已过期')
})
it('资料审核提交读取到的 revision，不能用旧版覆盖新内容', async () => {
  await show(); await wrapper.findAll('form')[1].trigger('submit'); await flushPromises()
  expect(ownerOperations.mock.calls.some(([path, options]) => path === '/resources/2/review' && options.body.expected_revision === 3)).toBe(true)
  expect(wrapper.text()).toContain('资料审核已处理，回执：actual-receipt')
})
it('离开页面取消在途请求，迟到结果不能写入界面', async () => {
  let resolve
  ownerOperations.mockImplementation(() => new Promise(r => { resolve = r }))
  wrapper = mount(View, { props: { token: 'owner-private' } }); await flushPromises()
  const signal = ownerOperations.mock.calls[0][1].signal
  wrapper.unmount(); expect(signal.aborted).toBe(true); resolve({ items: [] }); await flushPromises()
})
it('待办直达真实处理位置，未知模块明确待迁移而不生成任意链接',async()=>{
 const original=ownerOperations.getMockImplementation();ownerOperations.mockImplementation((path,options)=>path==='/work-queue'?Promise.resolve({queues:[{key:'requests',label:'功能申请待审批',count:1},{key:'inspirations',label:'励志投稿待审核',count:2},{key:'failed_emails',label:'通知邮件发送失败',count:3},{key:'unknown',label:'未来模块',count:4}]}):original(path,options))
 await show();await wrapper.findAll('button').find(b=>b.text().includes('励志投稿待审核')).trigger('click');await wrapper.findAll('button').find(b=>b.text().includes('通知邮件发送失败')).trigger('click');await wrapper.findAll('button').find(b=>b.text().includes('功能申请待审批')).trigger('click')
 expect(wrapper.emitted('navigate')).toEqual([[{panel:'inspirations'}],[{panel:'email'}],[{panel:'work',anchor:'owner-feature-requests'}]])
 expect(wrapper.text()).toContain('未来模块：4 · 处理入口待迁移')
})
it('更早回执按服务器游标读取、去重，失败保留旧回执可重试',async()=>{
 const original=ownerOperations.getMockImplementation();ownerOperations.mockImplementation((path,options)=>path==='/receipts'?Promise.resolve({items:[{id:'r2',action:'owner.member.ban',target_user_id:7,created_at:'synthetic-time'}],next:'r2'}):original(path,options));await show()
 ownerOperations.mockRejectedValueOnce(new Error('连接中断'));await wrapper.findAll('button').find(b=>b.text()==='读取更早回执').trigger('click');await flushPromises();expect(wrapper.text()).toContain('已读回执保留');expect(wrapper.text()).toContain('回执 r2')
 ownerOperations.mockResolvedValueOnce({items:[{id:'r2'},{id:'r1',action:'owner.announcement.create'}],next:null});await wrapper.findAll('button').find(b=>b.text()==='读取更早回执').trigger('click');await flushPromises()
 expect(ownerOperations.mock.calls.at(-1)[0]).toBe('/receipts?before=r2');expect(wrapper.findAll('.owner-receipts li')).toHaveLength(2);expect(wrapper.text()).toContain('学习账号 #7');expect(wrapper.text()).toContain('公告发布')
 expect(wrapper.findAll('button').some(b=>b.text()==='读取更早回执')).toBe(false)
})
it('刷新新列表后忽略迟到的旧游标结果',async()=>{
 const original=ownerOperations.getMockImplementation();let resolve
 ownerOperations.mockImplementation((path,options)=>path==='/receipts'?Promise.resolve({items:[{id:'old'}],next:'old'}):original(path,options));await show()
 ownerOperations.mockImplementationOnce(()=>new Promise(r=>{resolve=r}));await wrapper.findAll('button').find(b=>b.text()==='读取更早回执').trigger('click');await flushPromises()
 ownerOperations.mockImplementation((path,options)=>path==='/receipts'?Promise.resolve({items:[{id:'fresh'}],next:null}):original(path,options));await wrapper.findAll('button').find(b=>b.text()==='刷新待办').trigger('click');await flushPromises()
 resolve({items:[{id:'late'}],next:'late'});await flushPromises();expect(wrapper.text()).toContain('回执 fresh');expect(wrapper.text()).not.toContain('回执 late');expect(wrapper.text()).not.toContain('回执 old')
})
it('读取或处理发现 Owner 真正失效时通知父页，不把403当作退出',async()=>{
 ownerOperations.mockRejectedValueOnce(Object.assign(new Error('已撤权'),{status:401}));await show();expect(wrapper.emitted('session-invalid')).toHaveLength(1)
 wrapper.unmount();ownerOperations.mockImplementation(async path=>path==='/requests'?[feature]:path==='/work-queue'?{queues:[]}:path.endsWith('/review')?Promise.reject(Object.assign(new Error('已撤权'),{status:401})):{items:[]});await show();await wrapper.findAll('form')[0].trigger('submit');await flushPromises();expect(wrapper.emitted('session-invalid')).toHaveLength(1)
})
