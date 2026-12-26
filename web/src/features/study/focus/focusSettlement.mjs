import { fmtClock } from '../../../shared/utils/date.js'

const completionTitles = {
  pomodoro: '收获一个番茄',
  countdown: '时间流尽',
  stopwatch: '专注已完成',
  micro: '微起步完成',
  mock: '考试计时完成',
  rest: '休息结束',
}

const outcomeTitles = {
  ended: '本轮计时结束',
  abandoned: '已放弃本轮',
  timeout: '计时达到限制',
  conflict: '记录待确认',
}

export function settlementCopy({ mode, outcome, actualSec, preview = false }) {
  const visual = { tomato: 'pomodoro', hourglass: 'countdown' }[mode] || mode
  const kind = Object.hasOwn(completionTitles, visual) ? visual : 'pomodoro'
  const completed = outcome === 'completed'
  const result = completed || Object.hasOwn(outcomeTitles, outcome) ? outcome : 'ended'
  const title = completed ? completionTitles[kind] : outcomeTitles[result]
  return {
    mode: kind,
    outcome: result,
    title: preview ? '动效演示结束' : title,
    time: fmtClock(Number.isFinite(actualSec) ? actualSec : 0),
    description: preview
      ? '仅演示，不写入学习记录'
      : kind === 'rest'
        ? '本轮休息时长'
        : result === 'conflict'
          ? '请核对记录后确认'
          : '本轮有效时长',
    celebrate: completed,
    preview,
  }
}
