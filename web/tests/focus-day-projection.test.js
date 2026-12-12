import { it, expect } from 'vitest'
import { focusDayPolicy, projectFocusDays } from '../src/utils/focusDays'
const t = Date.parse('2026-10-29T23:50:00+08:00'),
  m = 60000
const base = {
  id: 'one',
  focusDay: focusDayPolicy(),
  startedAt: t,
  endedAt: t + 30 * m,
  date: '2026-10-29',
  pauseAccum: 0,
  pauseIntervals: [],
  actualSec: 1800,
}
const seconds = (r) => projectFocusDays(r).buckets.map((b) => b.actualSec)
it('半开跨午夜切日，完成只归结束日；结束正好午夜不制造时长', () => {
  expect(seconds(base)).toEqual([600, 1200])
  expect(projectFocusDays(base).completion).toBe('2026-10-30')
  let exact = { ...base, endedAt: t + 10 * m, actualSec: 600 }
  expect(seconds(exact)).toEqual([600])
  expect(projectFocusDays(exact).completion).toBe('2026-10-30')
})
it('真实暂停跨零点，不知暂停在哪的旧记录不伪造分段；保留旧日', () => {
  const paused = {
    ...base,
    pauseAccum: 10 * m,
    actualSec: 1200,
    pauseIntervals: [[t + 5 * m, t + 15 * m]],
  }
  expect(seconds(paused)).toEqual([300, 900])
  for (const row of [
    { ...paused, pauseIntervals: null },
    { ...base, focusDay: null },
    { ...paused, pauseIntervals: [[t, t + 2 * m]] },
  ]) {
    expect(projectFocusDays(row)).toEqual({
      located: false,
      completion: base.date,
      buckets: [{ date: base.date, actualSec: row.actualSec }],
    })
  }
})
it('候选IANA回拨按真实瞬时求交，两个桶的秒数守恒', () => {
  const row = {
    ...base,
    focusDay: { ...base.focusDay, zone: 'America/New_York' },
    startedAt: Date.parse('2026-10-31T23:50:00-04:00'),
    endedAt: Date.parse('2026-11-01T01:10:00-05:00'),
    actualSec: 8400,
  }
  expect(seconds(row)).toEqual([600, 7800])
  expect(projectFocusDays(row).completion).toBe('2026-11-01')
})
