<script setup>
import { ref, computed, watch, onBeforeUnmount } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import {
  Pause,
  Play,
  Bell,
  BellOff,
  Check,
  X,
  Minus,
  Plus,
  Settings2,
  NotebookPen,
  Headphones,
  PenLine,
  RotateCcw,
  BookMarked,
} from 'lucide-vue-next'
import FocusDialog from '../components/FocusDialog.vue'
import FocusObject from '../components/FocusObject.vue'
import { settlementCopy } from '../focus/focusSettlement.mjs'
import FocusCelebration from '../focus/FocusCelebration.vue'
import FocusRecordSync from '../focus/FocusRecordSync.vue'
import FocusReviewModal from '../components/FocusReviewModal.vue'
import MajorTrackSelect from '../../schools/components/MajorTrackSelect.vue'
import SubjectIcon from '../components/SubjectIcon.vue'
import { useTimerStore } from '../stores/timer'
import { useAppStore } from '../../../app/stores/app'
import { useSubjectsStore } from '../stores/subjects'
import { useLearningSettingsStore } from '../stores/learningSettings'
import { useNotificationPreference } from '../../notifications/composables/useNotificationPreference'
import { useAmbientSound } from '../composables/useAmbientSound'
import { useTasksStore } from '../stores/tasks'
import {
  DURATIONS,
  MIN_DURATION,
  MAX_DURATION,
  ACTIVITIES,
  DEFAULT_MAJOR_TRACK,
  MAJOR_TRACKS,
} from '../data/subjects'
import { fmtClock } from '../../../shared/utils/date'
import { useToast } from '../../../shared/composables/useToast'

const timer = useTimerStore()
const app = useAppStore()
const subjects = useSubjectsStore()
const { toast } = useToast()
const router = useRouter()
const route = useRoute()
const settings = useLearningSettingsStore()
const { toggle: toggleNotify, busy: notifyBusy } = useNotificationPreference()
const tasks = useTasksStore()
const linkedTask = computed(() =>
  tasks.list.find(
    (t) =>
      t.id === (timer.current ? timer.current.taskId : route.query.taskId || timer.lastFinished?.session?.taskId),
  ),
)
const completingTask = ref(false)
async function completeTask(task) {
  if (!task || task.done || completingTask.value) return
  completingTask.value = true
  try {
    await tasks.toggle(task.id)
    toast('任务已标记完成')
  } catch (e) {
    toast(e.message || '任务状态未保存')
  } finally {
    completingTask.value = false
  }
}
const plannedTask = tasks.list.find(task => task.id === route.query.taskId && !task.done)
const learningContent = ref(
  timer.current ? timer.current.learningContent || '' :
    String(route.query.content || plannedTask?.title?.slice(0, 100) || ''),
)

const ACT_ICONS = { Headphones, PenLine, RotateCcw, BookMarked }

