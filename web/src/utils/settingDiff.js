import { MAJOR_TRACKS } from '../data/subjects'
import { profileLabels } from './profileValidation'
import { preferenceLabels } from './preferenceValidation'

export const settingLabels = { ...profileLabels, ...preferenceLabels }

export function displaySetting(key, value) {
  if (value == null) return '未设置'
  if (value === '') return '（空）'
  if (typeof value === 'boolean') return value ? '已开启' : '已关闭'
  if (!['string', 'number'].includes(typeof value)) return '无法识别'
  if (key === 'majorTrack' && Object.hasOwn(MAJOR_TRACKS, value)) return MAJOR_TRACKS[value].label
  if (key === 'updatedAt')
    return new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }) + '（北京时间）'
  if (key === 'onboarding_state')
    return value === 'done' ? '已完成' : value === 'skipped' ? '已跳过' : value
  if (key === 'planningBudgetMin') return value ? value + ' 分钟' : '未设置'
  return value
}

// Only compare fields approved for display. A cloud profile can contain
// additional account metadata absent from an offline patch.
export function settingDifferences(entry) {
  const labels =
    entry.type === 'profile'
      ? profileLabels
      : entry.type === 'preferences'
        ? preferenceLabels
        : null
  if (!labels) return []
  const local = entry.localRecord?.value
  const cloud = entry.serverRecord?.value
  const describe = (record, key) =>
    !record
      ? '已删除'
      : !Object.hasOwn(record.value || {}, key)
        ? '未提供'
        : displaySetting(key, record.value[key])
  return Object.keys(labels)
    .filter((key) => local?.[key] !== cloud?.[key])
    .map((key) => ({
      key,
      label: labels[key],
      local: describe(entry.localRecord, key),
      cloud: describe(entry.serverRecord, key),
    }))
}
