import { REVIEW_INTERVALS } from '../data/subjects'

const OLD_TO_NEW_STAGE = [3, 4, 5, 6, 7, 7]

// 旧排期只保存学习日。与今日稍后分界一致，按北京时间零点首次转换。
// 已有 UTC 时间戳和复习历史不参与转换。
export function legacyMistakePatch(row, { allowFallback = true } = {}) {
  if (typeof row.nextReviewAt !== 'string') return null
  const dueMs = Date.parse(`${row.nextReviewAt}T00:00:00+08:00`)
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
  // 已按旧设备午夜转换但漏入队的记录，仍须逐字段匹配旧结果。
  // 只识别已有时间戳，不能用设备时区生成新的排期。
  if (localRecord.nextReviewAt !== patch.nextReviewAt) {
    const previous = Date.parse(`${cloudRecord.nextReviewAt}T00:00:00`)
    if (cloudRecord.mastered || !Number.isFinite(previous) || localRecord.nextReviewAt !== previous)
      return false
  }
  const expected = { ...cloudRecord, ...patch, nextReviewAt: localRecord.nextReviewAt }
  return JSON.stringify(canonical(localRecord)) === JSON.stringify(canonical(expected))
}
