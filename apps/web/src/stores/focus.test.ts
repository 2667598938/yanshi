import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick } from 'vue'
import { useFocusStore } from './focus'
import { useSessionStore } from './session'

/**
 * PLAN-05 计时器专项测试（审计 C5-R7 F08）：三模式状态机、时间戳准确时长、
 * 后台节流、暂停恢复、重置、证据唯一标识与幂等消费、输入校验、刷新恢复与
 * 账号隔离、登出清理。全部针对 focus store 的真实状态迁移，不 mock 组件。
 */

const START = Date.UTC(2026, 11, 5, 10, 0, 0)

function setup(userId = 'user-1') {
  const pinia = createPinia()
  setActivePinia(pinia)
  const session = useSessionStore()
  if (userId) {
    session.profile = {
      user_id: userId,
      session_id: 's1',
      absolute_expires_at: '2026-12-06T10:00:00Z',
      idle_expires_at: '2026-12-05T12:00:00Z',
      strength: 'OTP',
      version: '1',
    }
    session.status = 'authenticated'
  }
  const focus = useFocusStore()
  return { session, focus }
}

beforeEach(() => {
  vi.useFakeTimers({ now: START })
  sessionStorage.clear()
})

afterEach(() => {
  vi.clearAllTimers()
  vi.useRealTimers()
})

describe('pomodoro state machine (F01: focus and break are both reachable)', () => {
  it('focus ends naturally at 25 minutes, auto-starts the 5 minute break, and the break returns to focus without fabricating evidence', async () => {
    const { focus } = setup()
    expect(focus.start()).toBeTruthy()
    expect(focus.pomodoroPhase).toBe('focus')
    expect(focus.running).toBe(true)

    vi.advanceTimersByTime(25 * 60 * 1000)

    // Focus segment completed: exact target seconds, evidence recorded.
    expect(focus.evidence).not.toBeNull()
    expect(focus.evidence!.seconds).toBe(25 * 60)
    expect(focus.evidence!.phase).toBe('focus')
    expect(focus.cycles).toBe(1)

    // The break started by itself and is running.
    expect(focus.pomodoroPhase).toBe('break')
    expect(focus.running).toBe(true)
    expect(focus.targetSeconds).toBe(5 * 60)

    vi.advanceTimersByTime(5 * 60 * 1000)

    // Break finished: back to focus, NOT running, and no break evidence.
    expect(focus.pomodoroPhase).toBe('focus')
    expect(focus.running).toBe(false)
    expect(focus.evidence!.seconds).toBe(25 * 60)
  })

  it('a manually ended focus segment produces exact elapsed seconds and stays in focus phase', () => {
    const { focus } = setup()
    focus.start()
    vi.setSystemTime(START + 120_000)
    const evidence = focus.endSegment()
    expect(evidence).not.toBeNull()
    expect(evidence!.seconds).toBe(120)
    expect(focus.pomodoroPhase).toBe('focus')
    expect(focus.running).toBe(false)
  })

  it('ending or skipping the break produces no evidence and returns to focus', () => {
    const { focus } = setup()
    focus.start()
    vi.advanceTimersByTime(25 * 60 * 1000)
    expect(focus.pomodoroPhase).toBe('break')

    expect(focus.endSegment()).toBeNull()
    expect(focus.evidence!.seconds).toBe(25 * 60)
    expect(focus.pomodoroPhase).toBe('focus')

    // skipBreak from an active break
    focus.start() // starts focus again
    vi.advanceTimersByTime(25 * 60 * 1000)
    expect(focus.pomodoroPhase).toBe('break')
    focus.skipBreak()
    expect(focus.pomodoroPhase).toBe('focus')
    expect(focus.running).toBe(false)
  })

  it('the break can be paused and resumed like the focus phase', () => {
    const { focus } = setup()
    focus.start()
    vi.advanceTimersByTime(25 * 60 * 1000)
    expect(focus.pomodoroPhase).toBe('break')

    vi.setSystemTime(START + 25 * 60 * 1000 + 60_000)
    focus.pause()
    expect(focus.running).toBe(false)

    vi.setSystemTime(START + 25 * 60 * 1000 + 600_000) // long pause does not count
    focus.start()
    expect(focus.running).toBe(true)
    expect(focus.pomodoroPhase).toBe('break')
    expect(focus.currentElapsedSeconds()).toBe(60)
  })
})

