import { addDaysKey, diffDayKeys, isDayKey } from '../../../shared/utils/date'
import { REASON_MAP } from '../data/subjects'

export function validateExamPlan(plan) {
  const { schoolKey, major, subjects } = plan
  if (
    typeof schoolKey !== 'string' ||
    [...schoolKey].length > 32 ||
    typeof major !== 'string' ||
    [...major].length > 80
  )
    throw new Error('请检查院校和专业名称')
  if (
    !Array.isArray(subjects) ||
    subjects.length > 12 ||
    new Set(subjects.map((s) => s.id)).size !== subjects.length
  )
    throw new Error('请选择不重复的科目，最多 12 门')
  const rows = subjects.map(({ id, target, total }) => {
    if (
      typeof id !== 'string' ||
      !id.trim() ||
      id.length > 100 ||
      !Number.isInteger(target) ||
      !Number.isInteger(total) ||
      target < 1 ||
      target > total ||
      total > 1000
    )
      throw new Error('目标分和满分须为 1 至 1000 的整数，目标分不能超过满分')
    return { id, target, total }
  })
  return { schoolKey, major: major.trim(), subjects: rows }
}

export function taskDay(task) {
  return task.scheduledDay || task.dueDate || ''
}

export function remainingMinutes(task, seconds) {
  return Math.max(0, (Number(task.estimatedMin) || 0) - Math.floor((seconds?.[task.id] || 0) / 60))
}

// One row per subject/chapter. Counts describe the learner's own open questions.
export function weakChapters(mistakes, now) {
  const points = new Map()
  for (const m of mistakes) {
    if (m.mastered) continue
    const name = String(m.chapter || '').trim() || '未分章节'
    const key = JSON.stringify([m.subjectId, name])
    const point = points.get(key) || {
      key,
      subjectId: m.subjectId,
      name,
      count: 0,
      due: 0,
      failed: 0,
    }
    point.count++
    if (!m.reviewPaused && m.nextReviewAt && m.nextReviewAt <= now) point.due++
    if (m.history?.at(-1)?.remembered === false) point.failed++
    points.set(key, point)
  }
  return [...points.values()].sort(
    (a, b) => b.due - a.due || b.failed - a.failed || b.count - a.count,
  )
}

export function assessSubjects(targets, active, mistakes, papers, now) {
  const points = weakChapters(mistakes, now)
  const counts = new Map()
  for (const { name } of active) counts.set(name, (counts.get(name) || 0) + 1)
  return targets.flatMap((target) => {
    const subject = active.find((s) => s.id === target.id)
    if (!subject) return []
    const chapters = points.filter((p) => p.subjectId === subject.id)
    const due = chapters.reduce((sum, p) => sum + p.due, 0)
    const failed = chapters.reduce((sum, p) => sum + p.failed, 0)
    // Free-text legacy subjects must match uniquely, and marks need a known scale.
    const latest =
      counts.get(subject.name) === 1
        ? papers
            .filter((p) => p.subject === subject.name && p.total_score === target.total)
            .reduce((last, p) => (!last || last.id < p.id ? p : last), null)
        : null
    const gap = latest ? Math.max(0, target.target - latest.score) : null
    const weight = 1 + Math.min(2, due * 0.5 + failed * 0.5) + (3 * (gap || 0)) / target.total
    const weak = latest?.weak_point?.trim() || ''
    const recorded = Date.parse(latest?.created_at)
    const resolved = weak && mistakes.some((item) => {
      if (!item.mastered || item.subjectId !== subject.id || item.chapter?.trim() !== weak)
        return false
      const at = item.history?.at(-1)?.at || item.updatedAt
      return Number.isInteger(at) && at > 0 && recorded <= at
    })
    const topic = chapters[0]?.name || (resolved ? '' : weak)
    return [{ ...target, name: subject.name, due, failed, latest, gap, weight, topic }]
  })
}

// The token covers plan-relevant local changes, including writes made in a different tab.
export function taskEffort(tasks, sessions) {
  const subjects = new Map(tasks.map((t) => [t.id, t.subjectId]))
  const result = Object.create(null)
  for (const row of sessions) {
    if (!row.taskId) continue
    // 删除任务不抹去历史投入。仍在排期中的任务只计入本科目的有效时长。
    if (subjects.has(row.taskId) && (!row.subjectId || subjects.get(row.taskId) !== row.subjectId))
      continue
    result[row.taskId] = (result[row.taskId] || 0) + row.actualSec
  }
  return result
}

