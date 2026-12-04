import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { db, currentKey, localAccountScope } from '../src/db'
import { useTimerStore } from '../src/stores/timer'
import { enqueueRecord } from '../src/sync/engine'

vi.mock('../src/sync/engine', () => ({ enqueueRecord: vi.fn(), enqueueDelete: vi.fn() }))
const base = 1767268800000
let timer
beforeEach(async () => {
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(base)
  await db.open()
  timer = useTimerStore()
})
afterEach(async () => {
  timer.current = null
  timer.rest = null
  timer.stopTicker()
  await db.delete()
})

it('结束记录事务提交前保留可恢复的当前计时，提交后才清除', async () => {
  await timer.start({ subjectId: 'math', mode: 'stopwatch' })
  const current = { ...timer.current }, key = currentKey()
  atMinute(5)
  const source = localAccountScope().db
  const transaction = source.transaction.bind(source)
  let commit
  vi.spyOn(source, 'transaction').mockImplementationOnce((...args) => new Promise((resolve, reject) => {
    commit = () => transaction(...args).then(resolve, reject)
  }))
  const pending = timer.finish(false)
  try {
    expect(timer.current).toBeNull()
    expect(JSON.parse(localStorage.getItem(key))).toMatchObject({ id: current.id, startedAt: current.startedAt })
    expect(timer.persisting).toBe(true)
  } finally { commit(); await pending }
  expect(localStorage.getItem(key)).toBeNull()
  expect(await db.sessions.get(current.id)).toMatchObject({ actualSec: 300 })
})

it('结束记录事务失败仍保留原计时，重试只写入一次', async () => {
  await timer.start({ subjectId: 'math', mode: 'stopwatch' })
  const current = { ...timer.current }, key = currentKey()
  atMinute(5)
  const source = localAccountScope().db
  vi.spyOn(source, 'transaction').mockRejectedValueOnce(new Error('synthetic storage failure'))
  await expect(timer.finish(false)).rejects.toThrow('synthetic storage failure')
  expect(timer.current.id).toBe(current.id)
  expect(JSON.parse(localStorage.getItem(key)).id).toBe(current.id)
  expect(timer.persisting).toBe(false)
  await timer.finish(false)
  expect(await db.sessions.count()).toBe(1)
  expect(localStorage.getItem(key)).toBeNull()
})
const atMinute = (n) => vi.setSystemTime(base + n * 60000)

it('恢复已保存的计时返回原记录，不改写时长、备注或重复通知', async () => {
  await timer.start({ subjectId: 'math', mode: 'stopwatch' })
  const original = { ...timer.current, actualSec: 300, endedAt: base + 5 * 60000, status: 'done', note: '原备注', _rev: 4 }
  await db.sessions.add(original)
  timer.sessions = [original]
  atMinute(10)
  const result = await timer.finish(false, '恢复后误填的备注')
  expect(result).toMatchObject({ actualSec: 300, endedAt: original.endedAt, note: '原备注', _rev: 4 })
  expect(await db.sessions.count()).toBe(1)
  expect(enqueueRecord).not.toHaveBeenCalled()
  expect(timer.lastFinished).toBeNull()
  expect(timer.cycleCount).toBe(0)
})

it('同步队列约束失败不能误当成记录已存在，事务回滚后仍可重试', async () => {
  await timer.start({ subjectId: 'math', mode: 'stopwatch' })
  const id = timer.current.id
  atMinute(5)
  enqueueRecord.mockRejectedValueOnce(Object.assign(new Error('synthetic outbox constraint'), { name: 'ConstraintError' }))
  await expect(timer.finish(false)).rejects.toThrow('synthetic outbox constraint')
  expect(await db.sessions.count()).toBe(0)
  expect(timer.current.id).toBe(id)
  expect(JSON.parse(localStorage.getItem(currentKey())).id).toBe(id)
  expect(timer.persisting).toBe(false)
  await timer.finish(false)
  expect(await db.sessions.count()).toBe(1)
})

it('同步刷新先载入同一记录时，保存完成不会重复增加内存统计', async () => {
  await timer.start({ subjectId: 'math', mode: 'stopwatch' })
  atMinute(5)
  enqueueRecord.mockImplementationOnce(async (_table, session) => {
    timer.sessions = [{ ...session, _rev: 1 }]
  })
  await timer.finish(false)
  expect(await db.sessions.count()).toBe(1)
  expect(timer.sessions).toHaveLength(1)
  expect(timer.sessions[0]._rev).toBe(1)
  expect(timer.totalMin).toBe(5)
})

