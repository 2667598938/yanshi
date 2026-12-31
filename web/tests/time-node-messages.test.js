// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { nextTick, reactive } from 'vue'
import { beforeEach, expect, it, vi } from 'vitest'
import TimeNodesHome from '../src/components/TimeNodesHome.vue'

const auth = reactive({ user: null })
const nodes = reactive({ list: [], load: vi.fn().mockResolvedValue() })
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => auth }))
vi.mock('../src/stores/clock', () => ({ useClockStore: () => ({ today: '2027-01-01' }) }))
vi.mock('../src/stores/timeNodes', () => ({ useTimeNodesStore: () => nodes }))

const home = () => mount(TimeNodesHome, { global: { stubs: { RouterLink: true } } })
beforeEach(() => {
  auth.user = { id: 1, custom_motto: '' }
  nodes.list = ['初试', '复试', '仅自己管理'].map((name, i) => ({
    id: name,
    value: { node_name: name, target_date: '2027-02-01', show_on_home: i !== 2, custom_msg: '' },
  }))
})

it('进入首页时换句，页面内更新不轮换，节点寄语只替换自己的句子', async () => {
  const first = home()
  const lines = () => first.findAll('.time-node p').map((p) => p.text())
  const initial = lines()
  expect(initial).toHaveLength(2)
  expect(initial[0]).toBeTruthy()
  expect(initial[0]).not.toBe(initial[1])
  nodes.list[1].value.custom_msg = '记得带证件'
  nodes.list[2].value.custom_msg = '不在首页显示'
  await nextTick()
  expect(lines()).toEqual([initial[0], '记得带证件'])
  expect(first.text()).not.toContain('不在首页显示')
  nodes.list[1].value.custom_msg = '   '
  await nextTick()
  expect(lines()).toEqual(initial)
  first.unmount()
  const reopened = home()
  expect(reopened.get('.time-node p').text()).not.toBe(initial[0])
  reopened.unmount()
})

it('个人长寄语独立展示且按账号清空，没有可见节点也保留入口', async () => {
  const motto = '坚持'.repeat(248) + '\n加油'
  auth.user.custom_motto = motto
  nodes.list[0].value.custom_msg = '节点专属'
  const w = home()
  expect(w.get('.personal-motto').text()).toBe(motto)
  expect(w.get('.time-node p').text()).toBe('节点专属')
  expect(w.find('.time-node .personal-motto').exists()).toBe(false)
  nodes.list = []
  await nextTick()
  expect(w.get('.personal-motto').text()).toBe(motto)
  auth.user = { id: 2, custom_motto: '<b>另一个账号</b>' }
  await nextTick()
  expect(w.text()).not.toContain('坚持')
  expect(w.get('.personal-motto').text()).toBe('<b>另一个账号</b>')
  expect(w.find('b').exists()).toBe(false)
  auth.user.custom_motto = ''
  await nextTick()
  expect(w.find('.time-nodes').exists()).toBe(false)
  w.unmount()
})
