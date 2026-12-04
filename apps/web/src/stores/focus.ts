import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { useSessionStore } from './session'

/**
 * 专注计时器状态（PLAN-05，审计 C5-R7 F01–F07/F11 整改版）。
 *
 * 审计拒绝的旧实现：组件内 setInterval 每秒 elapsed+1（后台节流/休眠少计，
 * F02）；番茄钟休息阶段永远不可达（F01）；reset/switchMode 先发旧秒数再清零
 * （F03）；父组件保存一份 focusSeconds、清零不消费子组件计时，同一段可重复
 * 记到多个任务（F04）；3 秒被 Math.max(1, round(3/60))*60 夸大成 60 秒
 * （F05）。
 *
 * 本实现的原则：
 *  - 时长一律由时间戳推导（accumulatedMs + 当前拉伸段 wall time），interval
 *    只负责刷新显示与检查自然结束——节流、休眠、刷新页面都不少计（F02/F07）。
 *  - 状态放在 Pinia store 而不是组件里：切换路由计时继续；刷新/关闭页面通过
 *    sessionStorage（按账号隔离的 key）恢复（F07）。
 *  - 每个计时段有唯一 segmentId；只有 pomodoro 专注段/倒计时/正计时产生
 *    「待使用证据」，休息段不产生。证据只能被消费一次（成功回执后），
 *    失败保留可重试（F04/F11）。
 *  - 权威数值始终是整数秒；分钟只是显示单位，绝不改变持久化值（F05）。
 */

export type FocusMode = 'pomodoro' | 'countdown' | 'stopwatch'
export type PomodoroPhase = 'focus' | 'break'

/** 一段已结束、尚未被任务消费的真实计时证据（整数秒）。 */
export interface FocusEvidence {
  segmentId: string
  mode: FocusMode
  /** pomodoro 专注段为 'focus'；休息段不产生证据；倒计时/正计时为 null。 */
  phase: PomodoroPhase | null
  seconds: number
  finishedAt: number
}

const FOCUS_SECONDS = 25 * 60
const BREAK_SECONDS = 5 * 60
export const CUSTOM_MINUTES_MIN = 1
export const CUSTOM_MINUTES_MAX = 180
/** 与后端 completeTask 的 spent_seconds 上限一致。 */
const EVIDENCE_MAX_SECONDS = 86400
const TICK_MS = 500
const CONSUMED_HISTORY = 20

interface PersistedFocus {
  v: 1
  mode: FocusMode
  phase: PomodoroPhase
  running: boolean
  segmentId: string
  stretchStartedAt: number | null
  accumulatedMs: number
  customMinutes: number
  cycles: number
  evidence: FocusEvidence | null
  savedAt: number
}

