import { REVIEW_INTERVALS } from '../data/subjects'

const OLD_TO_NEW_STAGE = [3, 4, 5, 6, 7, 7]

// Keep the legacy conversion and the recovery comparator on the same rules.
export function legacyMistakePatch(row, { allowFallback = true } = {}) {
  if (typeof row.nextReviewAt !== 'string') return null
  const dueMs = new Date(`${row.nextReviewAt}T00:00:00`).getTime()
  if (!row.mastered && !Number.isFinite(dueMs) && !allowFallback) return null
  return {
    stage: row.mastered
      ? REVIEW_INTERVALS.length
      : OLD_TO_NEW_STAGE[Math.min(Math.max(row.stage || 0, 0), 5)],
    nextReviewAt: row.mastered ? null : Number.isFinite(dueMs) ? dueMs : Date.now(),
  }
}

function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical)
  if (value && typeof value === 'object')
    return Object.fromEntries(
      Object.keys(value)
        .sort()
        .map((key) => [key, canonical(value[key])]),
    )
  return value
}

// A missing outbox is not proof of an unsent edit. Recover only when the
// same cloud revision contains the original legacy value and *every* synced
// field matches the known date/stage conversion. Never resurrect a deletion.
export function isProvenMissedLegacyMigration(localRecord, cloudRecord) {
  const patch = legacyMistakePatch(cloudRecord, { allowFallback: false })
  if (!patch || typeof localRecord.nextReviewAt === 'string') return false
  return (
    JSON.stringify(canonical(localRecord)) ===
    JSON.stringify(canonical({ ...cloudRecord, ...patch }))
  )
}
