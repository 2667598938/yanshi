// CSV 导出：统一转义逗号、双引号、换行，并把毫秒时间戳转成本地时间。
import { fmtClock } from './time'

export function csvCell(value) {
  let text = value == null ? '' : String(value)
  const needsQuotes = /[",\r\n]/.test(text) || text !== text.trim()
  // 检查前导制表符、换行和忽略空白后的半角或全角公式前缀。
  const startsWithControl = /^[^\S\t\r\n]*[\t\r\n]/u.test(text)
  const startsWithFormula = /^[=+@＝＋＠－-]/u.test(text.trimStart())
  if (startsWithControl || startsWithFormula) text = "'" + text
  if (needsQuotes) {
    return '"' + text.replace(/"/g, '""') + '"'
  }
  return text
}

export function buildSessionsCsv(rows, subjectName, activityName) {
  const head = ['日期', '开始时间', '模式', '科目', '学习类型', '时长(分钟)', '备注']
  const lines = rows.map((s) => {
    const start = s.startedAt == null ? '' : fmtClock(s.startedAt)
    const mode = s.mode === 'stopwatch' ? '正向计时' : '番茄钟'
    return [
      csvCell(s.date),
      csvCell(start),
      csvCell(mode),
      csvCell(subjectName(s)),
      csvCell(activityName(s)),
      csvCell(Math.round((s.actualSec || 0) / 60)),
      csvCell(s.note || ''),
    ].join(',')
  })
  return '\ufeff' + [head.map(csvCell).join(','), ...lines].join('\r\n')
}
