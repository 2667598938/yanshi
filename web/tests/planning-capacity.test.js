import { describe, expect, it } from 'vitest'
import { dayCapacity, timeRange } from '../src/features/study/utils/planningCapacity'

describe('temporary day capacity', () => {
  it('rejects incomplete, invalid, reversed and zero-length clock ranges', () => {
    for (const [start, end] of [
      ['', '10:00'],
      ['09:60', '10:00'],
      ['23:00', '24:00'],
      ['10:00', '09:00'],
      ['10:00', '10:00'],
    ]) {
      expect(timeRange({ start, end })).toBeNull()
    }
    expect(timeRange({ start: '00:00', end: '00:01' })).toEqual({ start: 0, end: 1 })
  })

  it('clips fixed intervals and subtracts overlapping or touching intervals once', () => {
    const window = { start: 540, end: 900 }
    const fixed = [
      { start: 660, end: 690 },
      { start: 420, end: 550 },
      { start: 600, end: 660 },
      { start: 620, end: 640 },
      { start: 955, end: 975 },
    ]
    expect(dayCapacity(window, fixed, 200, 20)).toEqual({
      free: [
        { start: 550, end: 600 },
        { start: 690, end: 900 },
      ],
      blocked: [
        { start: 540, end: 550 },
        { start: 600, end: 690 },
      ],
      available: 260,
      reserved: 40,
      capacity: 160,
    })
  })

  it('distinguishes an unconfigured budget from zero available minutes', () => {
    const window = { start: 540, end: 900 }
    expect(dayCapacity(window, [], 0, 0).capacity).toBe(360)
    expect(dayCapacity(window, [window], 240, 20).capacity).toBe(0)
    expect(dayCapacity(window, [], 131, 100).capacity).toBe(0)
  })
})