it('启动恢复时清除已完成记录的残留快照，不让已结束计时复活', async () => {
  await timer.start({ subjectId: 'math', mode: 'stopwatch' })
  const original = { ...timer.current, actualSec: 300, endedAt: base + 5 * 60000, status: 'done', note: '' }
  await db.sessions.add(original)
  timer.sessions = [original]
  atMinute(6)
  timer.resumeOnLoad()
  await vi.waitFor(() => expect(timer.current).toBeNull())
  await vi.waitFor(() => expect(timer.persisting).toBe(false))
  expect(localStorage.getItem(currentKey())).toBeNull()
  expect(timer.lastFinished).toBeNull()
  expect(enqueueRecord).not.toHaveBeenCalled()
})

it('自动结束保存失败会提示一次并停止重复写入，重试保留原完成时刻', async () => {
  await timer.start({ subjectId: 'math', plannedMin: 25 })
  atMinute(25); timer.now = Date.now()
  const rejected = Promise.reject(new Error('synthetic auto-save failure'))
  rejected.catch(() => {})
  const finish = vi.spyOn(timer, 'finish').mockReturnValueOnce(rejected)
  await timer.checkLimits()
  expect(timer.failedFinish).toMatchObject({ sessionId: timer.current.id, auto: true, message: 'synthetic auto-save failure' })
  for (let i = 0; i < 5; i++) await timer.checkLimits()
  expect(finish).toHaveBeenCalledTimes(1)
  atMinute(40)
  await timer.retryFinish()
  expect(timer.failedFinish).toBeNull()
  expect(await db.sessions.count()).toBe(1)
  expect(timer.lastFinished.session).toMatchObject({ actualSec: 1500, endedAt: base + 25 * 60000 })
})

it('真实自动结束事务失败不会丢计时，重试保存后才开始休息', async () => {
  await timer.start({ subjectId: 'math', plannedMin: 25 })
  const id = timer.current.id
  atMinute(25); timer.now = Date.now()
  vi.spyOn(localAccountScope().db, 'transaction').mockRejectedValueOnce(new Error('synthetic disk full'))
  const original = timer.finish.bind(timer)
  vi.spyOn(timer, 'finish').mockImplementation((...args) => {
    const pending = original(...args)
    pending.catch(() => {}) // 旧实现不处理 ticker 的拒绝；避免测试自身产生未处理拒绝。
    return pending
  })
  await timer.checkLimits()
  await vi.waitFor(() => expect(timer.persisting).toBe(false))
  expect(timer.failedFinish?.sessionId).toBe(id)
  expect(timer.rest).toBeNull()
  expect(JSON.parse(localStorage.getItem(currentKey())).id).toBe(id)
  expect(await db.sessions.count()).toBe(0)
  await timer.retryFinish()
  expect(await db.sessions.count()).toBe(1)
  expect(timer.rest).not.toBeNull()
  expect(timer.cycleCount).toBe(1)
})

it.each([
  { pause: false, minute: 181, seconds: 10800, reason: 'timeout', endedAt: base + 181 * 60000 },
  { pause: true, minute: 36, seconds: 300, reason: 'pause_timeout', endedAt: base + 5 * 60000 },
])('自动 $reason 失败后的等待不增加学习时长或暂停时长', async ({ pause, minute, seconds, reason, endedAt }) => {
  await timer.start({ subjectId: 'math', mode: 'stopwatch' })
  if (pause) { atMinute(5); timer.pause() }
  atMinute(minute); timer.now = Date.now()
  const rejected = Promise.reject(new Error('synthetic storage failure')); rejected.catch(() => {})
  vi.spyOn(timer, 'finish').mockReturnValueOnce(rejected)
  await timer.checkLimits()
  atMinute(minute + 15); timer.now = Date.now()
  expect(timer.elapsedSec).toBe(seconds)
  expect(timer.pause()).toBe(false); expect(timer.resume()).toBe(false)
  await timer.retryFinish()
  expect(timer.lastFinished.session).toMatchObject({ actualSec: seconds, end_reason: reason, endedAt })
  if (pause) expect(timer.lastFinished.session.maxPauseMs).toBe(31 * 60000)
})