describe('timestamp-based accuracy (F02: throttled callbacks and sleep lose nothing)', () => {
  it('elapsed seconds come from wall time, not from interval ticks', () => {
    const { focus } = setup()
    focus.switchMode('stopwatch')
    focus.start()

    // Background tab: the interval is throttled and never fires; wall clock moved.
    vi.setSystemTime(START + 10_000)
    expect(focus.currentElapsedSeconds()).toBe(10)
  })

  it('pause freezes accumulation; the paused time is not counted after resume', () => {
    const { focus } = setup()
    focus.switchMode('stopwatch')
    focus.start()
    vi.setSystemTime(START + 5_000)
    focus.pause()

    vi.setSystemTime(START + 105_000)
    expect(focus.currentElapsedSeconds()).toBe(5)

    focus.start()
    vi.setSystemTime(START + 110_000)
    expect(focus.currentElapsedSeconds()).toBe(10)
  })

  it('a segment finished after throttled wake-up records the full wall time', () => {
    const { focus } = setup()
    focus.switchMode('stopwatch')
    focus.start()
    vi.setSystemTime(START + 37_000)
    const evidence = focus.endSegment()
    expect(evidence!.seconds).toBe(37)
  })
})

describe('reset and mode switch leave no stale state (F03)', () => {
  it('reset clears the segment and the next start is a fresh segment id', () => {
    const { focus } = setup()
    const first = focus.start()!
    vi.setSystemTime(START + 10_000)
    focus.reset()

    expect(focus.segmentId).toBe('')
    expect(focus.displaySeconds).toBe(0)
    expect(focus.currentElapsedSeconds()).toBe(0)
    expect(focus.running).toBe(false)

    const second = focus.start()!
    expect(second).not.toBe(first)
    expect(focus.currentElapsedSeconds()).toBe(0)
  })

  it('reset from the break phase returns to focus', () => {
    const { focus } = setup()
    focus.start()
    vi.advanceTimersByTime(25 * 60 * 1000)
    expect(focus.pomodoroPhase).toBe('break')
    focus.reset()
    expect(focus.pomodoroPhase).toBe('focus')
    expect(focus.running).toBe(false)
  })

  it('switching mode while running discards the segment without evidence', () => {
    const { focus } = setup()
    focus.start()
    vi.setSystemTime(START + 10_000)
    focus.switchMode('stopwatch')

    expect(focus.mode).toBe('stopwatch')
    expect(focus.running).toBe(false)
    expect(focus.displaySeconds).toBe(0)
    expect(focus.evidence).toBeNull()
  })

  it('reset keeps unconsumed evidence (F04: evidence survives, only success consumes it)', () => {
    const { focus } = setup()
    focus.switchMode('stopwatch')
    focus.start()
    vi.setSystemTime(START + 30_000)
    focus.endSegment()
    expect(focus.evidence).not.toBeNull()

    focus.reset()
    expect(focus.evidence).not.toBeNull()
    expect(focus.evidence!.seconds).toBe(30)
  })
})

describe('evidence identity and idempotent consumption (F04/F11)', () => {
  it('consumes exactly once, by segment id, and refuses mismatched or repeated ids', () => {
    const { focus } = setup()
    focus.switchMode('stopwatch')
    const id = focus.start()!
    vi.setSystemTime(START + 8_000)
    focus.endSegment()

    expect(focus.consumeEvidence('not-the-id')).toBeNull()
    const consumed = focus.consumeEvidence(id)
    expect(consumed!.seconds).toBe(8)
    expect(focus.evidence).toBeNull()
    expect(focus.consumeEvidence(id)).toBeNull()
  })

  it('a replaced evidence segment cannot be consumed by its old id', () => {
    const { focus } = setup()
    focus.switchMode('stopwatch')
    const first = focus.start()!
    vi.setSystemTime(START + 5_000)
    focus.endSegment()

    const second = focus.start()!
    vi.setSystemTime(START + 30_000)
    focus.endSegment()

    // Segment 2 started at START+5s and ended at START+30s: exactly 25 seconds.
    expect(focus.evidence!.seconds).toBe(25)
    expect(focus.consumeEvidence(first)).toBeNull()
    expect(focus.consumeEvidence(second)!.seconds).toBe(25)
  })

  it('three seconds stay three seconds (F05: no rounding up to a minute)', () => {
    const { focus } = setup()
    focus.switchMode('stopwatch')
    focus.start()
    vi.setSystemTime(START + 3_000)
    expect(focus.endSegment()!.seconds).toBe(3)
  })
})

