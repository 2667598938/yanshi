import { expect, it } from 'vitest'
import { buildMonthWeeks, buildYearWeeks, filterSessions, periodBounds } from '../src/utils/stats'

it('月份统计包含首尾两天，不因设备时区纳入上月或漏掉月末', () => {
  const bounds = periodBounds('month', '2028-02-20')
  expect(bounds).toEqual({ start: '2028-02-01', end: '2028-02-29' })
  const rows = ['2028-01-31', '2028-02-01', '2028-02-29', '2028-03-01']
    .map(date => ({ date, status: 'done', actualSec: 60 }))
  expect(filterSessions(rows, bounds).map(row => row.date)).toEqual(['2028-02-01', '2028-02-29'])
  expect(periodBounds('month', '2026-12-31')).toEqual({ start: '2026-12-01', end: '2026-12-31' })
})

it('月份热力图覆盖完整闰月，首尾日期的学习时长各归原日', () => {
  const cells = buildMonthWeeks(2028, 1, { '2028-02-01': 10, '2028-02-29': 20 }).flat()
  const month = cells.filter(cell => cell.inMonth)
  expect(month).toHaveLength(29)
  expect(month[0]).toMatchObject({ key: '2028-02-01', min: 10 })
  expect(month.at(-1)).toMatchObject({ key: '2028-02-29', min: 20 })
})

it('年份热力图包含周一的年末，不因设备时区提前结束', () => {
  const cells = buildYearWeeks(2029, { '2029-12-31': 30 }).flat()
  const year = cells.filter(cell => cell.inYear)
  expect(year).toHaveLength(365)
  expect(year[0].key).toBe('2029-01-01')
  expect(year.at(-1)).toMatchObject({ key: '2029-12-31', min: 30 })
})
