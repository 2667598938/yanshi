// An unreported scale is kept separate from every declared total.
export function sameScale(rows) {
  return rows.every((row) => (row.total_score ?? null) === (rows[0].total_score ?? null))
}

export function scoreRate(row) {
  return row.total_score > 0 ? (100 * row.score) / row.total_score : null
}

export function pointSummary(rows) {
  const bySubject = new Map()
  for (const row of rows) {
    const name = row.weak_point?.trim()
    if (!name) continue
    const key = JSON.stringify([row.subject, name])
    const point = bySubject.get(key) || { key, subject: row.subject, name, count: 0 }
    point.count++
    bySubject.set(key, point)
  }
  return [...bySubject.values()].sort((a, b) => b.count - a.count)
}
