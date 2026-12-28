const clockPattern = /^(\d{2}):(\d{2})$/

function clockMinutes(value) {
  const match = clockPattern.exec(value)
  if (!match) return null
  const [, hour, minute] = match.map(Number)
  return hour < 24 && minute < 60 ? hour * 60 + minute : null
}

export function timeRange({ start, end }) {
  const from = clockMinutes(start)
  const to = clockMinutes(end)
  return from !== null && to !== null && from < to ? { start: from, end: to } : null
}

export function dayCapacity(window, fixed, budget, reserve) {
  const clipped = fixed
    .map(({ start, end }) => ({
      start: Math.max(start, window.start),
      end: Math.min(end, window.end),
    }))
    .filter(({ start, end }) => start < end)
    .sort((a, b) => a.start - b.start)
  const blocked = []
  for (const interval of clipped) {
    const previous = blocked.at(-1)
    if (previous && interval.start <= previous.end)
      previous.end = Math.max(previous.end, interval.end)
    else blocked.push(interval)
  }

  const free = []
  let nextStart = window.start
  for (const { start, end } of blocked) {
    if (nextStart < start) free.push({ start: nextStart, end: start })
    nextStart = end
  }
  if (nextStart < window.end) free.push({ start: nextStart, end: window.end })

  const available = free.reduce((sum, { start, end }) => sum + end - start, 0)
  const capped = budget > 0 ? Math.min(available, budget) : available
  const reservable = Math.floor((capped * (100 - reserve)) / 100)
  return { free, blocked, available, reserved: capped - reservable, capacity: reservable }
}
