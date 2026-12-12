// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, expect, it } from 'vitest'
import { activateAccount, activeAccountId, db } from '../src/db'
import { useClockStore } from '../src/stores/clock'
import { useSubjectsStore } from '../src/stores/subjects'
import { useTimerStore } from '../src/stores/timer'
import StatsView from '../src/views/StatsView.vue'

const accountId = 731
const today = '2026-12-06'
const unknownRows = [
  { id: 'unmatched', actualSec: 1200, subjectId: 'missing' },
  { id: 'unassigned', actualSec: 600 },
]
const excludedRows = [
  { id: 'conflict', actualSec: 3600, subjectId: 'math', conflict_flag: true },
  { id: 'invalid', actualSec: 1800, validation_issue: '时间证据无效' },
]
let wrapper

async function openStats(rows) {
  await activateAccount(accountId)
  await db.subjects.bulkAdd([
    { id: 'math', name: '数学', color: '#2563eb', archived: 0, order: 0 },
    { id: 'old', name: '历史科目', color: '#64748b', archived: 1, order: 1 },
  ])
  await db.sessions.bulkAdd(
    [...rows, ...excludedRows].map((row) => ({ date: today, status: 'done', ...row })),
  )
  const pinia = createPinia()
  setActivePinia(pinia)
  useClockStore(pinia).today = today
  await useSubjectsStore(pinia).load()
  await useTimerStore(pinia).load()

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/stats', component: StatsView },
      { path: '/:pathMatch(.*)*', component: { template: '<div />' } },
    ],
  })
  await router.push('/stats')
  wrapper = mount(StatsView, { global: { plugins: [pinia, router] } })
}

function subjectShares() {
  return wrapper
    .findAll('.subj-row')
    .map((row) => [row.get('.subj-name').text(), row.get('.subj-val').text()])
}

function daySubjects() {
  return wrapper
    .findAll('.day-detail .dd-sub')
    .map((row) => [row.get('.dd-subj-name').text(), row.get('.dd-subj-min').text()])
}

afterEach(async () => {
  wrapper?.unmount()
  wrapper = undefined
  if (activeAccountId() === accountId) {
    await db.delete()
    await activateAccount(null)
  }
})

it('科目占比保留归档科目，把失配和缺科目时长归到同一个未分类行', async () => {
  await openStats([
    { id: 'active', actualSec: 900, subjectId: 'math' },
    { id: 'archived', actualSec: 900, subjectId: 'old', status: 'quit' },
    ...unknownRows,
  ])

  expect(useTimerStore().totalMin).toBe(60)
  expect(subjectShares()).toEqual([
    ['未分类', '30 分钟 · 50%'],
    ['数学', '15 分钟 · 25%'],
    ['历史科目', '15 分钟 · 25%'],
  ])
  expect(wrapper.get('.dd-sum').text()).toBe('1 小时 · 4 次专注')
  expect(daySubjects()).toEqual([
    ['未分类', '30 分钟'],
    ['数学', '15 分钟'],
    ['历史科目', '15 分钟'],
  ])
  const sessions = await db.sessions.orderBy('id').toArray()
  expect(sessions.find((row) => row.id === 'unmatched')).toMatchObject({
    subjectId: 'missing',
    date: today,
  })
  expect(sessions.find((row) => row.id === 'unassigned').subjectId).toBeUndefined()
  expect(await db.outbox.count()).toBe(0)
})

it('全部有效专注都未分类时仍显示科目占比', async () => {
  await openStats(unknownRows)
  expect(useTimerStore().totalMin).toBe(30)
  expect(subjectShares()).toEqual([['未分类', '30 分钟 · 100%']])
  expect(wrapper.get('.dd-sum').text()).toBe('30 分钟 · 2 次专注')
  expect(daySubjects()).toEqual([['未分类', '30 分钟']])
  expect(wrapper.find('.dd-empty').exists()).toBe(false)

  const week = wrapper
    .findAll('#stats-heatmap .seg button')
    .find((button) => button.text() === '周')
  await week.trigger('click')
  const yesterday = wrapper
    .findAll('.hm-week .wk-cell')
    .find((cell) => cell.get('.wk-date').text() === '12/05')
  await yesterday.trigger('click')
  expect(wrapper.get('.dd-date').text()).toContain('2026/12/05')
  expect(wrapper.get('.dd-sum').text()).toBe('0 分钟 · 0 次专注')
  expect(wrapper.get('.dd-empty').text()).toBe('这一天没有专注记录')
})

it('a positive sub-minute weekly personal total is not labeled zero', async () => {
  await openStats([{ id: 'short-personal', actualSec: 15, status: 'quit' }])
  expect(wrapper.get('#stats-overview .tri-num').text()).toBe('不足 1 分钟')
})