const focusModes = [
  { id: 'tomato', label: '番茄钟' },
  { id: 'hourglass', label: '倒计时' },
  { id: 'stopwatch', label: '正计时' },
  { id: 'micro', label: '5 分钟' },
  { id: 'mock', label: '模考' },
]
function visualModeFor(session, savedMode) {
  if (session.mode === 'stopwatch') return 'stopwatch'
  if (focusModes.some((item) => item.id === savedMode && item.id !== 'stopwatch')) return savedMode
  if (session.plannedMin === 180) return 'mock'
  if (session.plannedMin === 5) return 'micro'
  return 'tomato'
}
const queryMode = ['mock', 'stopwatch'].includes(route.query.mode) ? route.query.mode : 'tomato'
const mode = ref(timer.current ? visualModeFor(timer.current, timer.current.visualMode) : queryMode)
const hasCustomDuration = computed(() => ['tomato', 'hourglass'].includes(mode.value))
// 真正传给 timer.start 的模式与时长
const timerMode = computed(() => (mode.value === 'stopwatch' ? 'stopwatch' : 'timer'))
const effectivePlan = computed(() =>
  mode.value === 'micro' ? 5 : mode.value === 'mock' ? 180 : plan.value,
)
const subjId = ref(timer.current?.subjectId || String(route.query.subjectId || ''))
const activity = ref(timer.current?.activityType || (!timer.current && queryMode === 'mock' ? 'practice' : ''))
// AI 预填：minutes 查询参数（1–240 夹取）优先于默认时长；已有进行中计时一律不动。
const taskMinutes = plannedTask?.estimatedMin - Math.floor((timer.taskSeconds?.[plannedTask?.id] || 0) / 60)
const queryMinutes = Number(route.query.minutes ?? (taskMinutes > 0 ? taskMinutes : undefined))
const plan = ref(
  timer.current?.mode === 'timer'
    ? timer.current.plannedMin || settings.value.focusMin
    : Number.isFinite(queryMinutes)
      ? Math.min(MAX_DURATION, Math.max(MIN_DURATION, Math.round(queryMinutes)))
      : settings.value.focusMin,
)
const customOpen = ref(false)
const customVal = ref(40)
// P1 一键开始：默认沿用上次（科目/活动取最近一次专注，其次取最近一条记录）。
const lastSession = computed(
  () =>
    timer.lastFinished?.session || [...timer.sessions].reverse().find((s) => s?.subjectId) || null,
)
const lastSubjectId = computed(() => lastSession.value?.subjectId || '')
const lastActivityType = computed(() => lastSession.value?.activityType || '')
const effectiveSubjectId = computed(
  () =>
    timer.current?.subjectId ||
    [timer.rest?.nextFocus?.subjectId, subjId.value, lastSubjectId.value].find((id) =>
      subjects.active.some((subject) => subject.id === id),
    ) ||
    subjects.active[0]?.id ||
    '',
)
const focusSubjects = computed(() => {
  const names = MAJOR_TRACKS[settings.value.majorTrack || DEFAULT_MAJOR_TRACK].subjects
  return [...subjects.active].sort(
    (a, b) => Number(names.includes(b.name)) - Number(names.includes(a.name)),
  )
})
const moreOpen = ref(false)
const subjectFormOpen = ref(false)
const newSubjectName = ref('')
const savingSubject = ref(false)

async function addFocusSubject() {
  const name = newSubjectName.value.trim()
  if (!name || savingSubject.value) return
  const existing = subjects.list.find(
    (subject) => subject.name.toLowerCase() === name.toLowerCase(),
  )
  savingSubject.value = true
  try {
    if (existing?.archived) await subjects.setArchived(existing.id, false)
    const subject = existing || (await subjects.add({ name, color: '#6366f1', icon: 'BookOpen' }))
    subjId.value = subject.id
    newSubjectName.value = ''
    subjectFormOpen.value = false
  } catch (error) {
    toast(error.message || '添加科目失败')
  } finally {
    savingSubject.value = false
  }
}

const sheet = ref(false) // false | 'confirm' | 'done'
const note = ref('')
const finished = ref(null)
const finishedTask = computed(() => {
  const taskId = finished.value?.taskId
  return taskId ? tasks.list.find((task) => task.id === taskId) : undefined
})
const finishing = ref(false)
const finishError = ref('')

