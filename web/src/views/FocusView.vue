<script setup>
import { ref, computed, watch } from 'vue'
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
  Timer,
  Hourglass,
  Headphones,
  PenLine,
  RotateCcw,
  BookMarked,
} from 'lucide-vue-next'
import FocusRing from '../components/FocusRing.vue'
import FocusReviewModal from '../components/FocusReviewModal.vue'
import MajorTrackSelect from '../components/MajorTrackSelect.vue'
import SubjectIcon from '../components/SubjectIcon.vue'
import { useTimerStore } from '../stores/timer'
import { useAppStore } from '../stores/app'
import { useSubjectsStore } from '../stores/subjects'
import { useLearningSettingsStore } from '../stores/learningSettings'
import { useNotificationPreference } from '../composables/useNotificationPreference'
import { useAmbientSound } from '../composables/useAmbientSound'
import { useTasksStore } from '../stores/tasks'
import { http } from '../api/http'
import {
  DURATIONS,
  MIN_DURATION,
  MAX_DURATION,
  ACTIVITIES,
  DEFAULT_MAJOR_TRACK,
  MAJOR_TRACKS,
} from '../data/subjects'
import { fmtClock } from '../utils/date'
import { useToast } from '../composables/useToast'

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
      t.id === (timer.current?.taskId || route.query.taskId || timer.lastFinished?.session?.taskId),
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
const learningContent = ref(timer.current?.learningContent || String(route.query.content || ''))

const ACT_ICONS = { Headphones, PenLine, RotateCcw, BookMarked }

// idle 配置
// 模式：timer 倒计时 / stopwatch 心流正向 / micro 5 分钟微起步 / mock 3 小时全真模考。
// micro 与 mock 本质上仍是倒计时（timer.start 只认 timer/stopwatch），只在开始时换算时长。
const queryMode = route.query.mode === 'stopwatch' ? 'stopwatch' : 'timer'
function inferMode() {
  const c = timer.current
  if (!c) return queryMode
  if (c.mode === 'stopwatch') return 'stopwatch'
  if (c.plannedMin === 180) return 'mock'
  if (c.plannedMin === 5) return 'micro'
  return 'timer'
}
const mode = ref(inferMode())
// 真正传给 timer.start 的模式与时长
const timerMode = computed(() => (mode.value === 'stopwatch' ? 'stopwatch' : 'timer'))
const effectivePlan = computed(() =>
  mode.value === 'micro' ? 5 : mode.value === 'mock' ? 180 : plan.value,
)
const subjId = ref(timer.current?.subjectId || String(route.query.subjectId || ''))
const activity = ref(timer.current?.activityType || '')
// AI 预填：minutes 查询参数（1–240 夹取）优先于默认时长；已有进行中计时一律不动。
const queryMinutes = Number(route.query.minutes)
const plan = ref(
  timer.current?.mode === 'timer'
    ? timer.current.plannedMin || settings.value.focusMin
    : Number.isFinite(queryMinutes)
      ? Math.min(MAX_DURATION, Math.max(MIN_DURATION, Math.round(queryMinutes)))
      : settings.value.focusMin,
)
const customOpen = ref(false)
const customVal = ref(40)

function pickDuration(d) {
  customOpen.value = false
  plan.value = d
}

