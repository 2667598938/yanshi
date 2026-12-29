import { parseGoalMinutes } from '../composables/useStudyGoal'

export const profileLabels = {
  nickname: '昵称',
  target_school: '梦校',
  signature: '签名',
  figure_id: '形象编号',
  daily_goal_min: '每日专注目标（分钟）',
  exam_date: '考试日期',
  notify_enabled: '通知',
  custom_motto: '个人寄语',
  onboarding_state: '新手引导状态',
}

const limits = { nickname: 40, target_school: 32, signature: 80, figure_id: 24, custom_motto: 500 }

function validDate(text) {
  if (!/^[1-9]\d{3}-\d{2}-\d{2}$/.test(text)) return false
  const date = new Date(text + 'T00:00:00Z')
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === text
}

// Keep imported values, ordinary edits and recovery consistent with ProfileUpdate.
// Zero is a separate account-dependent exception checked by the caller and server.
export function checkProfile(input) {
  const value = {}
  const errors = {}
  if (!input || typeof input !== 'object' || Array.isArray(input))
    return { value, errors: { profile: '个人资料字段无效' } }
  for (const [field, raw] of Object.entries(input)) {
    if (!Object.hasOwn(profileLabels, field)) {
      errors.profile = '个人资料字段无效'
      continue
    }
    if (raw === null) {
      value[field] = null
      continue
    }
    if (field === 'daily_goal_min') {
      const minutes = parseGoalMinutes(raw)
      if (minutes === null) errors[field] = '每日专注目标无效，请检查分钟数'
      else value[field] = minutes
      continue
    }
    if (field === 'notify_enabled') {
      const flag = typeof raw === 'string' ? raw.toLowerCase() : raw
      if ([true, 1, '1', 'true', 'on', 'yes', 't', 'y'].includes(flag)) value[field] = true
      else if ([false, 0, '0', 'false', 'off', 'no', 'f', 'n'].includes(flag)) value[field] = false
      else errors[field] = '通知设置无效'
      continue
    }
    if (typeof raw !== 'string') {
      errors[field] = profileLabels[field] + '必须是文字'
      continue
    }
    const text = raw.trim()
    const length = [...text].length
    if (field === 'nickname' && length < 2) errors[field] = '昵称至少2个字'
    else if (length > limits[field])
      errors[field] = profileLabels[field] + '最多' + limits[field] + '个字'
    else if (field === 'exam_date' && text && !validDate(text))
      errors[field] = '考试日期无效，请使用正确的年-月-日'
    else if (field === 'onboarding_state' && !['', 'skipped', 'done'].includes(text))
      errors[field] = '新手引导状态无效'
    else value[field] = text
  }
  return { value, errors }
}
