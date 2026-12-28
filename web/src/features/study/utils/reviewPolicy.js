export function parseReviewMinutes(value) {
  const minutes = value
    .trim()
    .split(/[，,、\s]+/)
    .map(Number)
  if (
    minutes.length > 8 ||
    minutes.some(
      (v, i) => !Number.isInteger(v) || v < 1 || v > 525600 || (i > 0 && v <= minutes[i - 1]),
    )
  )
    return null
  return minutes
}