describe('countdown mode', () => {
  it('ends exactly at the configured minutes', () => {
    const { focus } = setup()
    focus.switchMode('countdown')
    focus.setCustomMinutes(45)
    focus.start()
    expect(focus.targetSeconds).toBe(45 * 60)

    vi.advanceTimersByTime(45 * 60 * 1000)
    expect(focus.evidence!.seconds).toBe(45 * 60)
    expect(focus.running).toBe(false)
  })

  it('manual end records the exact partial seconds', () => {
    const { focus } = setup()
    focus.switchMode('countdown')
    focus.setCustomMinutes(45)
    focus.start()
    vi.setSystemTime(START + 75_000)
    expect(focus.endSegment()!.seconds).toBe(75)
  })
})

describe('input validation (F06)', () => {
  it('rejects empty, non-finite, fractional and out-of-range values', () => {
    const { focus } = setup()
    focus.switchMode('countdown')
    for (const bad of [NaN, 0, -1, 1.5, 181, 3600]) {
      focus.setCustomMinutes(bad)
      expect(focus.customMinutesError, `value ${bad}`).not.toBe('')
    }
    focus.setCustomMinutes(NaN)
    expect(focus.start()).toBeNull()
    expect(focus.running).toBe(false)
  })

  it('accepts the integer range 1..180 and clears the error', () => {
    const { focus } = setup()
    focus.switchMode('countdown')
    focus.setCustomMinutes(1)
    expect(focus.customMinutesError).toBe('')
    focus.setCustomMinutes(180)
    expect(focus.customMinutesError).toBe('')
    expect(focus.start()).toBeTruthy()
  })
})

describe('persistence and account isolation (F07)', () => {
  it('restores a running segment across a reload and keeps counting wall time', async () => {
    const first = setup('user-1')
    first.focus.switchMode('stopwatch')
    const id = first.focus.start()!
    vi.setSystemTime(START + 10_000)
    await nextTick() // the save watcher flushes

    // "Reload": a brand new store instance reading the same session storage.
    const second = setup('user-1')
    expect(second.focus.running).toBe(true)
    expect(second.focus.segmentId).toBe(id)

    vi.setSystemTime(START + 30_000)
    expect(second.focus.currentElapsedSeconds()).toBe(30)
  })

  it('restores unconsumed evidence across a reload', async () => {
    const first = setup('user-1')
    first.focus.switchMode('stopwatch')
    first.focus.start()
    vi.setSystemTime(START + 42_000)
    first.focus.endSegment()
    await nextTick()

    const second = setup('user-1')
    expect(second.focus.evidence).not.toBeNull()
    expect(second.focus.evidence!.seconds).toBe(42)
  })

  it('another account never sees this account timer state', async () => {
    const first = setup('user-1')
    first.focus.switchMode('stopwatch')
    first.focus.start()
    await nextTick()

    const second = setup('user-2')
    expect(second.focus.running).toBe(false)
    expect(second.focus.segmentId).toBe('')
    expect(second.focus.evidence).toBeNull()
  })

  it('signing out stops the timer and removes the stored state', async () => {
    const { session, focus } = setup('user-1')
    focus.switchMode('stopwatch')
    focus.start()
    vi.setSystemTime(START + 5_000)
    focus.endSegment()
    await nextTick()
    expect(focus.evidence).not.toBeNull()

    session.status = 'anonymous'
    session.profile = null
    await nextTick()

    expect(focus.running).toBe(false)
    expect(focus.evidence).toBeNull()
    expect(sessionStorage.getItem('studyweave.focus.v1.user-1')).toBeNull()

    const after = setup('user-1')
    expect(after.focus.evidence).toBeNull()
    expect(after.focus.running).toBe(false)
  })
})
