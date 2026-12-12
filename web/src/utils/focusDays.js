// Personal reporting projection, never a replacement session or reward fact.
// Only new sessions opt in. Older facts remain in their original day and export.
export const focusDayPolicy = () => ({ version: 1, zone: 'Asia/Shanghai', boundary: '00:00' })
const formats = new Map()
function day(ms, zone) {
  if (!formats.has(zone))
    formats.set(
      zone,
      new Intl.DateTimeFormat('en-CA', {
        timeZone: zone,
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
      }),
    )
  const parts = Object.fromEntries(
    formats
      .get(zone)
      .formatToParts(ms)
      .map((x) => [x.type, x.value]),
  )
  return parts.year + '-' + parts.month + '-' + parts.day
}
export function projectFocusDays(row) {
  const legacy = () => ({
    located: false,
    completion: row.date,
    buckets: [{ date: row.date, actualSec: row.actualSec }],
  })
  const p = row.focusDay,
    start = row.startedAt,
    end = row.endedAt,
    total = row.actualSec
  if (
    p?.version !== 1 ||
    p.boundary !== '00:00' ||
    typeof p.zone !== 'string' ||
    p.zone.length > 64 ||
    !Number.isSafeInteger(start) ||
    !Number.isSafeInteger(end) ||
    end < start ||
    end - start > 7 * 86400000 ||
    !Number.isSafeInteger(total) ||
    total < 0 ||
    !Number.isSafeInteger(row.pauseAccum) ||
    !Array.isArray(row.pauseIntervals) ||
    row.pauseIntervals.length > 256
  )
    return legacy()
  try {
    const intervals = [],
      buckets = new Map()
    let cursor = start,
      paused = 0,
      used = 0
    for (const pair of row.pauseIntervals) {
      if (!Array.isArray(pair) || pair.length !== 2) return legacy()
      const [a, b] = pair
      if (!Number.isSafeInteger(a) || !Number.isSafeInteger(b) || a < cursor || b < a || b > end)
        return legacy()
      intervals.push([cursor, a])
      paused += b - a
      cursor = b
    }
    if (paused !== row.pauseAccum || Math.floor((end - start - paused) / 1000) !== total)
      return legacy()
    intervals.push([cursor, end])
    for (let [a, b] of intervals)
      while (a < b) {
        const date = day(a, p.zone)
        let stop = b
        if (day(b - 1, p.zone) !== date) {
          let lo = a + 1,
            hi = b
          while (lo < hi) {
            const mid = lo + Math.floor((hi - lo) / 2)
            if (day(mid, p.zone) === date) lo = mid + 1
            else hi = mid
          }
          stop = lo
        }
        const prev = used
        used += stop - a
        const sec = Math.floor(used / 1000) - Math.floor(prev / 1000)
        if (sec) buckets.set(date, (buckets.get(date) || 0) + sec)
        a = stop
      }
    return {
      located: true,
      completion: day(end, p.zone),
      buckets: [...buckets].map(([date, actualSec]) => ({ date, actualSec })),
    }
  } catch {
    return legacy()
  }
}
export function studyDayRows(rows) {
  return rows.flatMap((row) => projectFocusDays(row).buckets.map((b) => ({ ...row, ...b })))
}
