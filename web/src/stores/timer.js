import { focusDayPolicy, projectFocusDays, studyDayRows } from '../utils/focusDays'
import { activeSnapshot, mirrorActive, sameSnapshot, writeActive } from './timerSnapshot'
import { toast } from '../composables/useToast'
import { timerApi } from '../api'
import { http } from '../api/http'
import { useAuthStore } from './auth'
import { presenceDeviceId } from '../utils/presence'
import { defineStore } from 'pinia'
import { dayKey, calcStreak, lastNDays } from '../utils/date'
import { activeAccountId, db, currentKey, localAccountScope, uid } from '../db'
import { enqueueRecord, enqueueDelete } from '../sync/engine'
import { useLearningSettingsStore } from './learningSettings'
import { useClockStore } from './clock'
import { clockNow } from '../utils/clock'

let ticker = null
let pendingSave = Promise.resolve()
export async function waitForTimerPersistence() {
  await pendingSave.catch(() => {})
}
const MAX_FOCUS_SEC = 180 * 60 // 单颗上限 180 分钟
const MAX_PAUSE_MS = 30 * 60 * 1000 // 单次暂停上限 30 分钟

function loadCurrent(key = currentKey()) {
  try {
    return JSON.parse(localStorage.getItem(key)) || null
  } catch {
    return null
  }
}

function clearSavedCurrent(key, sessionId) {
  if (loadCurrent(key)?.id === sessionId) localStorage.removeItem(key)
}

// 跨标签页只允许一个活动计时。Web Locks 提供原子互斥，缺失时退化为快照检查。
const START_LOCK = 'yanshi:timer-start-lock'
const STALE_CURRENT_MS = MAX_FOCUS_SEC * 1000 + 5 * 60 * 1000

async function withStartLock(fn) {
  if (typeof navigator !== 'undefined' && navigator.locks?.request) {
    let value = false
    await navigator.locks.request(START_LOCK, { ifAvailable: true }, async (lock) => {
      if (lock) value = await fn()
    })
    return value
  }
  // 无 Web Locks 的浏览器只能依赖持久化快照检查；锁不可用时不伪造已加锁。
  return fn()
}

// 超过单颗上限仍未结算的进行中快照视为崩溃残留；只在确实存在旧快照时清理。
function staleSnapshot() {
  const snapshot = loadCurrent()
  if (!snapshot?.id) return null
  const startedAt = Number(snapshot.startedAt) || 0
  if (!startedAt || clockNow() - startedAt <= STALE_CURRENT_MS) return null
  localStorage.removeItem(currentKey())
  return snapshot
}

// 其他标签页留下的进行中快照。超过单颗上限仍未结算的视为崩溃残留并清理。
function blockingSnapshot() {
  staleSnapshot()
  return loadCurrent()
}

function loadCycle() {
  try {
    const value = JSON.parse(localStorage.getItem(`${currentKey()}:cycle`))
    return { rest: value?.rest || null, cycleCount: Math.max(0, Number(value?.cycleCount) || 0) }
  } catch {
    return { rest: null, cycleCount: 0 }
  }
}

function isCountedPomodoro({ mode, plannedMin, actualSec }) {
  if (mode === 'stopwatch') return false
  // Older records can lack the planned duration needed to identify an early finish.
  const finishedEarly =
    mode === 'timer' &&
    Number.isFinite(plannedMin) &&
    plannedMin > 0 &&
    Number.isFinite(actualSec) &&
    actualSec >= 0 &&
    actualSec < plannedMin * 60
  return !finishedEarly
}

