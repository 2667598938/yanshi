import { DEFAULT_MAJOR_TRACK, MAJOR_TRACKS } from '../data/subjects'

export const DEFAULT_LEARNING_SETTINGS = Object.freeze({
  bulletEnabled: true,
  bulletText: '',
  focusMin: 25,
  shortBreakMin: 5,
  longBreakMin: 15,
  longBreakEvery: 4,
  majorTrack: DEFAULT_MAJOR_TRACK,
  planningBudgetMin: 0,
})
export function validateLearningSettings(value) {
  const bounds = {
    focusMin: [5, 180],
    shortBreakMin: [1, 60],
    longBreakMin: [1, 180],
    longBreakEvery: [1, 8],
  }
  if (value.bulletEnabled !== undefined && typeof value.bulletEnabled !== 'boolean')
    throw new Error('寄语开关必须为布尔值')
  if (value.bulletText !== undefined && typeof value.bulletText !== 'string')
    throw new Error('寄语内容必须是文字')
  const bulletText = String(value.bulletText || '').trim()
  if ([...bulletText].length > 80) throw new Error('寄语最多 80 个字')
  const majorTrack = value.majorTrack === undefined ? DEFAULT_MAJOR_TRACK : value.majorTrack
  if (typeof majorTrack !== 'string' || !Object.hasOwn(MAJOR_TRACKS, majorTrack))
    throw new Error('请选择有效的专业方向')
  const planningBudgetMin = value.planningBudgetMin ?? DEFAULT_LEARNING_SETTINGS.planningBudgetMin
  if (!Number.isInteger(planningBudgetMin) || planningBudgetMin < 0 || planningBudgetMin > 1440)
    throw new Error('学习时间预算须在 0 到 1440 分钟之间')
  const clean = {
    bulletEnabled: value.bulletEnabled ?? true,
    bulletText,
    majorTrack,
    planningBudgetMin,
  }
  for (const [key, [min, max]] of Object.entries(bounds)) {
    const number = Number(value[key])
    if (!Number.isInteger(number) || number < min || number > max)
      throw new Error('请按显示的范围填写整数')
    clean[key] = number
  }
  return clean
}
// Older backups omit majorTrack and planningBudgetMin. Preserve omission on
// the wire so the server can keep the account's existing values.
export function restorePreferences(input) {
  if (
    !input ||
    typeof input !== 'object' ||
    Array.isArray(input) ||
    Object.keys(input).some((key) => !Object.hasOwn(DEFAULT_LEARNING_SETTINGS, key))
  )
    throw new Error('备份中的学习偏好字段无效')
  for (const key of ['focusMin', 'shortBreakMin', 'longBreakMin', 'longBreakEvery']) {
    const raw = input[key]
    if (typeof raw !== 'number' && !(typeof raw === 'string' && /^\d+$/.test(raw)))
      throw new Error('备份中的计时设置必须为整数')
  }
  if (input.planningBudgetMin === null) throw new Error('学习时间预算必须为整数')
  const clean = validateLearningSettings(input)
  for (const key of ['majorTrack', 'planningBudgetMin'])
    if (!Object.hasOwn(input, key)) delete clean[key]
  return clean
}

export const preferenceLabels = {
  bulletText: '个人寄语',
  bulletEnabled: '寄语开关',
  focusMin: '专注分钟数',
  shortBreakMin: '短休分钟数',
  longBreakMin: '长休分钟数',
  longBreakEvery: '长休间隔',
  majorTrack: '专业方向',
  planningBudgetMin: '学习预算（分钟）',
}