function newSegmentId(): string {
  const cryptoObj = typeof crypto !== 'undefined' ? crypto : undefined
  if (cryptoObj?.randomUUID) return cryptoObj.randomUUID()
  return `seg-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
}

export const useFocusStore = defineStore('focus', () => {
  const session = useSessionStore()

  const mode = ref<FocusMode>('pomodoro')
  const pomodoroPhase = ref<PomodoroPhase>('focus')
  const running = ref(false)
  const segmentId = ref('')
  const stretchStartedAt = ref<number | null>(null)
  const accumulatedMs = ref(0)
  const customMinutes = ref(45)
  const customMinutesError = ref('')
  const cycles = ref(0)
  /** 最近一段结束、未被消费/丢弃的证据；成功写入任务前一直保留。 */
  const evidence = ref<FocusEvidence | null>(null)
  /** 已消费段的 id（防止同段二次发出），环状保留最近 CONSUMED_HISTORY 个。 */
  const consumedSegmentIds = ref<string[]>([])
  /** 显示用时钟；interval/visibilitychange 时刷新。 */
  const now = ref(Date.now())

  let ticker: ReturnType<typeof setInterval> | undefined
  let loadedKey = ''

  // ------------------------------------------------------------ elapsed

  const currentElapsedMs = (): number => {
    const stretch = running.value && stretchStartedAt.value !== null
      ? Math.max(0, Date.now() - stretchStartedAt.value)
      : 0
    return accumulatedMs.value + stretch
  }

  /** 精确整数秒（不依赖显示刷新，供证据与测试使用）。 */
  const currentElapsedSeconds = (): number => Math.floor(currentElapsedMs() / 1000)

  const displaySeconds = computed(() => {
    const stretch = running.value && stretchStartedAt.value !== null
      ? Math.max(0, now.value - stretchStartedAt.value)
      : 0
    return Math.floor((accumulatedMs.value + stretch) / 1000)
  })

  const targetSeconds = computed<number | null>(() => {
    if (mode.value === 'stopwatch') return null
    if (mode.value === 'pomodoro') {
      return pomodoroPhase.value === 'break' ? BREAK_SECONDS : FOCUS_SECONDS
    }
    return customMinutesValid(customMinutes.value) ? customMinutes.value * 60 : null
  })

  const remainingSeconds = computed(() => {
    if (targetSeconds.value === null) return displaySeconds.value
    return Math.max(0, targetSeconds.value - displaySeconds.value)
  })

  const progress = computed(() => {
    if (targetSeconds.value === null || targetSeconds.value === 0) return 0
    return Math.min(100, Math.round((displaySeconds.value / targetSeconds.value) * 100))
  })

  const label = computed(() => {
    if (mode.value === 'pomodoro') return pomodoroPhase.value === 'break' ? '休息' : '专注'
    return mode.value === 'countdown' ? '倒计时' : '正计时'
  })

  /** 当前段是否是可产生学习证据的段（休息不是）。 */
  const segmentCountsAsEvidence = computed(
    () => mode.value !== 'pomodoro' || pomodoroPhase.value === 'focus',
  )

  // ------------------------------------------------------------ ticker

  function ensureTicker() {
    if (ticker !== undefined || typeof window === 'undefined') return
    ticker = setInterval(() => {
      now.value = Date.now()
      checkNaturalCompletion()
    }, TICK_MS)
  }

  function releaseTickerIfIdle() {
    if (!running.value && ticker !== undefined) {
      clearInterval(ticker)
      ticker = undefined
    }
  }

  /** 页面从后台回到前台：立即校正显示并检查自然结束（后台 interval 被节流）。 */
  function onVisible() {
    now.value = Date.now()
    checkNaturalCompletion()
  }

  if (typeof document !== 'undefined') {
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible') onVisible()
    })
  }

  // ------------------------------------------------------------ lifecycle

  function beginSegment(nextPhase: PomodoroPhase) {
    segmentId.value = newSegmentId()
    pomodoroPhase.value = nextPhase
    accumulatedMs.value = 0
    stretchStartedAt.value = Date.now()
    running.value = true
    now.value = Date.now()
    ensureTicker()
  }

  /**
   * 开始（新段）或继续（暂停的当前段）。倒计时配置非法时拒绝启动。
   */
  function start(): string | null {
    if (running.value) return null
    if (mode.value === 'countdown') {
      // 输入框当前内容非法（customMinutes 仍保留上一个合法值）或存量值非法都拒绝启动。
      const invalid = customMinutesError.value !== '' || !customMinutesValid(customMinutes.value)
      if (invalid) {
        customMinutesError.value = customMinutesError.value || '倒计时长必须是 1–180 的整数分钟'
        return null
      }
    }
    if (segmentId.value && accumulatedMs.value > 0 && stretchStartedAt.value === null) {
      // 从暂停中继续：同一段、累计时长保留。
      stretchStartedAt.value = Date.now()
      running.value = true
      ensureTicker()
      return segmentId.value
    }
    beginSegment(mode.value === 'pomodoro' ? pomodoroPhase.value : 'focus')
    return segmentId.value
  }

  function pause() {
    if (!running.value) return
    accumulatedMs.value += Math.max(0, Date.now() - (stretchStartedAt.value ?? Date.now()))
    stretchStartedAt.value = null
    running.value = false
    releaseTickerIfIdle()
  }

  /** 自然结束检查：由 ticker 与 visibilitychange 调用，值取自时间戳而非显示值。 */
  function checkNaturalCompletion() {
    if (!running.value || targetSeconds.value === null) return
    const elapsed = currentElapsedSeconds()
    if (elapsed < targetSeconds.value) return
    if (mode.value === 'pomodoro') {
      if (pomodoroPhase.value === 'focus') {
        // 专注段自然结束：证据为目标秒数（休眠超时不会把证据夸大成实际墙钟）。
        completeSegment(Math.min(elapsed, FOCUS_SECONDS))
        // 经典番茄钟节奏：休息自动开始；下一段专注仍需用户显式开始。
        cycles.value += 1
        beginSegment('break')
      } else {
        // 休息段自然结束：不产生证据，回到专注段等待用户开始。
        endStretch()
        pomodoroPhase.value = 'focus'
        segmentId.value = ''
        releaseTickerIfIdle()
      }
    } else {
      completeSegment(Math.min(elapsed, targetSeconds.value))
    }
  }

  function endStretch() {
    accumulatedMs.value = currentElapsedMs()
    stretchStartedAt.value = null
    running.value = false
    releaseTickerIfIdle()
  }

  /**
   * 结束当前段并生成证据（pomodoro 专注段/倒计时/正计时）；休息段只结束。
   * 手动结束时证据为实际经过的整数秒（不超过后端 86400 上限）。
   */
  function endSegment(): FocusEvidence | null {
    if (!segmentId.value) return null
    const seconds = Math.min(currentElapsedSeconds(), EVIDENCE_MAX_SECONDS)
    const wasBreak = mode.value === 'pomodoro' && pomodoroPhase.value === 'break'
    const finishedId = segmentId.value
    endStretch()
    segmentId.value = ''
    if (wasBreak) {
      pomodoroPhase.value = 'focus'
      return null
    }
    if (seconds <= 0) return null
    evidence.value = {
      segmentId: finishedId,
      mode: mode.value,
      phase: mode.value === 'pomodoro' ? 'focus' : null,
      seconds,
      finishedAt: Date.now(),
    }
    return evidence.value
  }

  function completeSegment(seconds: number) {
    const finishedId = segmentId.value
    endStretch()
    segmentId.value = ''
    if (seconds <= 0) return
    evidence.value = {
      segmentId: finishedId,
      mode: mode.value,
      phase: mode.value === 'pomodoro' ? 'focus' : null,
      seconds,
      finishedAt: Date.now(),
    }
  }

  /**
   * 丢弃当前段（不产生证据）。已结束的待使用证据保留，直到被消费或显式丢弃。
   */
  function reset() {
    endStretch()
    segmentId.value = ''
    accumulatedMs.value = 0
    if (mode.value === 'pomodoro') pomodoroPhase.value = 'focus'
  }

  function switchMode(next: FocusMode) {
    reset()
    mode.value = next
  }

  function skipBreak() {
    if (mode.value !== 'pomodoro' || pomodoroPhase.value !== 'break') return
    endStretch()
    segmentId.value = ''
    pomodoroPhase.value = 'focus'
  }

  // ------------------------------------------------------------ evidence

  /**
   * 消费证据：只有 segmentId 匹配且尚未消费时成功一次；失败/不匹配返回 null。
   * 任务完成回执成功后调用（F11：失败保留，成功仅消费一次）。
   */
  function consumeEvidence(id: string): FocusEvidence | null {
    const current = evidence.value
    if (!current || current.segmentId !== id) return null
    if (consumedSegmentIds.value.includes(id)) return null
    consumedSegmentIds.value = [...consumedSegmentIds.value.slice(-CONSUMED_HISTORY + 1), id]
    evidence.value = null
    return current
  }

  /** 用户显式丢弃待使用证据（与任务无关地放弃这段计时）。 */
  function discardEvidence() {
    evidence.value = null
  }

  // ------------------------------------------------------------ input

  function customMinutesValid(value: number): boolean {
    return (
      typeof value === 'number' &&
      Number.isFinite(value) &&
      Number.isInteger(value) &&
      value >= CUSTOM_MINUTES_MIN &&
      value <= CUSTOM_MINUTES_MAX
    )
  }

  function setCustomMinutes(value: number) {
    if (value === null || value === undefined || (typeof value === 'number' && !Number.isFinite(value))) {
      customMinutesError.value = '请输入 1–180 的整数分钟'
      return
    }
    if (!Number.isInteger(value) || value < CUSTOM_MINUTES_MIN || value > CUSTOM_MINUTES_MAX) {
      customMinutesError.value = '倒计时长必须是 1–180 的整数分钟'
      return
    }
    customMinutesError.value = ''
    customMinutes.value = value
  }

  // ------------------------------------------------------------ persistence

  function storageKey(userId: string): string {
    return `studyweave.focus.v1.${userId}`
  }

  function save() {
    if (typeof sessionStorage === 'undefined') return
    const payload: PersistedFocus = {
      v: 1,
      mode: mode.value,
      phase: pomodoroPhase.value,
      running: running.value,
      segmentId: segmentId.value,
      stretchStartedAt: stretchStartedAt.value,
      accumulatedMs: accumulatedMs.value,
      customMinutes: customMinutes.value,
      cycles: cycles.value,
      evidence: evidence.value,
      savedAt: Date.now(),
    }
    try {
      sessionStorage.setItem(storageKey(persistenceUser()), JSON.stringify(payload))
    } catch {
      // 存储满/禁用时计时功能不受影响，只是刷新后不能恢复。
    }
  }

  function persistenceUser(): string {
    return session.profile?.user_id ?? 'anonymous'
  }

  function load(key: string) {
    loadedKey = key
    if (typeof sessionStorage === 'undefined') return
    try {
      const raw = sessionStorage.getItem(key)
      if (!raw) return
      const data = JSON.parse(raw) as PersistedFocus
      if (data.v !== 1) return
      mode.value = data.mode
      pomodoroPhase.value = data.phase
      segmentId.value = data.segmentId
      stretchStartedAt.value = data.stretchStartedAt
      accumulatedMs.value = data.accumulatedMs
      customMinutes.value = data.customMinutes
      cycles.value = data.cycles
      evidence.value = data.evidence
      // 刷新前在计时：wall clock 继续累积（诚实的时间经过），interval 重挂。
      running.value = data.running && data.segmentId !== '' && data.stretchStartedAt !== null
      if (running.value) ensureTicker()
      now.value = Date.now()
    } catch {
      // 损坏的存储当空处理。
    }
  }

  // 账号隔离：跟随会话身份加载/清理；登出或会话过期时丢弃计时与证据。
  watch(
    () => session.profile?.user_id ?? '',
    (userId) => {
      if (!userId) return
      const key = storageKey(userId)
      if (key === loadedKey) return
      load(key)
    },
    { immediate: true },
  )

  watch(
    () => session.status,
    (status) => {
      if (status === 'anonymous') clearForSignOut()
    },
  )

  function clearForSignOut() {
    if (typeof sessionStorage !== 'undefined') {
      try {
        if (loadedKey) sessionStorage.removeItem(loadedKey)
        sessionStorage.removeItem(storageKey('anonymous'))
      } catch {
        // ignore
      }
    }
    loadedKey = ''
    running.value = false
    stretchStartedAt.value = null
    segmentId.value = ''
    accumulatedMs.value = 0
    pomodoroPhase.value = 'focus'
    cycles.value = 0
    evidence.value = null
    releaseTickerIfIdle()
  }

  watch(
    [mode, pomodoroPhase, running, segmentId, stretchStartedAt, accumulatedMs, customMinutes, cycles, evidence],
    save,
    { deep: true },
  )

  return {
    mode,
    pomodoroPhase,
    running,
    segmentId,
    customMinutes,
    customMinutesError,
    cycles,
    evidence,
    now,
    displaySeconds,
    targetSeconds,
    remainingSeconds,
    progress,
    label,
    segmentCountsAsEvidence,
    currentElapsedSeconds,
    start,
    pause,
    endSegment,
    reset,
    switchMode,
    skipBreak,
    consumeEvidence,
    discardEvidence,
    setCustomMinutes,
    clearForSignOut,
  }
})