const phase = computed(() =>
  timer.rest
    ? timer.rest.finished
      ? 'restReady'
      : 'resting'
    : !timer.current
      ? 'idle'
      : timer.isPaused
        ? 'paused'
        : 'focusing',
)
const currentSubject = computed(() => subjects.byId[effectiveSubjectId.value] || subjects.active[0])
const currentActivity = computed(() =>
  ACTIVITIES.find((a) => a.id === (timer.current?.activityType ?? activity.value)),
)
const isStopwatch = computed(() =>
  phase.value === 'idle' ? mode.value === 'stopwatch' : timer.current?.mode === 'stopwatch',
)
const completion = ref(null)
const pendingRun = ref(null)
watch(() => timer.rest?.finished, (done, previous) => {
  if (done && previous === false && !completion.value && document.visibilityState !== 'hidden' && !window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches) {
    completion.value = { kind: 'rest', elapsed: timer.rest?.plannedSec || 0, sessionId: null }
    clearTimeout(completionTimer)
    completionTimer = setTimeout(() => { completion.value = null }, 3400)
  }
})
watch(
  () => timer.current,
  (current, previous) => {
    pendingRun.value = !current && timer.persisting ? previous : null
  },
  { flush: 'sync' },
)
const awaitingSave = computed(() => Boolean(timer.persisting && pendingRun.value))
const completedVisual = computed(() => completion.value && settlementCopy({
  mode: completion.value.kind,
  outcome: 'completed',
  actualSec: completion.value.elapsed,
}))
const objectKind = computed(() => {
  if (completion.value) return completion.value.kind
  const current = awaitingSave.value ? pendingRun.value : timer.current
  if (current) return visualModeFor(current, current.visualMode)
  if (timer.rest) return 'rest'
  return mode.value
})
const objectPhase = computed(() => {
  if (completion.value) return 'settling'
  return awaitingSave.value ? 'paused' : phase.value
})
const objectElapsed = computed(() => {
  if (completion.value) return completion.value.elapsed
  const current = awaitingSave.value ? pendingRun.value : timer.current
  if (!current) return 0
  return Math.max(
    0,
    ((current.paused ? current.pausedAt : timer.now) -
      current.startedAt -
      (current.pauseAccum || 0)) /
      1000,
  )
})
const objectProgress = computed(() => {
  if (completion.value) return 1
  if (awaitingSave.value)
    return pendingRun.value.plannedMin
      ? objectElapsed.value / (pendingRun.value.plannedMin * 60)
      : 0
  if (timer.rest) return (timer.now - timer.rest.startedAt) / (timer.rest.plannedSec * 1000)
  return timer.plannedSec ? objectElapsed.value / timer.plannedSec : 0
})
const displayTime = computed(() => {
  if (completion.value) return '00:00'
  if (awaitingSave.value) {
    const elapsed = Math.floor(objectElapsed.value)
    return fmtClock(
      pendingRun.value.mode === 'stopwatch' ? elapsed : pendingRun.value.plannedMin * 60 - elapsed,
    )
  }
  if (timer.rest) return fmtClock(timer.restRemainingSec)
  if (phase.value === 'idle')
    return isStopwatch.value ? '00:00' : fmtClock(effectivePlan.value * 60)
  if (timer.current?.mode === 'stopwatch') return fmtClock(timer.elapsedSec)
  return fmtClock(timer.remainingSec)
})
const phaseText = computed(
  () =>
    ({
      idle: '准备开始',
      focusing: '专注中',
      paused: '已暂停',
      resting: timer.rest?.kind === 'long' ? '长休息' : '短休息',
      restReady: '休息结束，等待手动开始',
    })[phase.value],
)
// 3 小时全真模考节奏提示：按已过时间分段，文案只写通用答题节奏，不编具体科目分值。
const MOCK_PACE_STAGES = [
  { untilSec: 5 * 60, text: '开考：先通读全卷，规划好答题顺序再动笔。' },
  { untilSec: 60 * 60, text: '选择题阶段：保持节奏，拿不准的先标记，继续往后做。' },
  { untilSec: 120 * 60, text: '主观题阶段：按要点分条作答，字迹工整。' },
  { untilSec: 150 * 60, text: '作文阶段：留足时间构思，写完通读一遍。' },
  { untilSec: Infinity, text: '收尾：检查答题卡与个人信息，补做之前标记的题。' },
]
const mockUrgent = computed(
  () =>
    objectKind.value === 'mock' &&
    ['focusing', 'paused'].includes(phase.value) &&
    timer.remainingSec > 0 &&
    timer.remainingSec <= 300,
)
const mockPace = computed(() => {
  if ((phase.value !== 'focusing' && phase.value !== 'paused') || !timer.current) return ''
  if (objectKind.value !== 'mock') return ''
  const elapsed = timer.elapsedSec
  return MOCK_PACE_STAGES.find((s) => elapsed < s.untilSec)?.text || ''
})

// 书桌环境音（WebAudio 真生成噪声）
const ambient = useAmbientSound()

// 10 秒专注复盘：同一条完成记录只弹一次；结束确认弹层开着时先暂存，等它关了再弹。
const reviewOpen = ref(false)
const reviewSession = ref(null)
const pendingReview = ref(null)
const reviewSubmitting = computed(() => Boolean(timer.reviewPendingFocusId))
function maybeOpenReview(lastFinished) {
  const s = lastFinished?.session
  if (!s?.id || !s.actualSec || timer.reviewedFocusId === s.id || reviewSession.value?.id === s.id)
    return
  if (sheet.value) {
    pendingReview.value = s
    return
  }
  reviewSession.value = s
  reviewOpen.value = true
}
async function submitReview({ rating, note }) {
  const sessionId = reviewSession.value?.id
  if (!sessionId || reviewSubmitting.value) return
  try {
    if (await timer.saveFocusReview(sessionId, { rating, note })) toast('复盘已记录')
  } catch (error) {
    toast(error.message || '复盘提交失败，请重试')
  }
}
watch(
  () => timer.reviewedFocusId,
  (id) => {
    if (reviewSession.value?.id === id) {
      reviewOpen.value = false
      reviewSession.value = null
    }
  },
)
function skipReview() {
  if (reviewSession.value?.id) timer.reviewedFocusId = reviewSession.value.id
  reviewOpen.value = false
  reviewSession.value = null
}
watch(sheet, (v) => {
  if (!v && pendingReview.value) {
    reviewSession.value = pendingReview.value
    pendingReview.value = null
    reviewOpen.value = true
  }
})

