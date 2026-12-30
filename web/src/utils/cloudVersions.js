import { labels, description, details, display } from './recordDisplay'

const known = new Set(['task', 'mistake', 'session', 'timeNode', 'subject'])
const taskDetails = new Set([
  'subjectId',
  'phase',
  'dayPeriod',
  'originalScheduledDay',
  'acceptCriteria',
  'doneAt',
  'createdAt',
  'source',
])
const caption = { images: '题目图', answerImages: '解析图' }

// Older records did not always pass today's schema. Only project known
// display fields; never stringify an arbitrary object or show raw image keys.
function fieldsOf(row) {
  const raw = row.type === 'timeNode' ? row.value : row
  const clean = {}
  for (const [key, value] of Object.entries(raw || {})) {
    if (key !== 'history' && ['string', 'boolean', 'number'].includes(typeof value))
      clean[key] = value
    else if (
      key === 'tags' &&
      Array.isArray(value) &&
      value.every((tag) => typeof tag === 'string')
    )
      clean.tags = value
    else if (
      key === 'history' &&
      Array.isArray(value) &&
      value.every(
        (item) =>
          item &&
          Number.isFinite(item.at) &&
          Number.isInteger(item.fromStage) &&
          typeof item.remembered === 'boolean' &&
          (item.date == null || typeof item.date === 'string') &&
          (item.intervalMinutes == null || Number.isFinite(item.intervalMinutes)),
      )
    )
      clean.history = value
  }
  if (row.type === 'timeNode') return { type: row.type, value: clean }
  return { ...clean, type: row.type }
}

export function cloudVersions(entry, subjects) {
  if (
    !known.has(entry?.type) ||
    entry.invalidSession ||
    entry.ambiguousTypes ||
    (entry.serverRecord?.type && entry.type !== entry.serverRecord.type)
  )
    return []
  return Object.entries({ 本机: entry.localRecord, 云端: entry.serverRecord }).map(
    ([side, record]) => {
      if (!record) return { side, title: '已删除', fields: [], pictures: [] }
      const visible = fieldsOf({ ...record, type: entry.type })
      const task = entry.type === 'task'
      const schedule = task
        ? [
            visible.dueDate ? '截止 ' + visible.dueDate : '无截止日',
            visible.scheduledDay ? '排期 ' + visible.scheduledDay : '待排',
            visible.estimatedMin ? '预计 ' + visible.estimatedMin + ' 分钟' : '',
          ]
            .filter(Boolean)
            .join(' · ')
        : ''
      const fields = details(visible)
        .filter(([key]) => (task ? taskDetails.has(key) : Object.hasOwn(labels, key)))
        .map(([key, value]) => ({
          key,
          label: labels[key],
          value: display(key, value, entry.type, subjects),
        }))
      const pictures = []
      let invalid = false
      if (entry.type === 'mistake') {
        for (const field of Object.keys(caption)) {
          const list = record[field]
          if (list === undefined) continue
          if (!Array.isArray(list) || list.length > 9) {
            invalid = true
            continue
          }
          for (const [index, key] of list.entries()) {
            if (typeof key !== 'string' || !key) invalid = true
            else
              pictures.push({
                slot: side + field + index,
                key,
                label: caption[field] + ' ' + (index + 1),
              })
          }
        }
      }
      return { side, title: description(visible), schedule, fields, pictures, invalid }
    },
  )
}
