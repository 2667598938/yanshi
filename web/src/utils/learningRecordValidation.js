import { isDayKey } from './date'

export const dateLabels = {
  dueDate: '截止日期',
  scheduledDay: '排期日期',
  originalScheduledDay: '原排期日期',
  target_date: '节点日期',
}

const taskDates = ['dueDate', 'scheduledDay', 'originalScheduledDay']

export function invalidDates(type, record) {
  if (type === 'timeNode') return isDayKey(record.value?.target_date) ? [] : ['target_date']
  if (type !== 'task') return []
  return taskDates.filter(
    (key) => Object.hasOwn(record, key) && record[key] !== '' && !isDayKey(record[key]),
  )
}

function validText(value, max, required = false) {
  return typeof value === 'string' && (!required || !!value.trim()) && [...value].length <= max
}

export function validateTimedRecord(table, row) {
  if (table !== 'tasks' && table !== 'timeNodes') return
  const field = invalidDates(table === 'tasks' ? 'task' : 'timeNode', row)[0]
  if (field) throw new Error('备份中的' + dateLabels[field] + '无效，请检查年、月、日')
  if (table === 'tasks') {
    if (
      !validText(row.title, 200, true) ||
      (row.subjectId !== undefined && !validText(row.subjectId, 100)) ||
      (row.acceptCriteria !== undefined && !validText(row.acceptCriteria, 500)) ||
      (row.dayPeriod != null && !['morning', 'afternoon', 'evening'].includes(row.dayPeriod)) ||
      (row.estimatedMin !== undefined &&
        (!Number.isInteger(row.estimatedMin) || row.estimatedMin < 0 || row.estimatedMin > 1440)) ||
      (row.done !== undefined && ![0, 1, true, false].includes(row.done))
    )
      throw new Error('备份中的任务内容无效，请检查标题、科目、时段和预估分钟')
    return
  }
  const value = row.value
  if (
    [...row.id].length > 100 ||
    !validText(value.node_name, 80, true) ||
    Object.keys(value).some(
      (key) => !['node_name', 'target_date', 'show_on_home', 'custom_msg'].includes(key),
    ) ||
    (value.show_on_home !== undefined && ![true, false, 0, 1].includes(value.show_on_home)) ||
    (value.custom_msg !== undefined && !validText(value.custom_msg, 500))
  )
    throw new Error('备份中的时间节点内容无效')
}
