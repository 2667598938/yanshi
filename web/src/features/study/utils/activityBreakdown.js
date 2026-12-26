import { ACTIVITIES, ACTIVITY_MAP } from '../data/subjects'

export function activityBreakdown(rows) {
  const secondsByType = {}
  for (const session of rows) {
    const type = Object.hasOwn(ACTIVITY_MAP, session.activityType) ? session.activityType : '_none'
    secondsByType[type] = (secondsByType[type] || 0) + Number(session.actualSec)
  }
  const totalSeconds = Object.values(secondsByType).reduce((sum, seconds) => sum + seconds, 0)
  if (!totalSeconds) return []

  return [...ACTIVITIES, { id: '_none', name: '未标注', color: '#9aa7b8' }]
    .map(({ id, name, color }) => ({ name, color, seconds: secondsByType[id] || 0 }))
    .filter((row) => row.seconds > 0)
    .sort((a, b) => b.seconds - a.seconds)
    .map((row) => ({ ...row, pct: Math.round((row.seconds / totalSeconds) * 100) }))
}
