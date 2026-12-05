// @vitest-environment happy-dom
import { mount,flushPromises } from '@vue/test-utils'
import { reactive } from 'vue'
import { beforeEach,afterEach,it,expect,vi } from 'vitest'
import View from '../src/components/EmailVerification.vue'
import { authApi } from '../src/api'
const state=vi.hoisted(()=>({auth:null}))
vi.mock('../src/stores/auth',()=>({useAuthStore:()=>state.auth}))
vi.mock('../src/api',()=>({authApi:{emailVerification:vi.fn(),sendEmailVerification:vi.fn(),verifyEmail:vi.fn()}}))
let wrapper
beforeEach(()=>{vi.clearAllMocks();state.auth=reactive({user:{id:1}});authApi.emailVerification.mockResolvedValue({email_hint:'***@example.invalid',verified:false});authApi.sendEmailVerification.mockResolvedValue({sent:true,email_hint:'***@example.invalid'});authApi.verifyEmail.mockResolvedValue({email_hint:'***@example.invalid',verified:true})})
afterEach(()=>wrapper?.unmount())
async function show(){wrapper=mount(View);await flushPromises()}
async function send(){await wrapper.get('#email-proof-password').setValue('SyntheticMember2028');await wrapper.get('.email-proof-send').trigger('submit');await flushPromises()}
it('读取失败不冒充未验证或已验证，提供重试',async()=>{
 authApi.emailVerification.mockRejectedValueOnce(new Error('网络中断'));await show();expect(wrapper.text()).toContain('邮箱验证状态尚未读取成功');expect(wrapper.text()).not.toContain('尚无当前邮箱验证记录');expect(wrapper.find('form').exists()).toBe(false)
 await wrapper.get('button').trigger('click');await flushPromises();expect(wrapper.text()).toContain('尚无当前邮箱验证记录')
})
it('只提交密码与验证码，不接受输入新邮箱，成功后展示持久状态',async()=>{
 await show();await send();expect(authApi.sendEmailVerification).toHaveBeenCalledWith('SyntheticMember2028');expect(wrapper.get('#email-proof-password').element.value).toBe('');expect(wrapper.find('input[type=email]').exists()).toBe(false)
 await wrapper.get('#email-proof-code').setValue('123456');await wrapper.get('.email-proof-confirm').trigger('submit');await flushPromises();expect(authApi.verifyEmail).toHaveBeenCalledWith('123456');expect(wrapper.text()).toContain('已有当前邮箱验证记录');expect(wrapper.find('form').exists()).toBe(false);expect(wrapper.html()).not.toContain('SyntheticMember2028');expect(wrapper.html()).not.toContain('123456')
})
it('发送失败不展示成功，错误验证码清空后仍可重试',async()=>{
 await show();authApi.sendEmailVerification.mockRejectedValueOnce(new Error('无法发送'));await send();expect(wrapper.text()).not.toContain('验证码已提交发送');expect(wrapper.find('.email-proof-confirm').exists()).toBe(false)
 await send();authApi.verifyEmail.mockRejectedValueOnce(new Error('验证码已失效'));await wrapper.get('#email-proof-code').setValue('123456');await wrapper.get('.email-proof-confirm').trigger('submit');await flushPromises();expect(wrapper.get('#email-proof-code').element.value).toBe('');expect(wrapper.text()).toContain('验证码已失效');expect(wrapper.text()).not.toContain('已有当前邮箱验证记录')
})
it('切换账号清除凭据及旧状态，忽略迟到结果',async()=>{
 await show();let resolve;authApi.sendEmailVerification.mockImplementationOnce(()=>new Promise(r=>{resolve=r}));await send();state.auth.user={id:2};await flushPromises();resolve({sent:true,email_hint:'OLD-ACCOUNT'});await flushPromises();expect(wrapper.text()).not.toContain('OLD-ACCOUNT');expect(wrapper.find('.email-proof-confirm').exists()).toBe(false);expect(wrapper.get('#email-proof-password').element.value).toBe('')
})
it('离开页面忽略迟到结果，读取已验证状态不显示验证表单',async()=>{
 authApi.emailVerification.mockResolvedValueOnce({email_hint:'***@example.invalid',verified:true});await show();expect(wrapper.find('form').exists()).toBe(false)
 let resolve;authApi.emailVerification.mockImplementationOnce(()=>new Promise(r=>{resolve=r}));await wrapper.get('button').trigger('click');wrapper.unmount();resolve({verified:false});await flushPromises()
})
it('服务端未确认结果不能伪造已发送或已验证',async()=>{
 await show();authApi.sendEmailVerification.mockResolvedValueOnce({sent:false});await send();expect(wrapper.find('.email-proof-confirm').exists()).toBe(false);expect(wrapper.text()).toContain('发送结果未确认')
 await send();authApi.verifyEmail.mockResolvedValueOnce({verified:false});await wrapper.get('#email-proof-code').setValue('123456');await wrapper.get('.email-proof-confirm').trigger('submit');await flushPromises();expect(wrapper.text()).toContain('验证结果未确认');expect(wrapper.text()).not.toContain('当前账号邮箱已核验。')
})
