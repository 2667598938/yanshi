import { it, expect } from 'vitest'
import { fmtMinutes } from '../src/utils/date'

// 回归：不足 10 分钟保留一位小数，不足 30 秒的记录不再被四舍五入成“0 分钟”。
// 覆盖热力图日明细、番茄钟最近记录与饼图中心/图例三处同一口径。
it('fmtMinutes：6 秒专注写 0.1 分钟，不写 0 分钟', () => {
  expect(fmtMinutes(6 / 60)).toBe('0.1 分钟')
  expect(fmtMinutes(0)).toBe('0 分钟')
  expect(fmtMinutes(0.04)).toBe('0 分钟')
  expect(fmtMinutes(9.4)).toBe('9.4 分钟')
  expect(fmtMinutes(9.96)).toBe('10 分钟')
  expect(fmtMinutes(25.4)).toBe('25 分钟')
  expect(fmtMinutes(60)).toBe('1 小时')
  expect(fmtMinutes(100)).toBe('1 小时 40 分')
})