async function start() {
  if (!subjects.active.length) {
    toast('请先添加一个科目')
    return
  }
  const target = tasks.list.find((task) => task.id === route.query.taskId)
  const attach = target && !target.done && target.subjectId === effectiveSubjectId.value
  const started = await timer.start({
    subjectId: effectiveSubjectId.value,
    mode: timerMode.value,
    visualMode: mode.value,
    plannedMin: effectivePlan.value,
    activityType: activity.value || lastActivityType.value,
    learningContent: learningContent.value,
    taskId: attach ? target.id : null,
  })
  if (!started) {
    if (timer.startError) toast(timer.startError)
    return
  }
  toast(
    mode.value === 'stopwatch'
      ? '开始正向计时，大雪深埋'
      : mode.value === 'micro'
        ? '开始 5 分钟微起步，先坐下再说'
        : mode.value === 'mock'
          ? '开始 3 小时全真模考，按节奏走'
          : '开始专注，大雪深埋',
  )
}
function startNext() {
  if (effectiveSubjectId.value) timer.startNext(effectiveSubjectId.value)
  else toast('请先添加一个科目')
}
function toggle() {
  if (timer.leaseLost) {
    toast('本机已失去主计时权限，请结束本机记录后重新开始')
    return
  }
  if (timer.isPaused) timer.resume()
  else timer.pause()
}
function openConfirm() {
  if (finishing.value) return
  note.value = ''
  finishError.value = ''
  sheet.value = 'confirm'
}
function closeSheet() {
  if (!finishing.value) sheet.value = false
}
async function finishManually(abandon = false) {
  if (finishing.value) return
  finishing.value = true
  finishError.value = ''
  try {
    const session = abandon ? await timer.abort() : await timer.finish(false, note.value)
    if (!session) return
    if (abandon) {
      sheet.value = false
      toast(
        session.actualSec > 0
          ? `已放弃，保留实际专注 ${Math.max(1, Math.round(session.actualSec / 60))} 分钟`
          : '已放弃',
      )
      return
    }
    finished.value = session
    sheet.value = 'done'
    toast('已记录这次专注')
  } catch (error) {
    finishError.value =
      error?.name === 'QuotaExceededError'
        ? '本机存储空间不足。请清理空间后重试，本次专注仍保留。'
        : '保存失败，本次专注仍保留。请重试。'
  } finally {
    finishing.value = false
  }
}
const completedMock = computed(() => {
  const last = timer.lastFinished
  const session = last?.session
  if (timer.current || !session || !session.actualSec || session.status !== 'done') return null
  return visualModeFor(session, last.visualMode) === 'mock' ? session : null
})
function enterScore() {
  const session = completedMock.value
  if (!session) return
  sheet.value = false
  pendingReview.value = null
  timer.reviewedFocusId = session.id
  const year = /^(\d{4}) 年真题模考$/.exec(session.learningContent || '')?.[1]
  router.push({
    path: '/papers',
    query: { mode: 'mock', subjectId: session.subjectId, paperYear: year, mockSessionId: session.id,
      elapsed: String(Math.max(1, Math.round(session.actualSec / 60))) },
  })
}

function goMistake() {
  const s = finished.value
  sheet.value = false
  pendingReview.value = null // 去记错题，不再弹复盘
  if (s?.id) timer.reviewedFocusId = s.id
  router.push({
    path: '/mistake/edit',
    query: {
      subjectId: s?.subjectId || '',
      sessionId: s?.id || '',
      date: s?.date || '',
    },
  })
}
function stepCustom(d) {
  let v = (Number(customVal.value) || 25) + d
  v = Math.min(MAX_DURATION, Math.max(MIN_DURATION, Math.round(v)))
  customVal.value = v
  plan.value = v
}
function applyCustom() {
  let v = Number(customVal.value)
  if (!Number.isFinite(v)) v = 25
  v = Math.min(MAX_DURATION, Math.max(MIN_DURATION, Math.round(v)))
  customVal.value = v
  plan.value = v
  customOpen.value = false
}

