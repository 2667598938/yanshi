// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import SessionHistory from '../src/components/SessionHistory.vue'

it('按开始时间倒序展示本人记录，显示北京时间跨天、扣暂停后的时长及关联任务', () => {
  const rows = [
    { id: 'early', startedAt: Date.parse('2026-12-04T01:00:00Z'), endedAt: Date.parse('2026-12-04T01:01:00Z'), actualSec: 60, status: 'quit', learningContent: '早间复习' },
    { id: 'late', startedAt: Date.parse('2026-12-04T15:55:00Z'), endedAt: Date.parse('2026-12-04T16:05:00Z'), actualSec: 500, status: 'done', subjectId: 'math', taskId: 'task', learningContent: '极限习题', note: '复查第二题\n明天继续' },
  ]
  const wrapper = mount(SessionHistory, { props: { rows, subjects: { math: { name: '数学' } }, tasks: [{ id: 'task', title: '第一章验收' }] } })
  const first = wrapper.get('li')
  expect(first.text()).toContain('极限习题')
  expect(first.text()).toContain('08:20')
  expect(first.text()).toContain('2026-12-04 23:55 → 2026-12-05 00:05')
  expect(first.text()).toContain('关联任务：第一章验收')
  expect(first.get('.record-note').text()).toBe('复查第二题\n明天继续')
  expect(wrapper.findAll('li')[1].text()).toContain('提前结束')
  expect(rows[0].id).toBe('early')
  wrapper.unmount()
})

it('旧记录缺字段时明确未知，备注作为纯文本，不伪造任务已删除', () => {
  const wrapper = mount(SessionHistory, { props: { rows: [{ id: 'legacy', taskId: 'unknown', note: '<img src=x onerror=alert(1)>', status: 'quit' }] } })
  expect(wrapper.text()).toContain('未填写学习内容')
  expect(wrapper.text()).toContain('时间未知')
  expect(wrapper.text()).toContain('时长未知')
  expect(wrapper.text()).toContain('未知科目')
  expect(wrapper.text()).toContain('已关联任务')
  expect(wrapper.find('img').exists()).toBe(false)
  wrapper.unmount()
})