export function taskSnapshot(rows, sessions = [], today) {
  const effective = sessions.filter(
    (s) => ['done', 'quit'].includes(s.status) && !s.conflict_flag && !s.validation_issue,
  )
  const effort = taskEffort(rows, effective)
  const spent = effective.reduce((sum, s) => sum + (s.date === today ? s.actualSec : 0), 0)
  return JSON.stringify([
    spent,
    rows
      .map((t) => [
        t.id, taskDay(t), t.done, t.estimatedMin, t.subjectId, t.originalScheduledDay,
        Boolean(t.weeklyPractice), effort[t.id] || 0,
      ])
      .sort(),
  ])
}

export function weeklyPlan({
  today,
  examDate,
  budget,
  block,
  todayMinutes,
  minutesLeft,
  subjects,
  tasks,
  seconds,
}) {
  if (!isDayKey(today) || !Number.isInteger(budget) || budget <= 0 || budget > 1440) return []
  const days = []
  const used = new Map(subjects.map((s) => [s.id, 0]))
  for (let i = 0; i < 7; i++) {
    const date = addDaysKey(today, i)
    if (!isDayKey(date) || (examDate && date >= examDate)) break
    const booked = tasks.filter((t) => taskDay(t) === date)
    const open = booked.filter((t) => !t.done)
    const unknown = open.filter((t) => !t.estimatedMin).length
    const reserved = open.reduce(
      (sum, t) => sum + (t.estimatedMin ? remainingMinutes(t, seconds) : block),
      0,
    )
    for (const task of booked) {
      if (used.has(task.subjectId))
        used.set(task.subjectId, used.get(task.subjectId) + (task.estimatedMin || block))
    }
    let free = Math.max(
      0,
      (i ? budget : Math.min(budget - Math.ceil(todayMinutes), minutesLeft)) - reserved,
    )
    const day = { date, free, reserved, spent: i ? 0 : Math.ceil(todayMinutes), unknown, items: [] }
    days.push(day)
    const available = subjects.filter(
      (s) =>
        !booked.some((t) => t.subjectId === s.id) &&
        !tasks.some(
          (t) => t.weeklyPractice && t.originalScheduledDay === date && t.subjectId === s.id,
        ),
    )
    const sprint = examDate && diffDayKeys(date, examDate) <= 14
    while (free >= 5 && available.length && day.items.length < 3) {
      // Weighted fair scheduling gives more time to weak subjects without starving the rest.
      const rank = (s) => (used.get(s.id) + block) / s.weight
      available.sort((a, b) => rank(a) - rank(b))
      const s = available.shift()
      const minutes = Math.min(free, block)
      const reason = REASON_MAP[s.latest?.error_reason]?.name
      const action = s.due && !i ? '重做到期错题' : s.topic || sprint ? '回顾薄弱点' : '限时练习'
      const criteria = s.topic
        ? '独立重做「' + s.topic + '」相关题目，说明失分原因并写出检查步骤。'
        : sprint
          ? '合上资料重述核心框架，查漏补缺，标记仍不确定的内容。'
          : '完成一组真题并核对答案，把有疑问的题目收录进错题本。'
      day.items.push({
        subjectId: s.id,
        scheduledDay: date,
        title: (s.name + ' · ' + action).slice(0, 200),
        estimatedMin: minutes,
        phase: sprint ? 'sprint' : 'intensive',
        acceptCriteria: (criteria + (reason ? ' 最近一次真题错因：' + reason + '。' : '')).slice(
          0,
          500,
        ),
      })
      used.set(s.id, used.get(s.id) + minutes)
      free -= minutes
    }
    // Match the server's coverage reasons without changing which items are scheduled.
    day.coverage = subjects.map(({ id }) => {
      const item = day.items.find((row) => row.subjectId === id)
      let reason
      if (item) reason = 'suggested'
      else if (booked.some((row) => row.subjectId === id)) reason = 'existing_task'
      else if (tasks.some((row) =>
        row.weeklyPractice && row.originalScheduledDay === date && row.subjectId === id
      )) reason = 'original_slot'
      else reason = free < 5 ? 'insufficient_time' : 'daily_limit'
      return { id, reason, minutes: item?.estimatedMin || 0 }
    })
  }
  return days
}
