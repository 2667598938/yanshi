// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi } from 'vitest'
import RecipientPicker from '../src/components/RecipientPicker.vue'
import CampaignStrip from '../src/components/CampaignStrip.vue'
import NoticeBar from '../src/components/NoticeBar.vue'
import { marketingApi, noticeApi } from '../src/api'
vi.mock('../src/api', () => ({
  marketingApi: { campaigns: vi.fn(), event: vi.fn(async () => {}) },
  noticeApi: { active: vi.fn() },
  adminApi: {
    members: async () => [
      { role: 'member', status: 'active', nickname: '李同学', id: 9, email: 'li@example.test' },
      { role: 'member', status: 'disabled', nickname: '已停用', id: 10 },
      { role: 'admin', status: 'active', nickname: '管理员', id: 11 },
    ],
  },
  adminSegmentApi: {
    list: async () => [
      { code: 'readers', name: '读书会', enabled: true },
      { code: 'old', name: '旧组', enabled: false },
    ],
  },
}))
vi.mock('../src/stores/liveEvents', () => ({ useLiveEventsStore: () => ({ noticesSeq: 0 }) }))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ user: { id: 77 } }) }))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))
it('搜昵称或邮箱，只选择启用的普通用户，提交编号，分组只展示名称', async () => {
  const w = mount(RecipientPicker, { props: { audience: 'user' } })
  await flushPromises()
  expect(w.findAll('button')).toHaveLength(1)
  await w.get('input').setValue('li@example')
  await w.get('button').trigger('click')
  expect(w.emitted('update:modelValue')[0]).toEqual(['9'])
  w.unmount()
  const g = mount(RecipientPicker, { props: { audience: 'segment' } })
  await flushPromises()
  expect(g.get('button').text()).toContain('读书会')
  expect(g.text()).not.toContain('readers')
  await g.get('button').trigger('click')
  expect(g.emitted('update:modelValue')[0]).toEqual(['readers'])
  g.unmount()
})
it('会员页只展示能参加的活动，切换页面后不保留已下架的内容', async () => {
  marketingApi.campaigns
    .mockResolvedValueOnce([
      { id: 7, eligible: true, title: '开学礼', reward_type: 'token_units', reward_valid_days: 7 },
      { id: 8, eligible: false, title: '不可见' },
    ])
    .mockResolvedValue([])
  const w = mount(CampaignStrip, {
    props: { placement: 'vip' },
    global: {
      stubs: {
        RouterLink: { props: ['to'], template: '<a :href="to.query.campaign"><slot/></a>' },
      },
    },
  })
  await flushPromises()
  expect(marketingApi.campaigns).toHaveBeenCalledWith('vip')
  expect(w.get('a').attributes('href')).toBe('7')
  expect(w.text()).toContain('额度自发放起有效 7 天')
  expect(w.text()).not.toContain('不可见')
  await w.setProps({ placement: 'me' })
  await flushPromises()
  expect(w.text()).toBe('')
  w.unmount()
})
it('消息中心不重复展示已投递的公告，仅展示的公告可展开', async () => {
  noticeApi.active.mockResolvedValue([
    { id: 1, title: '仅展示', content: '详情', link: '/messages' },
    { id: 2, title: '已投递', message_id: 30 },
  ])
  const w = mount(NoticeBar, { props: { placement: 'message' } })
  await flushPromises()
  expect(w.text()).not.toContain('已投递')
  await w.get('.notice-body').trigger('click')
  expect(w.get('.expanded').text()).toBe('详情')
  w.unmount()
})
