// @vitest-environment happy-dom
import { readFileSync } from 'node:fs'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { it, expect, vi } from 'vitest'
import TimeNodesHome from '../src/components/TimeNodesHome.vue'
import { useTimeNodesStore } from '../src/stores/timeNodes'

it.each(['profile', 'nodes'])('时间节点顺序 %s', first => {
  const { personal, rows } = JSON.parse(readFileSync(`../server/${first}-first.json`, 'utf8'))
  const pinia = createPinia()
  setActivePinia(pinia)
  const nodes = useTimeNodesStore()
  vi.spyOn(nodes, 'load').mockResolvedValue()
  nodes.list = rows.map(({ id, _rev, ...value }) => ({ id, _rev, value }))
  const wrapper = mount(TimeNodesHome, {
    props: { primaryExamDate: personal },
    global: { plugins: [pinia], stubs: { RouterLink: true } },
  })
  try {
    const shown = wrapper.findAll('article').map(row => [
      row.get('h3').text(), row.get('time').attributes('datetime'),
    ])
    expect(shown).toEqual(first === 'nodes'
      ? [['考研初试', '2027-12-25'], ['初试出分', '2028-02-20'], ['模拟考', '2028-05-01']]
      : [['模拟考', '2028-05-01'], ['初试出分', '2029-02-20']])
  } finally {
    wrapper.unmount()
    vi.restoreAllMocks()
  }
})
