import { addDaysKey, dayKey, fmtMinutes, isDayKey } from '../../utils/date'
import { ACTIVITY_MAP } from '../../data/subjects'

// Sessions are already scoped to the active account and validated by the timer store.
function localTime(ms) {
  if (!Number.isFinite(ms)) return null
  const date = new Date(ms + 8 * 3600000)
  return Number.isFinite(date.getTime()) ? date : null
}

function duration(seconds) {
  return seconds < 60 ? seconds + ' 秒' : fmtMinutes(seconds / 60)
}

export function collectAchievements(timer, tasks, today) {
  const done = timer.doneSessions
  const dates = new Set(done.map((s) => s.date).filter(isDayKey))
  const last = dates.has(today) ? today : addDaysKey(today, -1)
  const first = addDaysKey(last, 1 - timer.streak)
  const completed = tasks.filter((t) => t.done)
  const activity = (type) => done.filter((s) => s.activityType === type)
  const results = []
  // Order matches the 4 × 4 artwork. The stable id, not the translated title, identifies a sticker.
  function add(id, title, metric, hint, records, unit = '次', count = records.length) {
    results.push({ id, title, metric, hint, records, unit, count, tile: results.length })
  }
  add('tomato', '番茄收藏家', '完成番茄', '让一次番茄倒计时自然结束。', timer.pomodoros, '颗')
  add('books', '计划行动派', '完成任务', '在任务清单中勾选一项已完成的任务。', completed, '项')
  add(
    'flame',
    '自律小火苗',
    '连续学习',
    '每天完成一次专注，延续连续学习天数。',
    done.filter((s) => s.date >= first && s.date <= last),
    '天',
    timer.streak,
  )
  add(
    'cup',
    '深度专注家',
    '单次满 45 分钟',
    '完成一次不少于 45 分钟的专注。',
    done.filter((s) => s.actualSec >= 2700),
  )
  add(
    'cat',
    '猫伴时光',
    '累计专注',
    '开始计时，留下第一段专注时光。',
    timer.effectiveSessions.filter((s) => s.actualSec > 0),
    '秒',
    Math.round(timer.totalMin * 60),
  )
  add(
    'watch',
    '自由计时员',
    '正向计时',
    '用正向计时完成一次学习。',
    done.filter((s) => s.mode === 'stopwatch'),
  )
  add(
    'sun',
    '晨光领跑者',
    '清晨专注',
    '早上 5 点到 9 点之间开始一次专注并完成它（北京时间）。',
    done.filter((s) => {
      const hour = localTime(s.startedAt)?.getUTCHours()
      return hour >= 5 && hour < 9
    }),
  )
  add(
    'moon',
    '晚自习常客',
    '晚间专注',
    '晚上 7 点到午夜之间开始一次专注并完成它（北京时间）。',
    done.filter((s) => localTime(s.startedAt)?.getUTCHours() >= 19),
  )
  add(
    'calendar',
    '日积月累',
    '学习打卡',
    '完成一次专注，每天计一次。',
    done.filter((s) => dates.has(s.date)),
    '天',
    dates.size,
  )
  add(
    'target',
    '有的放矢',
    '关联任务专注',
    '从一项任务出发，完成一次关联专注。',
    done.filter((s) => s.taskId),
  )
  add('pencil', '解题能手', '刷题专注', '选择「刷题」并完成一次专注。', activity('practice'))
  add('headphones', '课堂捕手', '听课专注', '选择「听课」并完成一次专注。', activity('listen'))
  add('star', '温故知新', '复盘专注', '选择「复盘」并完成一次专注。', activity('review'))
  const subjects = done.filter((s) => s.subjectId)
  add(
    'cap',
    '学科探索家',
    '专注过的科目',
    '选定科目并完成一次专注。',
    subjects,
    '门',
    new Set(subjects.map((s) => s.subjectId)).size,
  )
  add('book', '记忆高手', '背诵专注', '选择「背诵」并完成一次专注。', activity('recite'))
  add('seed', '成长的脚步', '完成专注', '完成第一次专注，让种子发芽。', done)
  return results
}

export function amount(item) {
  return item.id === 'cat' ? duration(item.count) : item.count + ' ' + item.unit
}

// Match days and subjects to one representative session each. Never sort store arrays in place.
export function recentEntries(item, subjectName) {
  const task = item.id === 'books'
  const time = (row) => (task ? row.doneAt : row.startedAt)
  const rows = [...item.records].sort((a, b) =>
    task
      ? (time(b) || 0) - (time(a) || 0)
      : String(b.date || '').localeCompare(a.date || '') || (time(b) || 0) - (time(a) || 0),
  )
  const seen = new Set()
  const entries = []
  for (const row of rows) {
    const key = item.unit === '天' ? row.date : item.id === 'cap' ? row.subjectId : row.id
    if (seen.has(key)) continue
    seen.add(key)
    const when = time(row)
    const local = localTime(when)
    const date = task ? (local ? dayKey(new Date(when)) : '') : row.date
    const hour = local?.toISOString().slice(11, 16)
    const subject = !task && subjectName(row.subjectId)
    const title = task
      ? row.title
      : item.id === 'cap'
        ? subject
        : row.learningContent?.trim() ||
          [subject, ACTIVITY_MAP[row.activityType]?.name].filter(Boolean).join(' · ')
    entries.push({
      id: row.id,
      title,
      date: [date, hour].filter(Boolean).join(' '),
      result: task ? '已完成' : duration(row.actualSec),
    })
    if (entries.length === 5) break
  }
  return entries
}