// 模式：timer 倒计时（到点自动完成）；stopwatch 正向计时（手动结束）
// 状态：idle → focusing ⇄ paused；180 分钟 / 暂停 30 分钟自动 quit；放弃保留实际时长
export const useTimerStore = defineStore('timer', {
  state: () => ({
    sessions: [],
    loaded: false,
    current: loadCurrent(),
    remoteLease: null,
    claiming: false,
    claimGeneration: 0,
    startError: '',
    leaseLost: !!loadCurrent()?.leaseLost,
    now: clockNow(),
    reviewedFocusId: null,
    reviewPendingFocusId: null,
    lastFinished: null, // { session, at, auto }
    ...loadCycle(),
    persisting: false,
  }),

  getters: {
    isActive: (s) => !!s.current || !!s.rest,
    isResting: (s) => !!s.rest,
    restRemainingSec: (s) =>
      s.rest
        ? Math.max(0, Math.ceil((s.rest.startedAt + s.rest.plannedSec * 1000 - s.now) / 1000))
        : 0,
    contentHistory: (s) =>
      [
        ...new Set(
          [...s.sessions]
            .reverse()
            .map((row) => row.learningContent)
            .filter(Boolean),
        ),
      ].slice(0, 50),
    isPaused: (s) => !!s.current?.paused,
    isStopwatch: (s) => s.current?.mode === 'stopwatch',

    elapsedSec(s) {
      if (!s.current) return 0
      const c = s.current
      const end = c.paused ? c.pausedAt : s.now
      return Math.max(0, Math.floor((end - c.startedAt - c.pauseAccum) / 1000))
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

    doneSessions: (s) =>
      s.sessions.filter((x) => x.status === 'done' && !x.conflict_flag && !x.validation_issue),
    // 有效时长包含 done 与 quit（超时/放弃仍计入学习时长）
    effectiveSessions: (s) =>
      s.sessions.filter(
        (x) =>
          (x.status === 'done' || x.status === 'quit') && !x.conflict_flag && !x.validation_issue,
      ),
    taskSeconds() {
      const result = {}
      for (const row of this.effectiveSessions)
        if (row.taskId) result[row.taskId] = (result[row.taskId] || 0) + row.actualSec
      return result
    },
    studyDayRows() {
      return studyDayRows(this.effectiveSessions)
    },
    todaySessions() {
      const today = useClockStore().today
      return this.studyDayRows.filter((x) => x.date === today)
    },
    todayEndedSessions() {
      return this.effectiveSessions.filter(
        (x) => projectFocusDays(x).completion === useClockStore().today,
      )
    },
    todayDone() {
      const today = useClockStore().today
      return this.doneSessions.filter((x) => projectFocusDays(x).completion === today)
    },
    todayMin() {
      return this.todaySessions.reduce((a, x) => a + x.actualSec / 60, 0)
    },
    todayCount() {
      return this.todayDone.filter(isCountedPomodoro).length
    },
    totalMin() {
      return this.effectiveSessions.reduce((a, x) => a + x.actualSec / 60, 0)
    },
    totalCount() {
      return this.doneSessions.filter(isCountedPomodoro).length
    },
    longestSec() {
      return this.effectiveSessions.reduce((m, x) => Math.max(m, x.actualSec || 0), 0)
    },
    streak() {
      return calcStreak(
        new Set(this.doneSessions.map((x) => projectFocusDays(x).completion)),
        useClockStore().today,
      )
    },
    last30() {
      const days = lastNDays(30, useClockStore().today)
      const map = Object.fromEntries(days.map((d) => [d, 0]))
      this.studyDayRows.forEach((x) => {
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
      return new Set(this.studyDayRows.map((x) => x.date))
    },
  },

  actions: {
    async load() {
      if (this.loaded) return
      this.sessions = await db.sessions.toArray()
      this.loaded = true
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
      if (!c) return
      if (c.paused) {
        if (this.now - c.pausedAt >= MAX_PAUSE_MS) this.finish(false, '', 'pause_timeout')
        return
      }
      // 结束优先级：倒计时到计划时长先判完成（含 180 分钟边界）；正向计时才按 180 分钟上限退出。
      if (c.mode === 'timer' && this.remainingSec <= 0) {
        this.finish(true)
        return
      }
      if (c.mode !== 'timer' && this.elapsedSec >= MAX_FOCUS_SEC) {
        this.finish(false, '', 'timeout')
        return
      }
    },
    stopTicker() {
      if (ticker && !this.current && (!this.rest || this.rest.finished)) {
        clearInterval(ticker)
        ticker = null
      }
    },
    saveCurrent() {
      const c = this.current
      if (!c) return false
      const key = currentKey()
      if (activeAccountId() === null) {
        if (!sameSnapshot(loadCurrent(key), c)) return false
        localStorage.setItem(key, JSON.stringify(c))
        return true
      }
      const scope = localAccountScope()
      const claim = this.claimGeneration
      const prior = JSON.parse(JSON.stringify(c))
      c.localRevision = crypto.randomUUID()
      const next = { ...prior, localRevision: c.localRevision }
      const db = scope.db
      pendingSave = db
        .transaction('rw', db.syncMeta, db.sessions, async () => {
          const saved = await activeSnapshot(db, () => loadCurrent(key))
          if (!sameSnapshot(saved, prior) || (await db.sessions.get(c.id))) return false
          scope.assertCurrent()
          await writeActive(db, next)
          return true
        })
        .then(async (ok) => {
          if (ok) await mirrorActive(scope, key)
          return ok
        })
        .catch(() => false)
        .then(async (ok) => {
          if (!ok && scope.isCurrent() && claim === this.claimGeneration && c === this.current) {
            toast('计时状态已变化，本次操作未保存，正在重新读取')
            await this.resumeOnLoad()
          }
          return ok
        })
      return pendingSave
    },
    saveCycle() {
      localStorage.setItem(
        `${currentKey()}:cycle`,
        JSON.stringify({ rest: this.rest, cycleCount: this.cycleCount }),
      )
    },
    startRest(previous) {
      const settings = useLearningSettingsStore().value
      const long = this.cycleCount % settings.longBreakEvery === 0
      this.rest = {
        kind: long ? 'long' : 'short',
        startedAt: clockNow(),
        finished: false,
        plannedSec: (long ? settings.longBreakMin : settings.shortBreakMin) * 60,
        nextFocus: {
          subjectId: previous.subjectId,
          mode: previous.mode,
          activityType: previous.activityType,
          learningContent: previous.learningContent || '',
          taskId: previous.taskId || null,
        },
      }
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
      const next = {
        ...this.rest.nextFocus,
        subjectId,
        plannedMin: useLearningSettingsStore().value.focusMin,
      }
      this.endRest()
      this.start(next)
    },
    async resumeOnLoad() {
      if (this.persisting) return
      const scope = localAccountScope()
      const key = currentKey()
      const claim = this.claimGeneration
      const guest = activeAccountId() === null
      const db = scope.db
      this.persisting = true
      const fallback = () => loadCurrent(key)
      try {
        // A guest with no active snapshot restores the local break synchronously.
        const { snapshot, saved } =
          guest && !fallback()
            ? { snapshot: null, saved: null }
            : await db.transaction('rw', db.syncMeta, db.sessions, async () => {
                const current = guest ? fallback() : await activeSnapshot(db, fallback)
                const saved = current ? await db.sessions.get(current.id) : null
                scope.assertCurrent()
                if (saved && !guest) await writeActive(db, null)
                return { snapshot: saved ? null : current, saved }
              })
        if (!scope.isCurrent() || claim !== this.claimGeneration) return
        if (!guest) await mirrorActive(scope, key)
        else if (saved) clearSavedCurrent(key, saved.id)
        if (!scope.isCurrent() || claim !== this.claimGeneration) return
        this.current = snapshot
        this.leaseLost = !!snapshot?.leaseLost
        if (saved && !this.sessions.some((row) => row.id === saved.id)) this.sessions.push(saved)
        Object.assign(this, loadCycle())
        this.now = clockNow()
      } catch {
        if (scope.isCurrent() && claim === this.claimGeneration)
          toast('计时状态读取失败，请刷新后重试')
        return
      } finally {
        if (claim === this.claimGeneration) this.persisting = false
      }
      this.stopTicker()
      if (this.current) {
        this.ensureTicker()
        this.checkLimits() // 息屏/挂起恢复后立即校正
      }
      if (this.rest && !this.rest.finished) {
        this.ensureTicker()
        this.checkLimits()
      }
    },
    // 切换账号后重建计时状态（每个账号的进行中番茄互不影响）
    resetForAccount() {
      if (ticker) {
        clearInterval(ticker)
        ticker = null
      }
      this.current = null
      this.rest = null
      this.cycleCount = 0
      this.claimGeneration++
      this.claiming = false
      this.persisting = false
      this.remoteLease = null
      this.leaseLost = false
      this.startError = ''
      this.sessions = []
      this.loaded = false
      this.lastFinished = null
      this.reviewedFocusId = null
      this.reviewPendingFocusId = null
      return this.resumeOnLoad()
    },

    async start({
      subjectId,
      mode = 'timer',
      visualMode,
      plannedMin = 25,
      activityType = '',
      learningContent = '',
      taskId = null,
    }) {
      // 挂起超过单颗上限的崩溃残留不应继续占用本机计时入口。
      if (this.current && staleSnapshot()) {
        this.current = null
        this.leaseLost = false
      }
      if (this.current || this.rest || this.persisting || this.claiming) return false
      this.startError = ''
      this.claiming = true
      const claim = ++this.claimGeneration,
        owner = useAuthStore().user?.id
      const guest = activeAccountId() === null
      const scope = localAccountScope()
      const key = currentKey()
      try {
        const started = await withStartLock(async () => {
          // 拿到锁后复查：另一标签页可能在本页检查之后写入快照
          if (this.current || this.rest || this.persisting) {
            this.startError = '本机已有进行中的计时'
            return false
          }
          if (blockingSnapshot()?.id) {
            this.startError = '另一个标签页正在计时，请先结束那边的记录'
            return false
          }
          const candidate = {
            id: uid('s_'),
            ...(guest ? { source: 'guest_local' } : {}),
            subjectId,
            mode,
            visualMode, // Local active snapshot only. Session records retain the existing schema.
            activityType,
            learningContent: String(learningContent).trim().slice(0, 100),
            taskId,
            plannedMin: mode === 'stopwatch' ? 0 : plannedMin,
            startedAt: Math.trunc(clockNow()),
            deviceId: presenceDeviceId(),
            focusDay: focusDayPolicy(),
            pauseIntervals: [],
            pauseAccum: 0,
            maxPauseMs: 0,
            pausedAt: null,
            paused: false,
          }
          if (!guest) candidate.leaseClaimId = crypto.randomUUID()
          if (candidate.startedAt < 1767225600000) {
            this.startError = '本机时间异常，请联网校准后开始计时'
            return false
          }
          if (!guest && useAuthStore().isLoggedIn && navigator.onLine !== false) {
            try {
              const lease = await timerApi.start({
                session_id: candidate.id,
                claim_id: candidate.leaseClaimId,
                device_id: candidate.deviceId,
                started_at: candidate.startedAt,
                label: candidate.learningContent,
              })
              if (claim !== this.claimGeneration || owner !== useAuthStore().user?.id) return false
              this.remoteLease = lease
              candidate.onlineLease = true
              candidate.leaseGeneration = lease?.generation
            } catch (e) {
              if (claim !== this.claimGeneration || owner !== useAuthStore().user?.id) return false
              if (e.status) {
                this.startError = e.message
                this.remoteLease = e.data?.current || null
                return false
              }
            }
          }
          if (!scope.isCurrent() || claim !== this.claimGeneration) return false
          if (!guest) {
            const db = scope.db
            candidate.localRevision = crypto.randomUUID()
            const started = await db.transaction('rw', db.syncMeta, db.sessions, async () => {
              const previous = await activeSnapshot(db, () => loadCurrent(key))
              if (
                previous &&
                clockNow() - previous.startedAt <= STALE_CURRENT_MS &&
                !(await db.sessions.get(previous.id))
              )
                return false
              scope.assertCurrent()
              await writeActive(db, candidate)
              return true
            })
            if (!started) return false
            await mirrorActive(scope, key)
            if (!scope.isCurrent() || claim !== this.claimGeneration) return false
          } else localStorage.setItem(key, JSON.stringify(candidate))
          this.current = candidate
          this.leaseLost = false
          this.now = clockNow()
          this.ensureTicker()
          return true
        }).catch(() => {
          this.startError = '计时锁不可用，请稍后重试'
          return false
        })
        if (!started && !this.startError) {
          this.startError = '另一个标签页正在操作计时，请稍后重试'
        }
        return started
      } finally {
        if (claim === this.claimGeneration) this.claiming = false
      }
    },
    pause() {
      if (this.current && !this.current.paused) {
        this.current.paused = true
        this.current.pausedAt = Math.trunc(clockNow())
        return this.saveCurrent()
      }
    },
    resume() {
      if (this.leaseLost || this.current?.leaseLost) {
        this.startError = '本机已失去主计时权限，请结束本机记录后重新开始'
        return false
      }
      if (this.current && this.current.paused) {
        const pauseMs = Math.max(0, Math.trunc(clockNow()) - this.current.pausedAt)
        if (pauseMs >= MAX_PAUSE_MS) return this.finish(false, '', 'pause_timeout')
        if (Array.isArray(this.current.pauseIntervals)) {
          if (this.current.pauseIntervals.length < 256)
            this.current.pauseIntervals.push([
              this.current.pausedAt,
              this.current.pausedAt + pauseMs,
            ])
          else this.current.pauseIntervals = null
        }
        this.current.pauseAccum += pauseMs
        this.current.maxPauseMs = Math.max(this.current.maxPauseMs || 0, pauseMs)
        this.current.paused = false
        this.current.pausedAt = null
        this.now = clockNow()
        return this.saveCurrent()
      }
    },
    // auto=true 到点自动完成；reason: completed | timeout | pause_timeout | abandoned
    // note 为本颗番茄备注
    async finish(auto, note = '', reason = 'completed') {
      const c = this.current
      if (!c || this.persisting) return
      const scope = localAccountScope()
      const guest = activeAccountId() === null
      const key = currentKey()
      const owner = useAuthStore().user?.id
      const claim = this.claimGeneration
      const sameRun = () =>
        scope.isCurrent() && owner === useAuthStore().user?.id && claim === this.claimGeneration
      this.persisting = true
      // Stop the in-memory timer now, but keep its persisted snapshot until commit.
      this.current = null
      this.stopTicker()
      const stoppedAt = Math.trunc(c.paused ? c.pausedAt : clockNow())
      const rawSec = Math.max(0, Math.floor((stoppedAt - c.startedAt - c.pauseAccum) / 1000))
      let actualSec = rawSec
      if (auto && c.mode === 'timer') actualSec = c.plannedMin * 60
      // 规则：真实时长封顶 180 分钟；超时/暂停超时/放弃均记为 quit
      actualSec = Math.min(actualSec, MAX_FOCUS_SEC)
      const status = ['timeout', 'pause_timeout', 'abandoned'].includes(reason) ? 'quit' : 'done'
      // 倒计时在挂起后恢复时仍以原定完成时刻结算，避免回拉重算为挂起时长。
      const endedAt =
        auto && c.mode === 'timer'
          ? c.startedAt + (c.pauseAccum || 0) + actualSec * 1000
          : stoppedAt
      const session = {
        id: c.id,
        ...(guest && c.source === 'guest_local' ? { source: c.source } : {}),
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
        endedAt: Math.trunc(endedAt),
        ...(c.focusDay
          ? {
              focusDay: { ...c.focusDay },
              pauseIntervals: c.pauseIntervals?.map((pair) => [...pair]) ?? null,
            }
          : {}),
        pauseAccum: c.pauseAccum || 0, // 毫秒，累计已恢复的暂停，用于时长扣减
        maxPauseMs: Math.max(
          c.maxPauseMs || 0,
          c.paused ? Math.max(0, clockNow() - c.pausedAt) : 0,
        ),
        date: dayKey(new Date(c.startedAt)), // 原始开始日供旧报表/导出；个人新口径另做按日投影
        note: (note || '').trim(),
        createdAt: endedAt,
      }
      let saved = session
      const accountDb = scope.db
      pendingSave = accountDb.transaction(
        'rw',
        accountDb.sessions,
        accountDb.outbox,
        accountDb.syncMeta,
        async () => {
          if (!guest) {
            const previous = await activeSnapshot(accountDb, () => loadCurrent(key))
            if (!sameSnapshot(previous, c)) return false
            scope.assertCurrent()
            await writeActive(accountDb, null)
            const original = await accountDb.sessions.get(c.id)
            if (original) {
              saved = original
              return
            }
          }
          await accountDb.sessions.add(session)
          if (!scope.isCurrent()) throw new Error('账号已切换，请在原账号重新保存专注')
          if (!guest) await enqueueRecord('sessions', session)
        },
      )
      try {
        if ((await pendingSave) === false) {
          if (sameRun()) {
            this.persisting = false
            toast('本次计时已在其他页面更新，请核对后再结束')
            await this.resumeOnLoad()
          }
          return
        }
      } catch (error) {
        // Resolve a concurrent save only when the original session exists in this account.
        saved =
          error?.name === 'ConstraintError'
            ? await accountDb.sessions.get(c.id).catch(() => null)
            : null
        if (!saved) {
          if (sameRun()) {
            this.persisting = false
            if (loadCurrent(key)?.id === c.id) {
              this.current = c
              this.ensureTicker()
            }
          }
          throw error
        }
      }
      if (!guest) await mirrorActive(scope, key)
      else clearSavedCurrent(key, c.id)
      if (!sameRun()) return saved
      if (loadCurrent(key)) {
        this.persisting = false
        return saved
      }
      if (!this.sessions.some((row) => row.id === saved.id)) this.sessions.push(saved)
      if (saved === session) {
        if (status === 'done' && actualSec > 0) {
          this.cycleCount += 1
          this.startRest(c)
        } else if (status === 'quit') {
          this.cycleCount = 0
          this.saveCycle()
        }
      }
      if (!guest && c.deviceId && useAuthStore().isLoggedIn) {
        await timerApi
          .release({
            session_id: c.id,
            device_id: c.deviceId,
            started_at: Math.trunc(c.startedAt),
            ...(c.leaseGeneration ? { generation: c.leaseGeneration } : {}),
          })
          .catch(() => {})
      }
      if (!sameRun()) return saved
      this.remoteLease = null
      this.leaseLost = false
      this.lastFinished = { session: saved, visualMode: c.visualMode, at: clockNow(), auto: !!auto }
      this.persisting = false
      return saved
    },
    // 放弃本颗：保留实际专注时长，记为 quit（不再直接丢弃）
    async abort() {
      if (!this.current) return null
      return this.finish(false, '', 'abandoned')
    },
    async saveFocusReview(sessionId, { rating, note }) {
      if (this.reviewPendingFocusId || this.reviewedFocusId === sessionId) return false
      const scope = localAccountScope()
      this.reviewPendingFocusId = sessionId
      try {
        await http.post('/v3/focus-reviews', { session_id: sessionId, rating, note })
        if (!scope.isCurrent()) return false
        this.reviewedFocusId = sessionId
        return true
      } finally {
        if (scope.isCurrent() && this.reviewPendingFocusId === sessionId) {
          this.reviewPendingFocusId = null
        }
      }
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
      const scope = localAccountScope(),
        key = currentKey(),
        guest = activeAccountId() === null
      await scope.db.transaction('rw', scope.db.sessions, scope.db.syncMeta, async () => {
        await scope.db.sessions.clear()
        if (!guest) await writeActive(scope.db, null)
      })
      if (!guest) await mirrorActive(scope, key)
      else localStorage.removeItem(key)
      if (!scope.isCurrent()) return
      this.sessions = []
      this.current = null
      this.rest = null
      this.cycleCount = 0
      this.saveCycle()
      this.lastFinished = null
      this.stopTicker()
    },
  },
})
