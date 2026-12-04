import { timerApi } from '../api'
import { useAuthStore } from './auth'
import { presenceDeviceId } from '../utils/presence'
import { defineStore } from 'pinia'
import { dayKey, calcStreak, lastNDays } from '../utils/date'
import { db, currentKey, uid, localAccountScope } from '../db'
import { enqueueRecord, enqueueDelete } from '../sync/engine'
import { useLearningSettingsStore } from './learningSettings'
import { useClockStore } from './clock'
import { clockNow } from '../utils/clock'

let ticker = null
let pendingSave = Promise.resolve()
export async function waitForTimerPersistence() {
  await pendingSave.catch(() => {})
}
const MAX_FOCUS_SEC = 180 * 60          // 单颗上限 180 分钟
const MAX_PAUSE_MS = 30 * 60 * 1000    // 单次暂停上限 30 分钟

function loadCurrent() {
  try {
    return JSON.parse(localStorage.getItem(currentKey())) || null
  } catch {
    return null
  }
}

function loadCycle() {
  try {
    const value = JSON.parse(localStorage.getItem(`${currentKey()}:cycle`))
    return { rest: value?.rest || null, cycleCount: Math.max(0, Number(value?.cycleCount) || 0) }
  } catch { return { rest: null, cycleCount: 0 } }
}