it('等待旧计时保存失败时切换账号，不把旧错误带到新账号', async () => {
  await timer.start({ subjectId: 'math', plannedMin: 25 })
  let reject
  vi.spyOn(timer, 'finish').mockImplementationOnce(() => new Promise((_, fail) => { reject = fail }))
  const pending = timer.tryFinish(true)
  timer.resetForAccount()
  reject(new Error('old account storage error'))
  await pending
  expect(timer.failedFinish).toBeNull()
})

it('25 分钟有效专注和 10 分钟暂停序列化一致', async () => {
  timer.start({ subjectId: 'math', mode: 'stopwatch' })
  atMinute(10); timer.pause()
  atMinute(20); timer.resume()
  atMinute(35)
  const result = await timer.finish(false)
  expect(result.actualSec).toBe(1500)
  expect(result.pauseAccum).toBe(600000)
  expect(result.maxPauseMs).toBe(600000)
  expect((result.endedAt - result.startedAt - result.pauseAccum) / 1000).toBe(1500)
})

it('多次暂停累计 35 分钟，每次小于 30 分钟仍正常完成', async () => {
  timer.start({ subjectId: 'math', mode: 'stopwatch' })
  atMinute(5); timer.pause()
  atMinute(15); timer.resume()
  atMinute(20); timer.pause()
  atMinute(45); timer.resume()
  atMinute(50)
  const result = await timer.finish(false)
  expect(result.status).toBe('done')
  expect(result.actualSec).toBe(900)
  expect(result.pauseAccum).toBe(35 * 60000)
  expect(result.maxPauseMs).toBe(25 * 60000)
})

it('后台暂停超过上限直接恢复也会判为暂停超时', async () => {
  timer.start({ subjectId: 'math', mode: 'stopwatch' })
  atMinute(5); timer.pause()
  atMinute(36)
  const result = await timer.resume()
  expect(result.status).toBe('quit')
  expect(result.end_reason).toBe('pause_timeout')
  expect(result.actualSec).toBe(300)
  expect(result.maxPauseMs).toBe(31 * 60000)
})

it('暂停中手动结束不计入尚未恢复的暂停', async () => {
  timer.start({ subjectId: 'math', mode: 'stopwatch' })
  atMinute(5); timer.pause()
  atMinute(15)
  const result = await timer.finish(false)
  expect(result.actualSec).toBe(300)
  expect(result.endedAt).toBe(base + 5 * 60000)
  expect(result.pauseAccum).toBe(0)
})

it('倒计时挂起 5 小时后按先到的 25 分钟完成时刻落库', async () => {
  timer.start({ subjectId: 'math', plannedMin: 25 })
  atMinute(300)
  timer.resumeOnLoad()
  await vi.waitFor(() => expect(timer.lastFinished).not.toBeNull())
  expect(timer.lastFinished.session.actualSec).toBe(1500)
  expect(timer.lastFinished.session.status).toBe('done')
  expect(timer.lastFinished.session.endedAt).toBe(base + 25 * 60000)
  expect(localStorage.getItem(currentKey())).toBeNull()
})

it('180 分钟倒计时到计划时长按正常完成结算', async () => {
  timer.start({ subjectId: 'math', mode: 'timer', plannedMin: 180 })
  atMinute(180)
  timer.now = Date.now()
  timer.checkLimits()
  await vi.waitFor(() => expect(timer.lastFinished).not.toBeNull())
  expect(timer.lastFinished.session).toMatchObject({
    actualSec: 10800,
    status: 'done',
    plannedMin: 180,
  })
  expect(timer.lastFinished.session.end_reason).not.toBe('timeout')
})

it('正向计时超 180 分钟和主动放弃保留时长', async () => {
  timer.start({ subjectId: 'math', mode: 'stopwatch' })
  atMinute(181); timer.now = Date.now(); timer.checkLimits()
  await vi.waitFor(() => expect(timer.lastFinished).not.toBeNull())
  expect(timer.lastFinished.session).toMatchObject({ actualSec: 10800, status: 'quit', end_reason: 'timeout' })
  timer.start({ subjectId: 'math', mode: 'stopwatch' })
  vi.setSystemTime(Date.now() + 5 * 60000)
  expect(await timer.abort()).toMatchObject({ actualSec: 300, status: 'quit', end_reason: 'abandoned' })
})