let lastAt = timer.lastFinished?.at ?? 0
if (lastAt) maybeOpenReview(timer.lastFinished)
let completionTimer
onBeforeUnmount(() => clearTimeout(completionTimer))
function showNaturalCompletion(lastFinished) {
  const session = lastFinished.session
  completion.value = {
    kind: visualModeFor(session, lastFinished.visualMode),
    elapsed: session.actualSec,
    sessionId: session.id,
  }
  clearTimeout(completionTimer)
  completionTimer = setTimeout(() => {
    completion.value = null
    maybeOpenReview(lastFinished)
  }, 3400)
}
watch(
  () => timer.lastFinished?.at,
  (at) => {
    if (!at || at === lastAt) return
    lastAt = at
    const result = timer.lastFinished
    if (result.auto && result.session.status === 'done') {
      toast('本轮专注完成，可以休息')
      if (
        document.visibilityState !== 'hidden' &&
        !window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches
      ) {
        showNaturalCompletion(result)
        return
      }
    }
    if (result.session.end_reason === 'pause_timeout') toast('暂停超时，计时已结束')
    if (result.session.end_reason === 'timeout') toast('已达到本轮计时上限')
    maybeOpenReview(result)
  },
)
function choosePlan(d) {
  customOpen.value = false
  plan.value = d
}
function openCustomPlan() {
  customOpen.value = true
  customVal.value = plan.value
}
</script>

