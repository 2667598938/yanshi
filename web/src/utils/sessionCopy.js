import { clockNow } from './clock'
import { dayKey } from './date'

const textKeys = ['deviceId', 'subjectId', 'activityType', 'learningContent', 'note']
const fields = new Set([
  'type',
  'id',
  'mode',
  'status',
  'source',
  'taskId',
  'startedAt',
  'endedAt',
  'createdAt',
  'date',
  'pauseAccum',
  'maxPauseMs',
  'actualSec',
  'plannedMin',
  'end_reason',
  ...textKeys,
])

// Only show completed records whose stored duration and study date agree
// with the server's session rules. Leave legacy or disputed totals intact.
export function reviewableSession(row) {
  if (
    Object.keys(row).some((key) => !fields.has(key)) ||
    textKeys.some((key) => row[key] !== undefined && typeof row[key] !== 'string') ||
    (row.taskId != null && typeof row.taskId !== 'string') ||
    (row.source !== undefined && row.source !== 'guest_local') ||
    !['timer', 'stopwatch'].includes(row.mode) ||
    !['done', 'quit'].includes(row.status)
  )
    return false
  const {
    startedAt,
    endedAt,
    pauseAccum = 0,
    maxPauseMs = 0,
    plannedMin = 0,
    actualSec,
    status,
    end_reason: reason,
  } = row
  if (
    ![startedAt, endedAt, pauseAccum, maxPauseMs].every((ms) => Number.isFinite(ms) && ms >= 0) ||
    startedAt < Date.UTC(2026, 0, 1) ||
    endedAt < startedAt ||
    endedAt > clockNow() + 300000 ||
    (row.createdAt !== undefined &&
      (!Number.isFinite(row.createdAt) ||
        row.createdAt <= 0 ||
        row.createdAt > 8640000000000000)) ||
    dayKey(new Date(startedAt)) !== row.date ||
    !Number.isInteger(plannedMin) ||
    plannedMin < (row.mode === 'timer' ? 1 : 0) ||
    plannedMin > 180
  )
    return false

  const elapsed = Math.trunc(endedAt) - Math.trunc(startedAt) - Math.trunc(pauseAccum)
  const seconds = Math.floor(elapsed / 1000)
  if (elapsed < 0 || actualSec !== Math.min(seconds, 10800)) return false
  if (maxPauseMs >= 1800000 || reason === 'pause_timeout')
    return status === 'quit' && reason === 'pause_timeout' && maxPauseMs >= 1800000
  if (status === 'quit') return reason === 'abandoned' || (reason === 'timeout' && seconds >= 10800)
  return (
    reason === 'completed' && (row.mode === 'timer' ? seconds <= plannedMin * 60 : seconds < 10800)
  )
}
