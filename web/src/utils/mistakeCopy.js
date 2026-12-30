import { REVIEW_INTERVALS } from '../data/subjects'
import { isDayKey } from './date'

const textFields = ['subjectId', 'chapter', 'reason', 'idea', 'analysis']
const fields = new Set([
  ...textFields,
  'id',
  'type',
  'content',
  'tags',
  'sessionId',
  'sourceDate',
  'createdAt',
  'updatedAt',
  'stage',
  'mastered',
  'nextReviewAt',
  'history',
  'images',
  'answerImages',
])
const reviewFields = new Set(['date', 'remembered', 'at', 'fromStage', 'intervalMinutes'])
const timestamp = (value) => Number.isSafeInteger(value) && value > 0 && value <= 8640000000000000
const validStage = (stage) =>
  Number.isInteger(stage) && stage >= 0 && stage < REVIEW_INTERVALS.length

function reviewEntry(entry) {
  return (
    entry &&
    typeof entry === 'object' &&
    Object.keys(entry).every((key) => reviewFields.has(key)) &&
    typeof entry.remembered === 'boolean' &&
    timestamp(entry.at) &&
    validStage(entry.fromStage) &&
    (entry.date === undefined || isDayKey(entry.date)) &&
    (entry.intervalMinutes === undefined ||
      entry.intervalMinutes === REVIEW_INTERVALS[entry.fromStage])
  )
}

export function ownedMistakeImage(key, owner) {
  return (
    typeof key === 'string' &&
    !!owner &&
    /^mistake\/(\d+)\/[a-f0-9]{32}\.jpg$/.exec(key)?.[1] === String(owner)
  )
}

export function localMistakeImage(image) {
  return (
    image instanceof Blob &&
    image.size > 0 &&
    image.size <= 5 * 1024 * 1024 &&
    ['image/jpeg', 'image/png', 'image/webp'].includes(image.type)
  )
}

// IndexedDB creates new Blob objects on every read. Equal length, file type
// and modification timestamps do not establish that the pixels are unchanged.
export async function sameOriginals(current, displayed) {
  for (const [index, image] of current.entries()) {
    const seen = displayed[index]
    if (image === seen) continue
    if (
      !localMistakeImage(image) ||
      !localMistakeImage(seen) ||
      image.type !== seen.type ||
      image.size !== seen.size
    )
      return false
    const a = new Uint8Array(await image.arrayBuffer())
    const b = new Uint8Array(await seen.arrayBuffer())
    for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return false
  }
  return true
}

// The outbox deliberately omits local Blobs. Inspect the unstripped live row
// as well as every queued candidate before offering a destructive choice.
export function reviewableMistake(row, owner, local = false) {
  return (
    Object.keys(row).every((key) => fields.has(key)) &&
    typeof row.content === 'string' &&
    (!!row.content.trim() || row.images?.length > 0) &&
    textFields.every((key) => row[key] === undefined || typeof row[key] === 'string') &&
    (row.sessionId == null || typeof row.sessionId === 'string') &&
    (row.sourceDate === undefined || isDayKey(row.sourceDate)) &&
    (row.tags === undefined ||
      (Array.isArray(row.tags) && row.tags.every((tag) => typeof tag === 'string'))) &&
    ['createdAt', 'updatedAt'].every((key) => row[key] === undefined || timestamp(row[key])) &&
    ['images', 'answerImages'].every(
      (key) =>
        row[key] === undefined ||
        (Array.isArray(row[key]) &&
          row[key].length <= 9 &&
          Array.from(row[key]).every(
            (image) => ownedMistakeImage(image, owner) || (local && localMistakeImage(image)),
          )),
    ) &&
    [undefined, 0, 1, true, false].includes(row.mastered) &&
    (row.mastered
      ? row.stage === REVIEW_INTERVALS.length && row.nextReviewAt === null
      : (row.stage === undefined || validStage(row.stage)) &&
        (row.nextReviewAt === undefined || timestamp(row.nextReviewAt))) &&
    (row.history === undefined || (Array.isArray(row.history) && row.history.every(reviewEntry)))
  )
}
