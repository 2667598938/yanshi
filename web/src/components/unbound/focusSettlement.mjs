import { normalizeMode, formatClock } from './focusVisuals.mjs'
const completionTitles={pomodoro:'收获一个番茄',countdown:'时间流尽',stopwatch:'专注已完成',micro:'微起步完成',mock:'考试计时完成',rest:'休息结束'}
export function settlementCopy({mode, outcome, actualSec, preview=false}) {
  const valid=['completed','ended','abandoned','timeout','conflict'].includes(outcome)?outcome:'ended'
  return {mode:normalizeMode(mode),outcome:valid,title:preview?'动效演示结束':valid==='completed'?completionTitles[normalizeMode(mode)]:({ended:'本轮计时结束',abandoned:'已放弃本轮',timeout:'计时达到限制',conflict:'记录待确认'})[valid],time:formatClock(actualSec),description:preview?'仅演示，不写入学习记录':mode==='rest'?'本轮休息时长':valid==='conflict'?'请核对记录后确认':'本轮有效时长',celebrate:valid==='completed',preview}
}
