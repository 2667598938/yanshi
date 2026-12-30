import { fmtClock } from '../utils/date'
import { settingLabels, displaySetting } from '../utils/settingDiff'
import { PHASE_MAP, REASON_MAP } from '../data/subjects'

export const labels = {
  ...settingLabels,
  subjectId: '科目',
  chapter: '章节',
  reason: '错因',
  idea: '思路',
  analysis: '解析',
  conflict_flag: '统计冲突',
  conflict_duration_sec: '冲突时长（秒）',
  validation_issue: '计时提示',
  sessionId: '关联专注记录',
  taskId: '关联任务',
  deviceId: '记录设备',
  startedAt: '开始时间',
  endedAt: '结束时间',
  date: '学习日',
  plannedMin: '计划时长',
  actualSec: '实际专注',
  pauseAccum: '累计暂停',
  maxPauseMs: '最长暂停',
  activityType: '活动类型',
  learningContent: '学习内容',
  note: '笔记',
  end_reason: '结束原因',
  sourceDate: '来源日期',
  stage: '已完成阶段',
  nextReviewAt: '下次复习',
  updatedAt: '修改时间',
  history: '复习历史',
  phase: '阶段',
  scheduledDay: '排期',
  originalScheduledDay: '原排期',
  dayPeriod: '时段',
  estimatedMin: '预计分钟',
  acceptCriteria: '验收要求',
  dueDate: '截止日',
  createdAt: '创建时间',
  doneAt: '完成时间',
  source: '来源',
  icon: '图标',
  color: '颜色',
  tags: '标签',
  order: '排序',
  builtin: '内置科目',
  show_on_home: '首页显示',
  custom_msg: '自定义寄语',
}
function name(record) {
  if (record.type === 'preferences') return '专注 ' + record.value.focusMin + ' 分钟'
  if (record.type === 'profile') return record.value.nickname || '资料更新'
  if (record.type === 'session')
    return (
      record.date +
      (record.mode === 'timer' ? ' · 倒计时' : ' · 正计时') +
      ' · ' +
      fmtClock(record.actualSec)
    )
  if (record.type === 'mistake') return record.content || '图片错题'
  if (record.type === 'subject') return record.name
  if (record.type === 'timeNode') return record.value.node_name
  return record.title
}
export function description(record) {
  if (['preferences', 'profile'].includes(record.type)) return name(record)
  if (record.type === 'session')
    return name(record) + (record.status === 'done' ? ' · 已完成' : ' · 提前结束')
  if (record.type === 'mistake') return name(record) + (record.mastered ? ' · 已掌握' : ' · 待复习')
  if (record.type === 'timeNode') return name(record) + ' · ' + record.value.target_date
  if (record.type === 'subject') return name(record) + (record.archived ? ' · 已归档' : ' · 使用中')
  return name(record) + (record.done ? ' · 已完成' : ' · 未完成')
}
export function summary(group) {
  const first = group.rows.find((row) => row.record)
  return first ? group.label + ' · ' + name(first.record) : '已删除的' + group.label
}
export function details(record) {
  if (['preferences', 'profile'].includes(record.type)) {
    const entries = Object.entries(record.value)
    if (record.updatedAt) entries.push(['updatedAt', record.updatedAt])
    return entries
  }
  const headings = {
    session: ['type', 'id', 'mode', 'status'],
    mistake: ['type', 'id', 'content', 'mastered', 'images', 'answerImages'],
    task: ['type', 'id', 'title', 'done'],
    subject: ['type', 'id', 'name', 'archived'],
    timeNode: ['node_name', 'target_date'],
  }
  const fields = record.type === 'timeNode' ? record.value : record
  return Object.entries(fields).filter(
    ([key, value]) =>
      !headings[record.type].includes(key) &&
      value != null &&
      value !== '' &&
      !(key === 'doneAt' && !value),
  )
}
export function display(key, value, type, subjects) {
  if (['preferences', 'profile'].includes(type)) return displaySetting(key, value)
  if (type === 'session') {
    if (key === 'conflict_flag') return value ? '是' : '否'
    if (['startedAt', 'endedAt', 'createdAt'].includes(key))
      return new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }) + '（北京时间）'
    if (key === 'actualSec') return value + ' 秒'
    if (key === 'plannedMin') return value + ' 分钟'
    if (key === 'pauseAccum' || key === 'maxPauseMs') return value + ' 毫秒'
    if (key === 'end_reason')
      return {
        completed: '完成',
        abandoned: '主动结束',
        timeout: '计时超时',
        pause_timeout: '暂停超时',
      }[value]
  }
  if (type === 'mistake') {
    if (key === 'reason') return REASON_MAP[value]?.name || value
    const time = (ms) =>
      new Date(ms).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }) + '（北京时间）'
    if (['createdAt', 'updatedAt', 'nextReviewAt'].includes(key)) return time(value)
    if (key === 'history')
      return (
        value
          .map((entry) =>
            [
              entry.date,
              time(entry.at),
              '第 ' + (entry.fromStage + 1) + ' 阶段',
              entry.intervalMinutes && entry.intervalMinutes + ' 分钟',
              entry.remembered ? '记住了' : '需巩固',
            ]
              .filter(Boolean)
              .join(' · '),
          )
          .join('\n') || '无'
      )
  }
  if (key === 'builtin' || key === 'show_on_home') return value ? '是' : '否'
  if (key === 'tags' && Array.isArray(value)) return value.join('、') || '无'
  if (key === 'subjectId') return subjects?.byId[value]?.name || value
  if (key === 'phase') return PHASE_MAP[value]?.name || value
  if (key === 'source' && value === 'guest_local') return '游客记录'
  if (['createdAt', 'doneAt'].includes(key) && typeof value === 'number' && value > 0)
    return new Date(value).toLocaleString('zh-CN')
  if (key === 'dayPeriod')
    return { morning: '上午', afternoon: '下午', evening: '晚上' }[value] || value
  return value
}