<template>
  <div class="focus-workspace">
    <div class="nav">
      <h1 class="nav-title">专注与模考</h1>
      <div class="focus-nav-actions">
        <button
          class="notify-btn"
          :disabled="notifyBusy"
          :aria-pressed="app.notifyEnabled"
          aria-label="到点浏览器通知"
          @click="toggleNotify"
        >
          <component :is="app.notifyEnabled ? Bell : BellOff" :size="18" :stroke-width="2.2" />
        </button>
        <button
          class="notify-btn"
          aria-label="专注与休息设置"
          @click="router.push('/settings/learning')"
        >
          <Settings2 :size="18" />
        </button>
      </div>
    </div>

    <div class="page focus-page" :class="{ 'with-task': linkedTask && phase === 'idle' }">
      <div class="focus-hero">
        <FocusCelebration
          v-if="completion"
          :key="completion.sessionId"
          :mode="completedVisual.mode"
        />
        <FocusObject
          v-else
          :key="objectKind"
          :kind="objectKind"
          :time="displayTime"
          :progress="objectProgress"
          :elapsed="objectElapsed"
          :phase="objectPhase"
          :urgent="mockUrgent"
        />
        <div class="clock-phase">
          <span class="phase-dot" :style="{ background: currentSubject?.color }"></span>
          <span
            >{{ currentSubject?.name
            }}<template v-if="currentActivity"> · {{ currentActivity.name }}</template> ·
            {{ completion ? completedVisual.title : awaitingSave ? '正在保存记录' : phaseText }}</span
          >
        </div>
        <FocusRecordSync v-if="!timer.current && !sheet && timer.lastFinished?.session?.id" :session-id="timer.lastFinished.session.id" />
        <div v-if="mockPace" class="mock-pace" aria-live="polite">
          <strong v-if="mockUrgent">剩余时间不足 5 分钟。 </strong>{{ mockPace }}
        </div>

        <div v-if="timer.rest && !awaitingSave && !completion" class="active-controls">
          <button v-if="timer.rest.finished" class="ctl-main" @click="startNext">
            <Play :size="20" />开始下一个番茄
          </button>
          <button class="ctl-end" @click="timer.endRest()">
            {{ timer.rest.finished ? '返回设置' : '跳过休息' }}
          </button>
        </div>
        <template v-else-if="phase !== 'idle' && !awaitingSave && !completion">
          <div class="active-controls">
            <button class="ctl-main" :disabled="timer.leaseLost" @click="toggle">
              <component :is="timer.isPaused ? Play : Pause" :size="22" :stroke-width="2.4" />
              <span>{{
                timer.leaseLost ? '主计时权限已失效' : timer.isPaused ? '继续' : '暂停'
              }}</span>
            </button>
            <button class="ctl-end" @click="openConfirm">结束</button>
          </div>
        </template>
      </div>

      <section class="focus-configuration" aria-label="专注配置与状态">
        <button v-if="completedMock && !sheet" class="btn btn-outline btn-block" @click="enterScore">
          录入本次模考成绩
        </button>
        <div v-if="linkedTask" class="card task-focus-result">
          <strong>关联任务：{{ linkedTask.title }}</strong>
          <p>
            已投入 {{ Math.round((timer.taskSeconds?.[linkedTask.id] || 0) / 60) }} 分钟 · 预估
            {{ linkedTask.estimatedMin || 0 }} 分钟
          </p>
          <details v-if="linkedTask.acceptCriteria">
            <summary>完成标准</summary>
            <p>{{ linkedTask.acceptCriteria }}</p>
          </details>
          <button
            v-if="
              !timer.current &&
              timer.lastFinished?.session?.taskId === linkedTask.id &&
              !linkedTask.done
            "
            class="btn btn-primary"
            :disabled="completingTask"
            @click="completeTask(linkedTask)"
          >
            已达到标准，标记任务完成
          </button>
          <p v-else-if="linkedTask.done">此任务已完成。继续学习可选择新的任务。</p>
          <p v-else-if="timer.current">计时结束后，请按实际成果确认任务完成。</p>
          <p v-else-if="linkedTask.subjectId !== effectiveSubjectId" role="status">
            已切换科目。本次时长会计入今日投入，不计入这项任务。
          </p>
        </div>
        <!-- idle 配置 -->
        <template v-if="phase === 'idle' && !awaitingSave">
          <div class="mode-switch" role="group" aria-label="计时模式">
            <button
              v-for="item in focusModes"
              :key="item.id"
              type="button"
              class="mode-btn"
              :class="{ active: mode === item.id }"
              :aria-pressed="mode === item.id"
              @click="mode = item.id"
            >
              {{ item.label }}
            </button>
          </div>
          <div class="card">
            <label class="cfg-label" for="learning-content">这次学什么</label>
            <input
              id="learning-content"
              v-model="learningContent"
              class="input"
              maxlength="100"
              list="learning-history"
              placeholder="如：高数第三章课后题，可选择历史内容"
            />
            <datalist id="learning-history">
              <option v-for="item in timer.contentHistory" :key="item" :value="item" />
            </datalist>
          </div>

          <button
            class="btn btn-block start-btn btn-tomato"
            :disabled="timer.claiming || !!timer.remoteLease"
            @click="start"
          >
            <Play :size="20" :stroke-width="2.6" />
            <span>{{
              timer.claiming
                ? '正在获取主计时权限…'
                : timer.remoteLease
                  ? '主计时设备正在运行，本机仅查看'
                  : mode === 'stopwatch'
                    ? '开始正向计时'
                    : mode === 'micro'
                      ? '开始 5 分钟微起步'
                      : mode === 'mock'
                        ? '开始 3 小时全真模考'
                        : `开始 ${plan} 分钟专注`
            }}</span>
          </button>

          <button
            class="btn btn-ghost btn-block more-toggle"
            :aria-expanded="moreOpen"
            @click="moreOpen = !moreOpen"
          >
            <Settings2 :size="15" />{{
              moreOpen ? '收起更多设置' : '更多设置 · 科目 / 活动 / 时长'
            }}
          </button>

          <div v-if="moreOpen" class="more-settings">
            <div class="card">
              <MajorTrackSelect pills />
            </div>
            <!-- 科目 -->
            <div class="card">
              <div class="cfg-head">
                <div class="cfg-label">选择科目</div>
                <div class="subject-tools">
                  <button
                    type="button"
                    class="cfg-manage"
                    :aria-expanded="subjectFormOpen"
                    @click="subjectFormOpen = !subjectFormOpen"
                  >
                    + 自定义科目
                  </button>
                  <button type="button" class="cfg-manage" @click="router.push('/subjects')">
                    <Settings2 :size="13" />管理
                  </button>
                </div>
              </div>
              <form
                v-if="subjectFormOpen"
                class="subject-quick-form"
                @submit.prevent="addFocusSubject"
              >
                <input
                  v-model="newSubjectName"
                  class="input"
                  maxlength="12"
                  aria-label="新科目名称"
                  placeholder="输入新科目名称"
                />
                <button
                  type="submit"
                  class="btn btn-primary"
                  :disabled="savingSubject || !newSubjectName.trim()"
                >
                  确认
                </button>
              </form>
              <div class="pill-row">
                <button
                  v-for="s in focusSubjects"
                  :key="s.id"
                  class="pill"
                  :class="{ active: effectiveSubjectId === s.id }"
                  :style="effectiveSubjectId === s.id ? { background: s.color } : {}"
                  :aria-pressed="effectiveSubjectId === s.id"
                  @click="subjId = s.id"
                >
                  <SubjectIcon :name="s.icon" :size="15" />
                  <span>{{ s.name }}</span>
                </button>
              </div>
            </div>

            <!-- 学习类型 -->
            <div class="card">
              <div class="cfg-label">这次在做什么</div>
              <div class="pill-row">
                <button
                  v-for="a in ACTIVITIES"
                  :key="a.id"
                  class="pill"
                  :class="{ active: activity === a.id }"
                  :style="activity === a.id ? { background: a.color } : {}"
                  :aria-pressed="activity === a.id"
                  @click="activity = activity === a.id ? '' : a.id"
                >
                  <component :is="ACT_ICONS[a.icon]" :size="14" />
                  <span>{{ a.name }}</span>
                </button>
              </div>
            </div>

            <!-- 倒计时时长（正向计时不显示） -->
            <div v-if="hasCustomDuration" class="card">
              <div class="cfg-label">专注时长（分钟）</div>
              <div class="pill-row">
                <button
                  v-for="d in DURATIONS"
                  :key="d"
                  class="pill"
                  :class="{ active: !customOpen && plan === d }"
                  :style="!customOpen && plan === d ? { background: 'var(--primary)' } : {}"
                  @click="choosePlan(d)"
                >
                  {{ d }}
                </button>
                <button
                  class="pill"
                  :class="{ active: customOpen }"
                  :style="customOpen ? { background: 'var(--primary)' } : {}"
                  @click="openCustomPlan"
                >
                  自定义
                </button>
              </div>
              <div v-if="customOpen" class="custom-box">
                <button class="step-btn" aria-label="减少 5 分钟" @click="stepCustom(-5)">
                  <Minus :size="16" />
                </button>
                <input
                  v-model.number="customVal"
                  aria-label="专注时长（分钟）"
                  class="custom-input tnum"
                  type="number"
                  :min="MIN_DURATION"
                  :max="MAX_DURATION"
                  @keyup.enter="applyCustom"
                />
                <button class="step-btn" aria-label="增加 5 分钟" @click="stepCustom(5)">
                  <Plus :size="16" />
                </button>
                <button class="btn btn-primary btn-sm" @click="applyCustom">
                  <Check :size="15" />确定
                </button>
              </div>
              <div class="range-hint">可设 {{ MIN_DURATION }}–{{ MAX_DURATION }} 分钟</div>
            </div>
          </div>
        </template>

        <!-- 专注中的提示 -->
        <div v-else class="focus-tip">
          <span v-if="phase === 'focusing'">
            {{
              isStopwatch ? '正向计时中，沉下心，慢慢啃。' : '保持专注，手机放下，世界与你无关。'
            }}
          </span>
          <span v-else>已暂停，随时继续。</span>
        </div>

        <div class="focus-stats" aria-label="专注概况">
          <div class="fs-item">
            <b class="tnum">{{ Math.round(timer.todayMin) }}</b>
            <span>今日分钟</span>
          </div>
          <div class="fs-item">
            <b class="tnum">{{ timer.todaySessions.length }}</b>
            <span>今日次数</span>
          </div>
          <div class="fs-item">
            <b class="tnum">{{ timer.streak }}</b>
            <span>连续天数</span>
          </div>
        </div>

        <div class="card ambient-card" aria-label="书桌环境音">
          <div class="cfg-head">
            <div class="cfg-label">书桌环境音</div>
            <span class="ambient-status">{{ ambient.statusLabel.value }}</span>
          </div>
          <div class="ambient-presets">
            <button
              v-for="p in ambient.presets"
              :key="p.id"
              class="pill"
              :class="{ active: ambient.preset.value === p.id && ambient.playing.value }"
              :style="
                ambient.preset.value === p.id && ambient.playing.value
                  ? { background: 'var(--primary)' }
                  : {}
              "
              :aria-pressed="ambient.preset.value === p.id && ambient.playing.value"
              @click="ambient.toggle(p.id)"
            >
              {{ p.name }}
            </button>
          </div>
          <div class="ambient-controls">
            <button
              class="btn btn-ghost btn-sm"
              @click="ambient.playing.value ? ambient.stop() : ambient.start()"
            >
              {{ ambient.playing.value ? '停止' : '播放' }}
            </button>
            <label class="ambient-volume">
              <span>音量</span>
              <input
                type="range"
                min="0"
                max="100"
                :value="Math.round(ambient.volume.value * 100)"
                aria-label="环境音音量"
                @input="ambient.setVolume(Number($event.target.value) / 100)"
              />
              <b class="tnum">{{ Math.round(ambient.volume.value * 100) }}%</b>
            </label>
          </div>
          <p class="ambient-hint">
            浏览器本地生成噪声播放，不联网、不占流量；点预设即播，再点停止。
          </p>
        </div>
      </section>
    </div>

    <!-- 结束确认 -->
    <FocusDialog
      v-if="sheet"
      :key="sheet"
      class="sheet"
      :label="sheet === 'confirm' ? '结束这次专注？' : '已记录'"
      :busy="finishing"
      @dismiss="closeSheet"
    >
      <!-- 记录前 -->
      <template v-if="sheet === 'confirm'">
        <div class="sheet-title">结束这次专注？</div>
        <div class="sheet-sub">
          你已专注
          <b class="tnum"
            >{{ Math.floor(timer.elapsedSec / 60) }} 分 {{ timer.elapsedSec % 60 }} 秒</b
          >
        </div>
        <textarea
          v-model="note"
          class="note-input"
          rows="2"
          :disabled="finishing"
          placeholder="备注：做了哪套真题 / 哪一章（可选）"
        ></textarea>
        <p v-if="finishError" class="finish-error" role="alert">{{ finishError }}</p>
        <button
          class="btn btn-tomato btn-block mt12"
          :disabled="finishing"
          @click="finishManually()"
        >
          <Check :size="18" />记录并结束（按实际时长）
        </button>
        <button
          class="btn btn-danger btn-block mt8"
          :disabled="finishing"
          @click="finishManually(true)"
        >
          <X :size="18" />放弃（保留已专注时长）
        </button>
        <button
          class="btn btn-ghost btn-block mt8"
          :disabled="finishing"
          autofocus
          @click="closeSheet"
        >
          继续专注
        </button>
      </template>

      <!-- 记录后 -->
      <template v-else>
        <FocusCelebration
          v-if="finished?.mode === 'stopwatch'"
          mode="stopwatch"
          :celebrate="false"
        />
        <FocusObject
          v-else-if="finished"
          class="result-object"
          :kind="visualModeFor(finished, timer.lastFinished?.visualMode)"
          :time="fmtClock(finished.actualSec)"
          :elapsed="finished.actualSec"
          :progress="finished.plannedMin ? finished.actualSec / (finished.plannedMin * 60) : 0"
          phase="settling"
        />
        <div class="sheet-title">已记录</div>
        <FocusRecordSync v-if="finished?.id" :session-id="finished.id" />
        <div class="sheet-sub">
          实际专注
          <b class="tnum"
            >{{ Math.floor((finished?.actualSec || 0) / 60) }} 分
            {{ (finished?.actualSec || 0) % 60 }} 秒</b
          >
        </div>
        <div v-if="finishedTask" class="finished-task-result">
          <p>关联任务：{{ finishedTask.title }}</p>
          <p v-if="finishedTask.acceptCriteria">做完的标准：{{ finishedTask.acceptCriteria }}</p>
          <p v-if="finishedTask.done">此任务已完成</p>
          <button
            v-else
            class="btn btn-outline btn-block mt8"
            :disabled="completingTask"
            @click="completeTask(finishedTask)"
          >
            已达到标准，标记任务完成
          </button>
        </div>
        <button v-if="completedMock" class="btn btn-primary btn-block" @click="enterScore">
          录入本次模考成绩
        </button>
        <button class="btn btn-primary btn-block" @click="goMistake">
          <NotebookPen :size="18" />顺手记一道错题
        </button>
        <button class="btn btn-ghost btn-block mt8" autofocus @click="sheet = false">完成</button>
      </template>
    </FocusDialog>

    <!-- 10 秒专注复盘 -->
    <FocusReviewModal
      :open="reviewOpen"
      :session="reviewSession"
      :submitting="reviewSubmitting"
      @submit="submitReview"
      @skip="skipReview"
    />
  </div>
</template>

<style scoped src="../styles/focus-view.css"></style>