// 模式：timer 倒计时（到点自动完成）；stopwatch 正向计时（手动结束）
// 状态：idle → focusing ⇄ paused；180 分钟 / 暂停 30 分钟自动 quit；放弃保留实际时长
export const useTimerStore = defineStore('timer', {
  state: () => ({
    sessions: [],
    loaded: false,
    current: loadCurrent(),
    remoteLease: null, claiming: false, claimGeneration:0, startError: '', leaseLost: !!loadCurrent()?.leaseLost,
    now: clockNow(),
    lastFinished: null, // { session, at, auto }
    failedFinish: null,
    ...loadCycle(),
    persisting: false,
  }),

  getters: {
    isActive: (s) => !!s.current || !!s.rest,
    isResting: (s) => !!s.rest,
    restRemainingSec: (s) => s.rest ? Math.max(0, Math.ceil((s.rest.startedAt + s.rest.plannedSec * 1000 - s.now) / 1000)) : 0,
    contentHistory: (s) => [...new Set([...s.sessions].reverse().map((row) => row.learningContent).filter(Boolean))].slice(0, 50),
    isPaused: (s) => !!s.current?.paused,
    isStopwatch: (s) => s.current?.mode === 'stopwatch',

    elapsedSec(s) {
      if (!s.current) return 0
      const c = s.current
      const failed = s.failedFinish?.sessionId === c.id ? s.failedFinish : null
      if (failed?.auto && c.mode === 'timer') return c.plannedMin * 60
      const end = c.paused ? c.pausedAt : (failed?.at ?? s.now)
      const seconds = Math.max(0, Math.floor((end - c.startedAt - c.pauseAccum) / 1000))
      return failed ? Math.min(seconds, MAX_FOCUS_SEC) : seconds
    },
    plannedSec(s) {
      return s.current && s.current.mode === 'timer' ? s.current.plannedMin * 60 : 0
    },
    remainingSec() {
      if (this.isStopwatch) return 0
      return Math.max(0, this.plannedSec - this.elapsedSec)
    },
    progress() {
      if (this.isStopwatch) return 0
      return this.plannedSec ? Math.min(1, this.elapsedSec / this.plannedSec) : 0
    },

    doneSessions: (s) => s.sessions.filter((x) => x.status === 'done' && !x.conflict_flag && !x.validation_issue),
    // 有效时长包含 done 与 quit（超时/放弃仍计入学习时长）
    effectiveSessions: (s) => s.sessions.filter((x) => (x.status === 'done' || x.status === 'quit') && !x.conflict_flag && !x.validation_issue),
    taskSeconds() {
      const result = {}
      for (const row of this.effectiveSessions) if(row.taskId) result[row.taskId]=(result[row.taskId]||0)+row.actualSec
      return result
    },
    todaySessions() {
      const today = useClockStore().today
      return this.effectiveSessions.filter((x) => x.date === today)
    },
    todayDone() {
      const today = useClockStore().today
      return this.doneSessions.filter((x) => x.date === today)
    },
    todayMin() {
      return this.todaySessions.reduce((a, x) => a + x.actualSec / 60, 0)
    },
    todayCount() {
      return this.todayDone.length
    },
    totalMin() {
      return this.effectiveSessions.reduce((a, x) => a + x.actualSec / 60, 0)
    },
    totalCount() {
      return this.doneSessions.length
    },
    longestSec() {
      return this.effectiveSessions.reduce((m, x) => Math.max(m, x.actualSec || 0), 0)
    },
    streak() {
      return calcStreak(new Set(this.doneSessions.map((x) => x.date)), useClockStore().today)
    },
    last30() {
      const days = lastNDays(30, useClockStore().today)
      const map = Object.fromEntries(days.map((d) => [d, 0]))
      this.effectiveSessions.forEach((x) => {
        if (x.date in map) map[x.date] += x.actualSec / 60
      })
      return days.map((d) => ({ date: d, min: Math.round(map[d]) }))
    },
    subjectMin() {
      const m = {}
      this.effectiveSessions.forEach((x) => {
        m[x.subjectId] = (m[x.subjectId] || 0) + x.actualSec / 60
      })
      return m
    },
    activeDaySet() {
      return new Set(this.effectiveSessions.map((x) => x.date))
    },
  },

  actions: {
    async load(force = false) {
      if (this.loaded && !force) return
      const scope = localAccountScope()
      const sessions = await scope.db.sessions.toArray()
      if (!scope.isCurrent()) return
      this.sessions = sessions
      this.loaded = true
      await this.reconcileCurrent()
    },
    reconcileCurrent() {
      if (!this.current || this.persisting || !this.sessions.some(row => row.id === this.current.id)) return
      // 已提交的记录优先于残留恢复快照，不重新计时或重复播放完成提示。
      return this.tryFinish(false)
    },
    ensureTicker() {
      if (ticker) return
      ticker = setInterval(() => {
        this.now = clockNow()
        this.checkLimits()
      }, 500)
    },
    // 统一结束判定：暂停超 30 分钟 quit；专注超 180 分钟 quit；倒计时到点 done
    checkLimits() {
      if (this.rest) {
        if (this.restRemainingSec === 0 && !this.rest.finished) {
          this.rest.finished = true
          this.saveCycle()
          this.stopTicker()
        }
        return
      }
      const c = this.current
      if (!c || this.failedFinish) return
      if (c.paused) {
        if (this.now - c.pausedAt >= MAX_PAUSE_MS) return this.tryFinish(false, 'pause_timeout')
        return
      }
      // 结束优先级：倒计时到计划时长先判完成（含 180 分钟边界）；正向计时才按 180 分钟上限退出。
      if (c.mode === 'timer' && this.remainingSec <= 0) {
        return this.tryFinish(true)
      }
      if (c.mode !== 'timer' && this.elapsedSec >= MAX_FOCUS_SEC) {
        return this.tryFinish(false, 'timeout')
      }
    },
    // 失败后等待显式重试，不让 ticker 每 500ms 重复写入。
    async tryFinish(auto, reason = 'completed') {
      const sessionId = this.current?.id
      if (!sessionId || this.persisting) return
      const owner = useAuthStore().user?.id, claim = this.claimGeneration
      const at = this.failedFinish?.at ?? clockNow()
      try {
        return await this.finish(auto, '', reason)
      } catch (error) {
        if (owner === useAuthStore().user?.id && claim === this.claimGeneration && this.current?.id === sessionId) {
          const message = error?.name === 'QuotaExceededError' ? '本机存储空间不足，请释放空间后重试' : error?.message || '本机暂时无法保存记录'
          this.failedFinish = { sessionId, auto, reason, at, message }
        }
      }
    },
    retryFinish() {
      const failed = this.failedFinish
      if (!failed || failed.sessionId !== this.current?.id) return
      return this.tryFinish(failed.auto, failed.reason)
    },
    stopTicker() {
      if (ticker && !this.current && (!this.rest || this.rest.finished)) {
        clearInterval(ticker)
        ticker = null
      }
    },
    saveCurrent() {
      if (this.current) localStorage.setItem(currentKey(), JSON.stringify(this.current))
      else localStorage.removeItem(currentKey())
    },
    saveCycle() {
      localStorage.setItem(`${currentKey()}:cycle`, JSON.stringify({ rest: this.rest, cycleCount: this.cycleCount }))
    },
    startRest(previous) {
      const settings = useLearningSettingsStore().value
      const long = this.cycleCount % settings.longBreakEvery === 0
      this.rest = { kind: long ? 'long' : 'short', startedAt: clockNow(), finished: false,
        plannedSec: (long ? settings.longBreakMin : settings.shortBreakMin) * 60,
        nextFocus: { subjectId: previous.subjectId, mode: previous.mode,
          activityType: previous.activityType, learningContent: previous.learningContent || '', taskId: previous.taskId || null } }
      this.now = clockNow()
      this.saveCycle()
      this.ensureTicker()
    },
    endRest() {
      this.rest = null
      this.saveCycle()
      this.stopTicker()
    },
    startNext(subjectId = this.rest?.nextFocus?.subjectId) {
      if (!this.rest?.finished) return
      const next = { ...this.rest.nextFocus, subjectId, plannedMin: useLearningSettingsStore().value.focusMin }
      this.endRest()
      this.start(next)
    },
    resumeOnLoad() {
      this.current = loadCurrent()
      this.leaseLost = !!this.current?.leaseLost
      Object.assign(this, loadCycle())
      this.now = clockNow()
      this.reconcileCurrent()
      if (this.current) {
        this.ensureTicker()
        this.checkLimits() // 息屏/挂起恢复后立即校正
      }
      if (this.rest && !this.rest.finished) { this.ensureTicker(); this.checkLimits() }
    },
    // 切换账号后重建计时状态（每个账号的进行中番茄互不影响）
    resetForAccount() {
      if (ticker) {
        clearInterval(ticker)
        ticker = null
      }
      this.claimGeneration++;this.claiming=false;this.persisting=false;this.remoteLease=null;this.leaseLost=false;this.startError=''
      this.sessions = []
      this.loaded = false
      this.lastFinished = null
      this.failedFinish = null
      this.current = loadCurrent()
      this.leaseLost = !!this.current?.leaseLost
      Object.assign(this, loadCycle())
      this.now = clockNow()
      if (this.current) this.ensureTicker()
      if (this.rest && !this.rest.finished) { this.ensureTicker(); this.checkLimits() }
    },

    async start({ subjectId, mode = 'timer', plannedMin = 25, activityType = '', learningContent = '', taskId = null }) {
      if (this.current || this.rest || this.persisting || this.claiming) return false
      this.startError = ''; this.claiming = true
      const claim=++this.claimGeneration,owner=useAuthStore().user?.id
      const candidate = {
        id: uid('s_'),
        subjectId,
        mode,
        activityType,
        learningContent: String(learningContent).trim().slice(0, 100),
        taskId,
        plannedMin: mode === 'stopwatch' ? 0 : plannedMin,
        startedAt: Math.trunc(clockNow()),
        deviceId: presenceDeviceId(),
        pauseAccum: 0,
        maxPauseMs: 0,
        pausedAt: null,
        paused: false,
      }
      try {
        if(candidate.startedAt < 1767225600000){this.startError='本机时间异常，请联网校准后开始计时';return false}
        if (useAuthStore().isLoggedIn && navigator.onLine !== false) {
          try {
            const lease=await timerApi.start({session_id:candidate.id,device_id:candidate.deviceId,started_at:candidate.startedAt,label:candidate.learningContent})
            if(claim!==this.claimGeneration||owner!==useAuthStore().user?.id)return false
            this.remoteLease=lease
            candidate.onlineLease = true
          } catch (e) {
            if(claim!==this.claimGeneration||owner!==useAuthStore().user?.id)return false
            if (e.status) { this.startError = e.message; this.remoteLease = e.data?.current || null; return false }
          }
        }
        this.current = candidate; this.leaseLost = false
        this.now = clockNow();this.saveCurrent();this.ensureTicker()
        return true
      } finally { if(claim===this.claimGeneration)this.claiming = false }
    },
    pause() {
      if (this.failedFinish) return false
      if (this.current && !this.current.paused) {
        this.current.paused = true
        this.current.pausedAt = clockNow()
        this.saveCurrent()
      }
    },
    resume() {
      if (this.failedFinish) return false
      if (this.leaseLost || this.current?.leaseLost) {
        this.startError = '本机已失去主计时权限，请结束本机记录后重新开始'
        return false
      }
      if (this.current && this.current.paused) {
        const pauseMs = Math.max(0, clockNow() - this.current.pausedAt)
        if (pauseMs >= MAX_PAUSE_MS) return this.tryFinish(false, 'pause_timeout')
        this.current.pauseAccum += pauseMs
        this.current.maxPauseMs = Math.max(this.current.maxPauseMs || 0, pauseMs)
        this.current.paused = false
        this.current.pausedAt = null
        this.now = clockNow()
        this.saveCurrent()
      }
    },
    // auto=true 到点自动完成；reason: completed | timeout | pause_timeout | abandoned
    // note 为本颗番茄备注
    async finish(auto, note = '', reason = 'completed') {
      const c = this.current
      if (!c || this.persisting) return
      const owner=useAuthStore().user?.id,claim=this.claimGeneration
      const recoveryKey = currentKey()
      const failed = this.failedFinish?.sessionId === c.id ? this.failedFinish : null
      if (failed) { auto = failed.auto; reason = failed.reason }
      // 重试沿用首次结算时刻，等待保存不增加有效时长。
      const finishedAt = failed?.at ?? clockNow()
      this.persisting = true
      // 到点后 500ms ticker 可能在本函数 await 期间再次触发；先同步摘除当前计时并停表，
      // 保证一次专注只落库一次（避免重复进入导致同 id 再写 sessions 触发 Dexie 主键冲突）
      this.current = null
      // 提交前仍保留恢复快照；刷新或关闭页面导致事务中断时不能丢掉整次计时。
      this.stopTicker()
      const rawSec = Math.max(
        0,
        Math.floor(
          ((c.paused ? c.pausedAt : finishedAt) - c.startedAt - c.pauseAccum) / 1000
        )
      )
      let actualSec = rawSec
      if (auto && c.mode === 'timer') actualSec = c.plannedMin * 60
      // 规则：真实时长封顶 180 分钟；超时/暂停超时/放弃均记为 quit
      actualSec = Math.min(actualSec, MAX_FOCUS_SEC)
      const status = ['timeout', 'pause_timeout', 'abandoned'].includes(reason) ? 'quit' : 'done'
      // 倒计时在挂起后恢复时仍以原定完成时刻结算，避免回拉重算为挂起时长。
      const endedAt = auto && c.mode === 'timer'
        ? c.startedAt + (c.pauseAccum || 0) + actualSec * 1000
        : c.paused ? c.pausedAt : finishedAt
      let session = {
        id: c.id,
        deviceId: c.deviceId || 'legacy',
        subjectId: c.subjectId,
        mode: c.mode,
        activityType: c.activityType || '',
        learningContent: c.learningContent || '',
        taskId: c.taskId || null,
        plannedMin: c.plannedMin || 0,
        actualSec,
        status,
        end_reason: reason,
        startedAt: c.startedAt,
        endedAt,
        pauseAccum: c.pauseAccum || 0, // 毫秒，累计已恢复的暂停，用于时长扣减
        maxPauseMs: Math.max(c.maxPauseMs || 0,
          c.paused ? Math.max(0, finishedAt - c.pausedAt) : 0),
        date: dayKey(new Date(c.startedAt)), // 跨零点按开始时刻归日
        note: (note || '').trim(),
        createdAt: endedAt,
      }
      let duplicated = false
      pendingSave = db.transaction('rw', db.sessions, db.outbox, db.syncMeta, async () => {
        const existing = await db.sessions.get(session.id)
        if (existing) {
          duplicated = true
          session = existing
          return
        }
        await db.sessions.add(session)
        await enqueueRecord('sessions', session)
      })
      await pendingSave.catch((e) => {
        this.current = c
        this.saveCurrent()
        this.ensureTicker()
        this.persisting = false
        throw e
      })
      localStorage.removeItem(recoveryKey)
      if(owner!==useAuthStore().user?.id||claim!==this.claimGeneration)return session
      this.failedFinish = null
      if (!duplicated) {
        if (!this.sessions.some(row => row.id === session.id)) this.sessions.push(session)
        if (status === 'done' && actualSec > 0) {
          this.cycleCount += 1
          this.startRest(c)
        } else if (status === 'quit') {
          this.cycleCount = 0
          this.saveCycle()
        }
      }
      if (c.deviceId && useAuthStore().isLoggedIn) {
        await timerApi.release({session_id:c.id,device_id:c.deviceId,started_at:Math.trunc(c.startedAt)}).catch(()=>{})
      }
      if(owner!==useAuthStore().user?.id||claim!==this.claimGeneration)return session
      this.remoteLease = null; this.leaseLost = false
      if (!duplicated) this.lastFinished = { session, at: clockNow(), auto: !!auto }
      this.persisting = false
      return session
    },
    // 放弃本颗：保留实际专注时长，记为 quit（不再直接丢弃）
    async abort() {
      if (!this.current) return null
      return this.finish(false, '', 'abandoned')
    },
    async removeSession(id) {
      await enqueueDelete('sessions', id)
      this.sessions = this.sessions.filter((x) => x.id !== id)
    },
    async updateSession(id, patch) {
      const { patchRecord } = await import('../sync/engine')
      const row = await patchRecord('sessions', id, patch)
      const i = this.sessions.findIndex((x) => x.id === id)
      if (i >= 0) {
        if (row) this.sessions[i] = row
      }
    },
    async clearAll() {
      await db.sessions.clear()
      this.sessions = []
      this.current = null
      this.rest = null
      this.cycleCount = 0
      this.saveCycle()
      this.lastFinished = null
      this.saveCurrent()
      this.failedFinish = null
      this.stopTicker()
    },
  },
})
