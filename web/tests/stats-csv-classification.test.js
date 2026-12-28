// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { activateAccount, db } from '../src/platform/db'
import { useClockStore } from '../src/shared/stores/clock'
import { useSubjectsStore } from '../src/features/study/stores/subjects'
import { useTimerStore } from '../src/features/study/stores/timer'
import StatsView from '../src/features/study/pages/StatsView.vue'

let wrapper
afterEach(async () => {
  wrapper?.unmount()
  vi.restoreAllMocks()
  await db.delete()
  await activateAccount(null)
})

it('CSV 保留统计页的科目和学习类型标签，以及当前科目的全部日期', async () => {
  const date = '2026-12-06'
  await activateAccount(749)
  await db.subjects.add({ id: 'old', name: '归档科目', archived: 1, order: 1 })
  const sessions = [
    { id: 'archive', subjectId: 'old', activityType: 'practice', actualSec: 900, note: '归档样例' },
    {
      id: 'unknown',
      subjectId: 'retired-subject',
      activityType: 'retired-type',
      actualSec: 1200,
      note: '失配样例',
    },
    { id: 'missing', actualSec: 600, note: '缺失样例' },
    { id: 'conflict', actualSec: 1200, conflict_flag: true, note: '冲突样例' },
  ]
  await db.sessions.bulkAdd(sessions.map((row) => ({ date, status: 'done', ...row })))
  const pinia = createPinia()
  setActivePinia(pinia)
  useClockStore(pinia).today = date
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
  const url = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:stats-probe')
  const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  expect(wrapper.findAll('.subj-name').map((row) => row.text())).toEqual(['未分类', '归档科目'])
  expect(wrapper.findAll('.type-legend .tl-item').map((item) => item.text())).toEqual([
    '未标注 67%',
    '刷题 33%',
  ])
  await wrapper.get('button[title^="CSV 导出"]').trigger('click')
  expect(click).toHaveBeenCalledOnce()
  const csv = await url.mock.calls[0][0].text()
  expect(csv.split('\r\n')[0]).toBe('\ufeff日期,开始时间,模式,科目,学习类型,时长(分钟),备注')
  expect(csv).toContain('归档科目,刷题,15,归档样例')
  expect(csv).toContain('未分类,未标注,20,失配样例')
  expect(csv).toContain('未分类,未标注,10,缺失样例')
  expect(csv).not.toContain('冲突样例')

  await db.subjects.add({ id: 'math', name: '数学', archived: 0, order: 2 })
  await db.sessions.bulkAdd([
    {
      id: 'archive-yesterday',
      date: '2026-12-05',
      status: 'done',
      subjectId: 'old',
      actualSec: 900,
    },
    {
      id: 'math-recent',
      subjectId: 'math',
      activityType: 'practice',
      date,
      status: 'done',
      actualSec: 600,
      note: '本周样例',
    },
    {
      id: 'math-earlier',
      subjectId: 'math',
      activityType: 'retired-type',
      date: '2026-06-10',
      status: 'done',
      actualSec: 1200,
      note: '旧日期样例',
    },
    {
      id: 'math-invalid',
      subjectId: 'math',
      date,
      status: 'done',
      actualSec: 1200,
      validation_issue: '校验失败',
      note: '筛选内无效样例',
    },
  ])
  useSubjectsStore(pinia).loaded = false
  useTimerStore(pinia).loaded = false
  await useSubjectsStore(pinia).load()
  await useTimerStore(pinia).load()

  await wrapper
    .findAll('#stats-heatmap .fpill')
    .find((b) => b.text() === '数学')
    .trigger('click')
  await wrapper
    .findAll('#stats-heatmap .seg button')
    .find((b) => b.text() === '周')
    .trigger('click')
  const heatmapDay = (label) =>
    wrapper.findAll('.hm-week .wk-cell').find((cell) => cell.get('.wk-date').text() === label)
  const detail = wrapper.get('.day-detail')
  expect(heatmapDay('12/06').get('.wk-min').text()).toBe('10 分钟')
  expect(detail.get('.dd-sum').text()).toBe('10 分钟 · 1 次专注')
  expect(detail.findAll('.dd-subj-name').map((row) => row.text())).toEqual(['数学'])

  await heatmapDay('12/05').trigger('click')
  expect(detail.get('.dd-sum').text()).toBe('0 分钟 · 0 次专注')
  expect(detail.get('.dd-empty').text()).toBe('这一天没有该科目的专注记录')

  await wrapper.get('button[title^="CSV 导出"]').trigger('click')
  const filtered = await url.mock.calls[1][0].text()
  expect(filtered.split('\r\n')).toHaveLength(3)
  expect(filtered).toContain('数学,刷题,10,本周样例')
  expect(filtered).toContain('2026-06-10')
  expect(filtered).toContain('数学,未标注,20,旧日期样例')
  expect(filtered).not.toContain('筛选内无效样例')
  expect(filtered).not.toContain('归档样例')

  await wrapper
    .findAll('#stats-heatmap .fpill')
    .find((b) => b.text() === '全部')
    .trigger('click')
  expect(heatmapDay('12/05').get('.wk-min').text()).toBe('15 分钟')
  expect(detail.get('.dd-sum').text()).toBe('15 分钟 · 1 次专注')
  expect(detail.findAll('.dd-subj-name').map((row) => row.text())).toEqual(['归档科目'])
})