function openCustom() {
  customOpen.value = true
  customVal.value = plan.value
}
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
const ringColor = computed(() => {
  if (timer.rest) return '#10b981'
  if (phase.value === 'paused') return '#94a3b8'
  return isStopwatch.value ? '#6366f1' : '#8b5cf6'
})
const ringStart = computed(() => (isStopwatch.value ? '#a5b4fc' : '#c4b5fd'))
const ringProgress = computed(() => {
  if (timer.rest) return 1 - timer.restRemainingSec / timer.rest.plannedSec
  if (phase.value === 'idle') return 0
  if (timer.current?.mode === 'stopwatch') return (timer.elapsedSec % 60) / 60
  return timer.progress
})
const displayTime = computed(() => {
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
const mockPace = computed(() => {
  if ((phase.value !== 'focusing' && phase.value !== 'paused') || !timer.current) return ''
  if (timer.current.mode !== 'timer' || timer.current.plannedMin !== 180) return ''
  const elapsed = timer.elapsedSec
  return MOCK_PACE_STAGES.find((s) => elapsed < s.untilSec)?.text || ''
})

// 书桌环境音（WebAudio 真生成噪声）
const ambient = useAmbientSound()

// 10 秒专注复盘：同一条完成记录只弹一次；结束确认弹层开着时先暂存，等它关了再弹。
const reviewOpen = ref(false)
const reviewSession = ref(null)
const pendingReview = ref(null)
const reviewedSessionIds = new Set()
const reviewSubmitting = ref(false)
function maybeOpenReview(lastFinished) {
  const s = lastFinished?.session
  if (!s?.id || !s.actualSec || reviewedSessionIds.has(s.id)) return
  reviewedSessionIds.add(s.id)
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
  reviewSubmitting.value = true
  try {
    await http.post('/v3/focus-reviews', {
      session_id: sessionId,
      rating,
      note,
    })
    toast('复盘已记录')
    if (reviewSession.value?.id === sessionId) skipReview()
  } catch (e) {
    toast(e.message || '复盘提交失败，请重试')
  } finally {
    reviewSubmitting.value = false
  }
}
function skipReview() {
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
  const started = await timer.start({
    subjectId: effectiveSubjectId.value,
    mode: timerMode.value,
    plannedMin: effectivePlan.value,
    activityType: activity.value || lastActivityType.value,
    learningContent: learningContent.value,
    taskId: route.query.taskId || null,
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
function goMistake() {
  const s = finished.value
  sheet.value = false
  pendingReview.value = null // 去记错题，不再弹复盘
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

let lastAt = 0
watch(
  () => timer.lastFinished?.at,
  (at) => {
    if (!at || at === lastAt) return
    lastAt = at
    if (timer.lastFinished.auto) toast('一颗番茄完成，休息一下吧')
    maybeOpenReview(timer.lastFinished)
  },
)
</script>

<template>
  <div>
    <div class="nav">
      <div>
        <div class="nav-title">专注与模考</div>
        <div class="nav-sub">支持按不同考研专业方向切换科目（不限 408）</div>
      </div>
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

    <div class="page focus-page">
      <!-- 计时环 -->
      <div class="focus-hero" :class="{ sw: isStopwatch && phase !== 'idle' }">
        <div v-if="phase === 'idle'" class="hero-mode-switch" role="group" aria-label="计时模式">
          <button
            type="button"
            :class="{ active: mode === 'timer' }"
            :aria-pressed="mode === 'timer'"
            @click="mode = 'timer'"
          >
            倒计时
          </button>
          <button
            type="button"
            :class="{ active: mode === 'stopwatch' }"
            :aria-pressed="mode === 'stopwatch'"
            @click="mode = 'stopwatch'"
          >
            心流正向
          </button>
          <button
            type="button"
            :class="{ active: mode === 'micro' }"
            :aria-pressed="mode === 'micro'"
            @click="mode = 'micro'"
          >
            5分钟微起步
          </button>
          <button
            type="button"
            :class="{ active: mode === 'mock' }"
            :aria-pressed="mode === 'mock'"
            @click="mode = 'mock'"
          >
            3小时模考
          </button>
        </div>
        <FocusRing
          :class="{ 'ring-running': phase === 'focusing' }"
          :progress="ringProgress"
          :color="ringColor"
          :start-color="ringStart"
          :size="264"
        >
          <div class="clock tnum">{{ displayTime }}</div>
          <div class="clock-phase">
            <span class="phase-dot" :style="{ background: currentSubject?.color }"></span>
            {{ currentSubject?.name
            }}<template v-if="currentActivity"> · {{ currentActivity.name }}</template> ·
            {{ phaseText }}
          </div>
          <div v-if="mockPace" class="mock-pace" aria-live="polite">{{ mockPace }}</div>
        </FocusRing>

        <div v-if="timer.rest" class="active-controls">
          <button v-if="timer.rest.finished" class="ctl-main" @click="startNext">
            <Play :size="20" />开始下一个番茄
          </button>
          <button class="ctl-end" @click="timer.endRest()">
            {{ timer.rest.finished ? '返回设置' : '跳过休息' }}
          </button>
        </div>
        <template v-else-if="phase !== 'idle'">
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
        <div v-if="linkedTask" class="card task-focus-result">
          <strong>关联任务：{{ linkedTask.title }}</strong>
          <p>
            已投入 {{ Math.round((timer.taskSeconds?.[linkedTask.id] || 0) / 60) }} 分钟 · 预估
            {{ linkedTask.estimatedMin || 0 }} 分钟
          </p>
          <p v-if="linkedTask.acceptCriteria">做完的标准：{{ linkedTask.acceptCriteria }}</p>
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
          <p v-else>计时结束不会自动完成任务，请按实际成果确认。</p>
        </div>
        <!-- idle 配置 -->
        <template v-if="phase === 'idle'">
          <div class="card">
            <MajorTrackSelect pills />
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
            class="btn btn-block start-btn"
            :disabled="timer.claiming || !!timer.remoteLease"
            :class="mode === 'stopwatch' ? 'btn-primary' : 'btn-tomato'"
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
            <!-- 模式切换 -->
            <div class="mode-switch">
              <button
                class="mode-btn"
                :class="{ active: mode === 'timer' }"
                @click="mode = 'timer'"
              >
                <Hourglass :size="16" />
                <span>倒计时</span>
                <small>到点自动结束</small>
              </button>
              <button
                class="mode-btn"
                :class="{ active: mode === 'stopwatch' }"
                @click="mode = 'stopwatch'"
              >
                <Timer :size="16" />
                <span>心流正向</span>
                <small>最多180分钟，手动结束</small>
              </button>
              <button
                class="mode-btn"
                :class="{ active: mode === 'micro' }"
                @click="mode = 'micro'"
              >
                <Timer :size="16" />
                <span>5分钟微起步</span>
                <small>先坐下5分钟，再决定</small>
              </button>
              <button class="mode-btn" :class="{ active: mode === 'mock' }" @click="mode = 'mock'">
                <Hourglass :size="16" />
                <span>3小时全真模考</span>
                <small>180分钟，考场节奏提示</small>
              </button>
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
                  @click="activity = activity === a.id ? '' : a.id"
                >
                  <component :is="ACT_ICONS[a.icon]" :size="14" />
                  <span>{{ a.name }}</span>
                </button>
              </div>
            </div>

            <!-- 倒计时时长（正向计时不显示） -->
            <div v-if="mode === 'timer'" class="card">
              <div class="cfg-label">专注时长（分钟）</div>
              <div class="pill-row">
                <button
                  v-for="d in DURATIONS"
                  :key="d"
                  class="pill"
                  :class="{ active: !customOpen && plan === d }"
                  :style="!customOpen && plan === d ? { background: 'var(--primary)' } : {}"
                  @click="pickDuration(d)"
                >
                  {{ d }}
                </button>
                <button
                  class="pill"
                  :class="{ active: customOpen }"
                  :style="customOpen ? { background: 'var(--primary)' } : {}"
                  @click="openCustom()"
                >
                  自定义
                </button>
              </div>
              <div v-if="customOpen" class="custom-box">
                <button class="step-btn" @click="stepCustom(-5)"><Minus :size="16" /></button>
                <input
                  v-model.number="customVal"
                  class="custom-input tnum"
                  type="number"
                  :min="MIN_DURATION"
                  :max="MAX_DURATION"
                  @keyup.enter="applyCustom"
                />
                <button class="step-btn" @click="stepCustom(5)"><Plus :size="16" /></button>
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
    <div v-if="sheet" class="mask" @click.self="closeSheet">
      <div class="sheet" :aria-busy="finishing">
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
          <button class="btn btn-ghost btn-block mt8" :disabled="finishing" @click="closeSheet">
            继续专注
          </button>
        </template>

        <!-- 记录后 -->
        <template v-else>
          <div class="done-ic"><Check :size="30" :stroke-width="3" /></div>
          <div class="sheet-title">已记录</div>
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
          <button class="btn btn-primary btn-block" @click="goMistake">
            <NotebookPen :size="18" />顺手记一道错题
          </button>
          <button class="btn btn-ghost btn-block mt8" @click="sheet = false">完成</button>
        </template>
      </div>
    </div>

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

<style scoped>
.subject-tools,
.subject-quick-form {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 7px;
}
.subject-quick-form {
  margin: 8px 0 12px;
}
.subject-quick-form input {
  flex: 1 1 120px;
  min-width: 0;
  width: auto;
}
@media (prefers-reduced-motion: no-preference) {
  .ring-running {
    animation: active-focus-glow 2.4s ease-in-out infinite;
  }
  @keyframes active-focus-glow {
    50% {
      filter: drop-shadow(0 0 12px rgba(167, 139, 250, 0.55));
    }
  }
}
.focus-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  margin-top: 12px;
}
.fs-item {
  padding: 12px 8px;
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.72);
  border: 1px solid var(--line);
  text-align: center;
}
.fs-item b {
  display: block;
  font-size: 18px;
  line-height: 1.2;
  color: var(--ink);
}
.fs-item span {
  display: block;
  margin-top: 3px;
  font-size: 12px;
  color: var(--faint);
}
@media (max-width: 959px) {
  .focus-page {
    padding-bottom: calc(var(--tabbar-h) + 84px + env(safe-area-inset-bottom));
  }
  .focus-stats {
    margin-bottom: 8px;
  }
}
.focus-page {
  padding-top: 4px;
}
.notify-btn {
  margin-left: auto;
  width: 38px;
  height: 38px;
  border-radius: 11px;
  border: 1px solid var(--line);
  background: #fff;
  color: var(--sub);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.focus-hero {
  background: linear-gradient(135deg, #4f46e5 0%, #8b5cf6 100%);
  border-radius: 20px;
  padding: 26px 18px 22px;
  box-shadow: 0 10px 32px rgba(79, 70, 229, 0.25);
  display: flex;
  flex-direction: column;
  align-items: center;
}
.focus-hero.sw {
  background: linear-gradient(135deg, #4f46e5 0%, #8b5cf6 100%);
}
/* Hero 顶部模式切换 pills（原型）：白底激活胶囊 */
.hero-mode-switch {
  display: inline-flex;
  gap: 4px;
  padding: 4px;
  margin-bottom: 10px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.18);
}
.hero-mode-switch button {
  border: 0;
  padding: 6px 12px;
  border-radius: 999px;
  background: transparent;
  color: rgba(255, 255, 255, 0.8);
  font: inherit;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
}
.hero-mode-switch button.active {
  background: #fff;
  color: #4338ca;
}
.mock-pace {
  margin-top: 12px;
  max-width: 420px;
  padding: 8px 14px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.16);
  color: #fff;
  font-size: 13px;
  line-height: 1.5;
  text-align: center;
}
.ambient-card {
  margin-top: 12px;
}
.ambient-presets {
  display: flex;
  flex-wrap: wrap;
  gap: 9px;
}
.ambient-status {
  font-size: 12px;
  color: var(--faint);
}
.ambient-controls {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 12px;
}
.ambient-volume {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--sub);
  min-width: 0;
}
.ambient-volume input[type='range'] {
  flex: 1;
  min-width: 0;
  accent-color: var(--primary);
}
.ambient-hint {
  margin: 10px 0 0;
  font-size: 12px;
  color: var(--faint);
  line-height: 1.6;
}
.clock {
  font-size: 56px;
  font-weight: 800;
  color: #fff;
  letter-spacing: 1px;
  line-height: 1.1;
}
.clock-phase {
  margin-top: 8px;
  font-size: 14px;
  color: rgba(255, 255, 255, 0.72);
  display: flex;
  align-items: center;
  gap: 6px;
  text-align: center;
}
.phase-dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  flex-shrink: 0;
}
.active-controls {
  display: flex;
  gap: 14px;
  margin-top: 24px;
  width: 100%;
  padding: 0 10px;
}
.ctl-main {
  flex: 1;
  border: none;
  border-radius: 15px;
  padding: 14px;
  font-size: 16px;
  font-weight: 700;
  color: #fff;
  background: var(--primary-grad);
  box-shadow: 0 8px 20px rgba(79, 70, 229, 0.32);
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  cursor: pointer;
}
.ctl-end {
  width: 104px;
  border: 1.5px solid rgba(255, 255, 255, 0.3);
  border-radius: 15px;
  background: rgba(255, 255, 255, 0.08);
  color: #fff;
  font-size: 16px;
  font-weight: 600;
  cursor: pointer;
}

/* 模式切换 */
.mode-switch {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  margin-bottom: 12px;
}
.mode-btn {
  border: 1.5px solid var(--line);
  background: #fff;
  border-radius: 16px;
  padding: 13px 12px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 3px;
  color: var(--sub);
  cursor: pointer;
  transition: all 0.15s ease;
}
.mode-btn span {
  font-size: 14px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.mode-btn small {
  font-size: 12px;
  color: var(--faint);
  font-weight: 500;
}
.mode-btn.active {
  border-color: var(--primary);
  background: #eef5fd;
  color: var(--primary-deep);
}

.cfg-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}
.cfg-label {
  font-size: 14px;
  font-weight: 700;
}
.cfg-manage {
  border: none;
  background: none;
  color: var(--faint);
  font-size: 14px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  cursor: pointer;
}
.pill-row {
  display: flex;
  flex-wrap: wrap;
  gap: 9px;
}
.pill {
  padding: 9px 15px;
}
.custom-box {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 14px;
}
.step-btn {
  width: 38px;
  height: 38px;
  border-radius: 11px;
  border: 1px solid var(--line);
  background: #fff;
  color: var(--sub);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
}
.custom-input {
  flex: 1;
  min-width: 0;
  text-align: center;
  font-size: 16px;
  font-weight: 700;
}
.range-hint {
  margin-top: 10px;
  font-size: 14px;
  color: var(--faint);
}
.more-toggle {
  margin-top: 10px;
}
.more-settings {
  display: grid;
  gap: 12px;
  margin-top: 12px;
}
.start-btn {
  margin-top: 14px;
  font-size: 16px;
  padding: 16px;
}
.focus-tip {
  text-align: center;
  color: var(--faint);
  font-size: 14px;
  margin-top: 18px;
}

.note-input {
  width: 100%;
  border: 1.5px solid var(--line);
  border-radius: 12px;
  padding: 11px 14px;
  font-size: 14px;
  font-family: inherit;
  resize: none;
  outline: none;
  background: #f8fafc;
}
.note-input:focus {
  border-color: var(--primary);
}
.done-ic {
  width: 58px;
  height: 58px;
  margin: 4px auto 10px;
  border-radius: 50%;
  background: #e6f7ef;
  color: var(--green);
  display: flex;
  align-items: center;
  justify-content: center;
}

/* 底部弹层 */
.mask {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.45);
  display: flex;
  align-items: flex-end;
  justify-content: center;
  z-index: 150;
  animation: fade 0.15s ease;
}
@keyframes fade {
  from {
    opacity: 0;
  }
  to {
    opacity: 1;
  }
}
.sheet {
  width: 100%;
  max-width: 520px;
  background: #fff;
  border-radius: 22px 22px 0 0;
  padding: 22px 18px calc(22px + env(safe-area-inset-bottom));
  animation: up 0.2s ease;
}
@keyframes up {
  from {
    transform: translateY(40px);
  }
  to {
    transform: translateY(0);
  }
}
.sheet-title {
  font-size: 16px;
  font-weight: 800;
  text-align: center;
}
.sheet-sub {
  text-align: center;
  color: var(--sub);
  font-size: 14px;
  margin: 8px 0 14px;
}
.finish-error {
  margin: 8px 0 0;
  color: var(--red);
  font-size: 14px;
}
</style>
