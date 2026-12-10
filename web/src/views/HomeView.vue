<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import NoticeBar from '../components/NoticeBar.vue'
import SiteHero from '../components/SiteHero.vue'
import SchoolHero from '../components/SchoolHero.vue'
import TimeNodesHome from '../components/TimeNodesHome.vue'
import { useRouter } from 'vue-router'
import {
  Play,
  Pause,
  Square,
  Plus,
  ChevronRight,
  NotebookPen,
  MessagesSquare,
  FolderOpen,
  AlarmClock,
  ArrowUpRight,
  Sparkles,
  LayoutGrid,
} from 'lucide-vue-next'
import { http } from '../api/http'
import { useTimerStore } from '../stores/timer'
import { useTasksStore } from '../stores/tasks'
import { useMistakesStore } from '../stores/mistakes'
import { goalCompletionPercent, useDailyGoalMinutes } from '../composables/useStudyGoal'
import { useAppStore } from '../stores/app'
import { useAuthStore } from '../stores/auth'
import { useClockStore } from '../stores/clock'
import { useProfileStore } from '../stores/profile'
import { useAppearanceStore } from '../stores/appearance'
import { useToast } from '../composables/useToast'
import { useExamCountdown } from '../composables/useExamCountdown'
import { fmtClock } from '../utils/date'
import { syncNow, waitForSync } from '../sync/engine'
import { motion, numberMotion, prefersReducedMotion } from '../utils/homeMotion.mjs'
const router = useRouter(),
  timer = useTimerStore(),
  tasks = useTasksStore(),
  mistakes = useMistakesStore(),
  app = useAppStore(),
  auth = useAuthStore(),
  clock = useClockStore(),
  profile = useProfileStore(),
  appearance = useAppearanceStore()
const { toast } = useToast()
const title = ref(''),
  saving = ref(false)
const { examDate, days } = useExamCountdown()
const editingExam = ref(false),
  examDraft = ref(''),
  savingExam = ref(false),
  examError = ref(''),
  examInput = ref(null)
function startEditExam() {
  examDraft.value = examDate.value
  editingExam.value = true
}
function validExamDate(v) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(v || '')
  if (!m) return false
  const d = new Date(+m[1], +m[2] - 1, +m[3])
  return d.getFullYear() === +m[1] && d.getMonth() === +m[2] - 1 && d.getDate() === +m[3]
}
async function saveExam() {
  if (savingExam.value) return
  if (!validExamDate(examDraft.value)) {
    examError.value = '请选择有效日期。'
    motion(examInput.value, [
      { transform: 'translateX(-4px)' },
      { transform: 'translateX(4px)' },
      { transform: 'none' },
    ])
    toast('日期格式不对，请选一个有效日期')
    return
  }
  examError.value = ''
  savingExam.value = true
  try {
    await profile.save({ exam_date: examDraft.value })
    editingExam.value = false
    toast('考试日期已更新')
  } catch (e) {
    toast(e.message || '保存失败，请重试')
  } finally {
    savingExam.value = false
  }
}
const goal = useDailyGoalMinutes()
// P2：错题到期提醒置顶在首页（站内提醒，不做浏览器推送）。
const dueCount = computed(() => mistakes.dueReview.length)
const goalRate = computed(() => goalCompletionPercent(timer.todayMin, goal.value))
const goalFill = computed(() => Math.min(100, Math.max(0, goalRate.value)))
const periods = [
  { id: 'morning', label: '上午' },
  { id: 'afternoon', label: '下午' },
  { id: 'evening', label: '晚间' },
]
const taskPeriod = ref(periods[0].id)
const celebratedTask = ref('')
const taskGroups = computed(() => {
  const ids = new Set(periods.map((period) => period.id))
  const rows = [...tasks.todayAll].sort((a, b) => a.done - b.done).slice(0, 4)
  return [...periods, { id: '', label: '未分时段' }]
    .map((period) => ({
      ...period,
      rows: rows.filter((task) => (ids.has(task.dayPeriod) ? task.dayPeriod : '') === period.id),
    }))
    .filter((group) => group.rows.length)
})
const week = computed(() => timer.last30.slice(-7))
const weekLabels = ['日', '一', '二', '三', '四', '五', '六']
const weekDays = computed(() =>
  week.value.map((row) => {
    const date = new Date(`${row.date}T00:00:00Z`)
    return { ...row, label: `周${weekLabels[date.getUTCDay()]}` }
  }),
)
const weekTotal = computed(() => weekDays.value.reduce((sum, day) => sum + day.min, 0))
const weekHours = computed(() => (weekTotal.value / 60).toFixed(weekTotal.value % 60 ? 1 : 0))
const weekMax = computed(() => Math.max(60, ...weekDays.value.map((day) => day.min)))
const bestDay = computed(() => Math.max(0, ...weekDays.value.map((day) => day.min)))
function barHeight(min) {
  return min ? `${Math.max(10, Math.round((min / weekMax.value) * 58))}px` : '3px'
}
onMounted(() => {
  timer.load?.().catch(() => {})
  loadV3()
  // R3 主题过渡：系统配色切换时给首页颜色插值（无手动主题开关，见报告说明）。
  colorSchemeQuery = window.matchMedia?.('(prefers-color-scheme: dark)')
  colorSchemeQuery?.addEventListener?.('change', onColorSchemeChange)
})
onBeforeUnmount(() => {
  colorSchemeQuery?.removeEventListener?.('change', onColorSchemeChange)
  clearTimeout(themeTimer)
  document.body.classList.remove('theme-transition')
})
let colorSchemeQuery
let themeTimer
function onColorSchemeChange() {
  if (prefersReducedMotion()) return
  document.body.classList.add('theme-transition')
  clearTimeout(themeTimer)
  themeTimer = setTimeout(() => document.body.classList.remove('theme-transition'), 350)
}

// R3 数字动效：概览数字变化时做位移/透明度呈现，文本始终是真实值。
const metricEls = {}
function setMetric(key, el) {
  if (el) metricEls[key] = el
}
const todayMinRounded = computed(() => Math.round(timer.todayMin))

// R3 梦校收起/展开：高度 + 内容透明度过渡（生成守卫由 Vue Transition 本身保证）。
function heroCollapseEnter(el, done) {
  if (prefersReducedMotion()) return done()
  el.style.height = '0px'
  el.style.opacity = '0'
  requestAnimationFrame(() => {
    el.style.transition = 'height .44s cubic-bezier(.16,1,.3,1), opacity .3s ease'
    el.style.height = `${el.scrollHeight}px`
    el.style.opacity = '1'
    setTimeout(() => {
      el.style.height = ''
      el.style.transition = ''
      el.style.opacity = ''
      done()
    }, 450)
  })
}
function heroCollapseLeave(el, done) {
  if (prefersReducedMotion()) return done()
  el.style.height = `${el.scrollHeight}px`
  el.style.overflow = 'hidden'
  requestAnimationFrame(() => {
    el.style.transition = 'height .44s cubic-bezier(.16,1,.3,1), opacity .25s ease'
    el.style.height = '0px'
    el.style.opacity = '0'
    setTimeout(done, 450)
  })
}

// ---- v3 今日首页：生物钟 / 请假条 / 高光打卡 / 快捷任务槽 / 结转 / 星光 ----
// 字段口径以 server/app/routers/v3.py 的返回为准；数字一律取接口返回，不写死。
const bioItems = ref([])
const streakInfo = ref(null)
const streakValue = computed(() => streakInfo.value?.streak ?? timer.streak)
watch(
  () => [todayMinRounded.value, timer.todayCount, streakValue.value, dueCount.value],
  (next, prev) => {
    if (!prev) return
    const keys = ['todayMin', 'todayCount', 'streak', 'due']
    next.forEach((value, i) => {
      if (value !== prev[i]) numberMotion(metricEls[keys[i]], prev[i], value)
    })
  },
)
const admission = ref(null)
const starsBalance = ref(null)
const highlights = ref([])
const newHighlight = ref('')
const highlightSaving = ref(false)
const leaveReason = ref('')
const leaveBusy = ref(false)
const slots = ref([])
const newSlotTitle = ref('')
const newSlotSubject = ref('')
const newSlotMinutes = ref(30)
const slotSaving = ref(false)
const rolloverBusy = ref(false)
const checkinBusy = ref(false)
const bioGroups = computed(() =>
  ['上午', '下午', '晚间']
    .map((period) => ({ period, items: bioItems.value.filter((i) => i.period === period) }))
    .filter((g) => g.items.length),
)
const bioDoneCount = computed(() => bioItems.value.filter((i) => i.done).length)
async function loadBioClock() {
  try {
    const d = await http.get('/v3/bio-clock')
    bioItems.value = d.items || []
  } catch {
    bioItems.value = []
  }
}
async function loadStreak() {
  try {
    streakInfo.value = await http.get('/v3/streak')
  } catch {
    streakInfo.value = null
  }
}
async function loadStars() {
  try {
    const d = await http.get('/v3/stars')
    starsBalance.value = d.balance ?? null
  } catch {
    starsBalance.value = null
  }
}
async function loadHighlights() {
  try {
    highlights.value = (await http.get('/v3/highlights')) || []
  } catch {
    highlights.value = []
  }
}
async function loadSlots() {
  try {
    slots.value = (await http.get('/v3/quick-task-slots')) || []
  } catch {
    slots.value = []
  }
}
async function loadAdmission() {
  try {
    admission.value = await http.get('/v3/admission/profile')
  } catch {
    admission.value = null
  }
}
async function loadV3() {
  await Promise.all([
    loadBioClock(),
    loadStreak(),
    loadStars(),
    loadHighlights(),
    loadSlots(),
    loadAdmission(),
  ])
}
async function toggleBio(item) {
  const next = !item.done,
    prev = item.done
  item.done = next
  try {
    await http.post('/v3/bio-clock', { item_key: item.key, done: next })
  } catch (e) {
    item.done = prev
    toast(e.message || '更新失败')
  }
}
async function useLeave() {
  if (leaveBusy.value) return
  leaveBusy.value = true
  try {
    await http.post('/v3/leave-passes', { reason: leaveReason.value.trim() })
    leaveReason.value = ''
    toast('请假条已使用，今日不断签')
    await loadStreak()
  } catch (e) {
    toast(e.message || '请假失败')
  } finally {
    leaveBusy.value = false
  }
}
async function rollover() {
  if (rolloverBusy.value) return
  rolloverBusy.value = true
  try {
    if (auth.isLoggedIn) {
      await waitForSync()
      if (!(await syncNow())) throw new Error('今日任务尚未同步，请联网后再顺延')
    }
    const d = await http.post('/v3/tasks/rollover', {})
    if (d.moved && auth.isLoggedIn) await syncNow()
    toast(d.moved ? `已结转 ${d.moved} 项未完成任务到明天` : '今日没有未完成任务需要结转')
  } catch (e) {
    toast(e.message || '结转失败')
  } finally {
    rolloverBusy.value = false
  }
}
async function checkin() {
  if (checkinBusy.value) return
  checkinBusy.value = true
  try {
    const d = await http.post('/v3/checkin', {})
    toast(
      d.already
        ? '今日已打卡'
        : `打卡成功${d.stars_awarded ? `，获得 ${d.stars_awarded} 星光` : ''}`,
    )
    await loadStreak()
    await loadStars()
  } catch (e) {
    toast(e.message || '打卡失败')
  } finally {
    checkinBusy.value = false
  }
}
async function addHighlight() {
  if (highlightSaving.value || !newHighlight.value.trim()) return
  highlightSaving.value = true
  try {
    const row = await http.post('/v3/highlights', { text: newHighlight.value.trim() })
    highlights.value.unshift(row)
    newHighlight.value = ''
  } catch (e) {
    toast(e.message || '添加失败')
  } finally {
    highlightSaving.value = false
  }
}
async function removeHighlight(id) {
  try {
    await http.del(`/v3/highlights/${id}`)
    highlights.value = highlights.value.filter((h) => h.id !== id)
  } catch (e) {
    toast(e.message || '删除失败')
  }
}
async function addSlot() {
  if (slotSaving.value || !newSlotTitle.value.trim()) return
  slotSaving.value = true
  try {
    const row = await http.post('/v3/quick-task-slots', {
      title: newSlotTitle.value.trim(),
      subject: newSlotSubject.value.trim() || null,
      minutes: Number(newSlotMinutes.value) || 0,
    })
    slots.value.push(row)
    newSlotTitle.value = ''
    newSlotSubject.value = ''
    newSlotMinutes.value = 30
  } catch (e) {
    toast(e.message || '添加失败')
  } finally {
    slotSaving.value = false
  }
}
async function removeSlot(id) {
  try {
    await http.del(`/v3/quick-task-slots/${id}`)
    slots.value = slots.value.filter((s) => s.id !== id)
  } catch (e) {
    toast(e.message || '删除失败')
  }
}
async function startSlot(slot) {
  try {
    await http.post(`/v3/quick-task-slots/${slot.id}/start`, {})
    toast(`已创建任务「${slot.title}」`)
  } catch (e) {
    toast(e.message || '开始失败')
  }
}
async function add() {
  if (saving.value || !title.value.trim()) return
  saving.value = true
  try {
    await tasks.add({ title: title.value, dueDate: clock.today, dayPeriod: taskPeriod.value })
    title.value = ''
  } catch (error) {
    toast(error.message || '添加失败')
  } finally {
    saving.value = false
  }
}
async function toggle(task) {
  try {
    await tasks.toggle(task.id)
    celebratedTask.value = task.done ? '' : task.id
  } catch (error) {
    toast(error.message || '更新失败')
  }
}
function pause() {
  try {
    timer.isPaused ? timer.resume() : timer.pause()
  } catch (e) {
    toast(e.message)
  }
}
async function finish() {
  try {
    await timer.finish(false)
  } catch (e) {
    toast(e.message || '保存失败，请重试')
  }
}
</script>
<template>
  <div class="page home-layout unbound-home-r1">
    <SiteHero v-if="appearance.config.show_home_hero" />
    <header class="home-greeting">
      <h1>{{ auth.user?.nickname || app.nickname }}，欢迎回来</h1>
      <div class="greeting-actions">
        <router-link to="/spaces" class="btn btn-glass">学习空间</router-link>
        <button
          class="btn btn-glass"
          :aria-expanded="!app.heroCollapsed"
          aria-controls="home-dream-school"
          @click="app.setHeroCollapsed(!app.heroCollapsed)"
        >
          {{ app.heroCollapsed ? '展开梦校' : '收起梦校' }}
        </button>
      </div>
    </header>
    <Transition :css="false" @enter="heroCollapseEnter" @leave="heroCollapseLeave">
      <div v-if="!app.heroCollapsed" id="home-dream-school" class="home-dream-school">
        <SchoolHero compact class="hero-home-presentation" :admission="admission" />
      </div>
    </Transition>
    <section class="focus-card" aria-label="专注计时">
      <template v-if="timer.current">
        <router-link to="/focus" class="running-clock"
          ><span>{{
            timer.isPaused
              ? '已暂停'
              : timer.isStopwatch
                ? '正在专注 · 正向计时'
                : '正在专注 · 倒计时'
          }}</span
          ><strong class="tnum">{{
            fmtClock(timer.isStopwatch ? timer.elapsedSec : timer.remainingSec)
          }}</strong></router-link
        >
        <div class="focus-actions">
          <button class="btn btn-outline" @click="pause">
            <component :is="timer.isPaused ? Play : Pause" :size="18" />{{
              timer.isPaused ? '继续' : '暂停'
            }}</button
          ><button class="btn btn-primary" :disabled="timer.persisting" @click="finish">
            <Square :size="16" />结束并保存
          </button>
        </div>
      </template>
      <button v-else class="btn btn-primary start-focus" @click="router.push('/focus')">
        <Play :size="24" /><span>{{ timer.isResting ? '休息中 · 查看计时' : '开始学习' }}</span
        ><ChevronRight :size="20" />
      </button>
    </section>
    <div class="exam-strip">
      <router-link class="exam-strip-link" to="/settings/time-nodes">
        <template v-if="examDate">
          <span
            >考研初试{{ days < 0 ? '已过去' : '还有' }}
            <Transition name="exam-digit"
              ><strong :key="days" class="tnum">{{ Math.abs(days) }}</strong></Transition
            >
            天</span
          >
          <span class="exam-date">{{ examDate }}</span>
        </template>
        <span v-else>初试日期未设置</span>
        <ChevronRight :size="16" />
      </router-link>
      <template v-if="editingExam">
        <input
          ref="examInput"
          v-model="examDraft"
          class="exam-date-input"
          type="date"
          aria-label="考试日期"
          :aria-invalid="!!examError"
          @input="examError = ''"
        />
        <span v-if="examError" class="exam-error" role="alert">{{ examError }}</span>
        <button class="btn btn-primary exam-save-btn" :disabled="savingExam" @click="saveExam">
          保存
        </button>
        <button class="btn btn-ghost" @click="editingExam = false">取消</button>
      </template>
      <button v-else class="btn btn-outline exam-edit-btn" @click="startEditExam">
        {{ examDate ? '修改' : '设置' }}
      </button>
    </div>
    <NoticeBar />
    <section class="card today-card" aria-label="今日进度与专注">
      <section class="today-overview" aria-label="今日概览">
        <div>
          <strong :ref="(el) => setMetric('todayMin', el)" class="tnum metric-num">{{
            todayMinRounded
          }}</strong><span>今日分钟</span>
        </div>
        <div>
          <strong :ref="(el) => setMetric('todayCount', el)" class="tnum metric-num">{{
            timer.todayCount
          }}</strong><span>专注颗数</span>
        </div>
        <div>
          <strong :ref="(el) => setMetric('streak', el)" class="tnum metric-num">{{
            streakValue
          }}</strong><span>连续天数</span>
        </div>
        <router-link class="due-stat" to="/mistakes"
          ><strong :ref="(el) => setMetric('due', el)" class="tnum metric-num">{{
            dueCount
          }}</strong
          ><span>到期复习</span></router-link
        >
      </section>
      <section class="goal-card" aria-label="今日目标">
        <div>
          <strong>今日目标</strong>
          <span v-if="goalRate !== null"
            >{{ (timer.todayMin / 60).toFixed(1) }} / {{ goal / 60 }} 小时 ({{ goalRate }}%)</span
          >
          <span v-else>{{ goal === 0 ? '休息日' : '目标待设置' }}</span>
        </div>
        <div
          v-if="goalRate !== null"
          class="goal-track"
          role="progressbar"
          aria-label="今日目标完成进度"
          aria-valuemin="0"
          aria-valuemax="100"
          :aria-valuenow="goalFill"
          :aria-valuetext="goalRate > 100 ? `${goalRate}%` : undefined"
        >
          <span :style="{ width: `${goalFill}%` }"></span>
        </div>
      </section>
    </section>
    <nav class="home-shortcuts v3-entries" aria-label="AI 与总览入口">
      <router-link to="/ai"
        ><span class="shortcut-ic"><Sparkles :size="20" /></span>AI 助教</router-link
      ><router-link to="/overview"
        ><span class="shortcut-ic"><LayoutGrid :size="20" /></span>全功能总览板</router-link
      >
    </nav>
    <details class="home-more card">
      <summary>学习工具与详细进度</summary>
      <div class="home-more-content">
        <section class="card today-tasks" aria-label="今日任务">
          <header>
            <h2>今日任务</h2>
            <div class="task-heading-actions">
              <button
                type="button"
                class="btn btn-glass"
                :disabled="rolloverBusy"
                @click="rollover"
              >
                顺延未完成
              </button>
              <router-link to="/tasks"
                >全部 {{ tasks.todayAll.length }} 项 <ChevronRight :size="16"
              /></router-link>
            </div>
          </header>
          <p v-if="!taskGroups.length" class="empty">写下今天要攻克的小目标。</p>
          <div v-for="group in taskGroups" :key="group.id" class="task-period-group">
            <h3>{{ group.label }}</h3>
            <label v-for="task in group.rows" :key="task.id" class="task-row">
              <input type="checkbox" :checked="!!task.done" @change="toggle(task)" />
              <span :class="{ done: task.done }">{{ task.title }}</span>
              <span v-if="celebratedTask === task.id" class="task-celebration" aria-hidden="true"
                >✦</span
              >
            </label>
          </div>
          <form @submit.prevent="add">
            <select v-model="taskPeriod" aria-label="任务时段" class="task-period-select">
              <option v-for="period in periods" :key="period.id" :value="period.id">
                {{ period.label }}
              </option>
            </select>
            <input
              v-model="title"
              aria-label="新任务"
              maxlength="200"
              placeholder="写下今天要攻克的小目标"
            />
            <button
              class="btn btn-primary"
              type="submit"
              :disabled="saving || !title.trim()"
              aria-label="添加任务"
            >
              <Plus :size="20" />
            </button>
          </form>
        </section>
        <TimeNodesHome :primary-exam-date="examDate" />
        <router-link v-if="dueCount" class="due-review-banner" to="/mistakes"
          ><AlarmClock :size="18" /><span
            >今天有 <strong>{{ dueCount }}</strong> 道错题到期复习</span
          ><span class="due-review-go">去复习</span><ChevronRight :size="16"
        /></router-link>
        <nav class="home-shortcuts" aria-label="学习快捷入口">
          <router-link to="/mistakes"
            ><span class="shortcut-ic"><NotebookPen :size="20" /></span>错题复习</router-link
          ><router-link to="/posts"
            ><span class="shortcut-ic"><MessagesSquare :size="20" /></span>动态广场</router-link
          ><router-link to="/resources"
            ><span class="shortcut-ic"><FolderOpen :size="20" /></span>资料库</router-link
          >
        </nav>
        <section class="card home-week" aria-label="近 7 天专注">
          <header>
            <div>
              <span class="week-eyebrow">WEEKLY RHYTHM</span>
              <h2>近 7 天专注</h2>
            </div>
            <strong class="tnum">{{ weekHours }}<small>小时</small></strong>
          </header>
          <div class="home-week-bars">
            <div v-for="day in weekDays" :key="day.date" class="home-week-day">
              <span class="home-week-track" aria-hidden="true"
                ><i :style="{ height: barHeight(day.min) }"></i
              ></span>
              <small :aria-label="`${day.label}，${day.min} 分钟`">{{ day.label }}</small>
            </div>
          </div>
          <footer>
            <span
              >最佳一天 <strong>{{ bestDay }}</strong> 分钟</span
            ><router-link to="/stats">完整统计 <ArrowUpRight :size="14" /></router-link>
          </footer>
        </section>
        <section class="v3-home" aria-label="今日首页 v3">
          <div class="v3-grid">
            <section class="card v3-card v3-streak" aria-label="连续签到与星光">
              <header><h2>连续签到 · 星光</h2></header>
              <div class="v3-big-row">
                <div>
                  <strong class="tnum">{{ streakInfo?.streak ?? '—' }}</strong><span>连续天数</span>
                </div>
                <div>
                  <strong class="tnum">{{ starsBalance ?? '—' }}</strong><span>星光余额</span>
                </div>
                <div>
                  <strong class="tnum">{{
                    streakInfo ? `${streakInfo.leave_used}/${streakInfo.leave_limit}` : '—'
                  }}</strong><span>本月请假</span>
                </div>
              </div>
              <p v-if="streakInfo?.today_valid" class="v3-note">
                今日已有效（打卡 / 专注 / 请假），连续天数已续上。
              </p>
              <p v-else class="v3-note">今日尚未有效，打卡或专注一次即可续上。</p>
            </section>
            <section class="card v3-card" aria-label="考场生物钟清单">
              <header>
                <h2>考场生物钟清单</h2>
                <span class="v3-count">{{ bioDoneCount }}/{{ bioItems.length }}</span>
              </header>
              <p v-if="!bioItems.length" class="empty">生物钟清单加载中…</p>
              <div v-for="group in bioGroups" :key="group.period" class="v3-bio-group">
                <h3>{{ group.period }}</h3>
                <label v-for="item in group.items" :key="item.key" class="task-row v3-bio-row"
                  ><input
                    type="checkbox"
                    :checked="item.done"
                    :aria-label="item.text"
                    @change="toggleBio(item)"
                  /><span :class="{ done: item.done }">{{ item.text }}</span></label
                >
              </div>
            </section>
            <section class="card v3-card" aria-label="请假条">
              <header>
                <h2>请假条</h2>
                <span class="v3-count"
                  >本月已用 {{ streakInfo?.leave_used ?? '—' }}/{{
                    streakInfo?.leave_limit ?? '—'
                  }}</span
                >
              </header>
              <p class="v3-note">请假日不断签，每月限 {{ streakInfo?.leave_limit ?? 2 }} 张。</p>
              <input
                v-model="leaveReason"
                class="v3-input"
                maxlength="300"
                placeholder="请假原因（可选）"
                aria-label="请假原因"
              />
              <button class="btn btn-outline v3-btn" :disabled="leaveBusy" @click="useLeave">
                今日请假
              </button>
            </section>
            <section class="card v3-card" aria-label="今日高光与打卡">
              <header>
                <h2>今日高光</h2>
                <button class="btn btn-primary v3-checkin" :disabled="checkinBusy" @click="checkin">
                  打卡
                </button>
              </header>
              <form class="v3-form" @submit.prevent="addHighlight">
                <input
                  v-model="newHighlight"
                  aria-label="今日高光"
                  maxlength="500"
                  placeholder="写一句今日高光…"
                /><button
                  class="btn btn-primary"
                  type="submit"
                  :disabled="highlightSaving || !newHighlight.trim()"
                >
                  添加
                </button>
              </form>
              <p v-if="!highlights.length" class="empty">今天还没有高光，写下第一句吧。</p>
              <ul class="v3-list">
                <li v-for="h in highlights" :key="h.id">
                  <span>{{ h.text }}</span><button
                    class="v3-del"
                    :aria-label="`删除高光 ${h.text}`"
                    @click="removeHighlight(h.id)"
                  >
                    删除
                  </button>
                </li>
              </ul>
            </section>
            <section class="card v3-card" aria-label="快捷任务槽">
              <header><h2>快捷任务槽</h2></header>
              <p v-if="!slots.length" class="empty">还没有快捷任务槽，先建一个常用任务。</p>
              <ul class="v3-list">
                <li v-for="slot in slots" :key="slot.id" class="v3-slot">
                  <span class="v3-slot-main"
                    ><strong>{{ slot.title }}</strong
                    ><small>{{ slot.subject || '未分科目' }} · {{ slot.minutes }} 分钟</small></span
                  >
                  <button class="btn btn-primary v3-mini" @click="startSlot(slot)">开始</button>
                  <button
                    class="v3-del"
                    :aria-label="`删除快捷任务 ${slot.title}`"
                    @click="removeSlot(slot.id)"
                  >
                    删除
                  </button>
                </li>
              </ul>
              <form class="v3-slot-form" @submit.prevent="addSlot">
                <input
                  v-model="newSlotTitle"
                  aria-label="槽位标题"
                  maxlength="200"
                  placeholder="任务标题"
                />
                <input
                  v-model="newSlotSubject"
                  aria-label="槽位科目"
                  maxlength="100"
                  placeholder="科目（可选）"
                />
                <input
                  v-model.number="newSlotMinutes"
                  type="number"
                  min="0"
                  max="1440"
                  aria-label="预计分钟"
                />
                <button
                  class="btn btn-outline"
                  type="submit"
                  :disabled="slotSaving || !newSlotTitle.trim()"
                >
                  新增槽位
                </button>
              </form>
            </section>
          </div>
        </section>
      </div>
    </details>
  </div>
</template>
<style scoped>
.home-layout {
  display: grid;
  gap: 12px;
  width: 100%;
  max-width: 1160px;
  margin: 0 auto;
}
.home-dream-school {
  border-radius: 22px;
  overflow: hidden;
}
.home-dream-school :deep(.hero) {
  border-radius: inherit;
}
@media (min-width: 960px) {
  .home-layout {
    padding: 24px 28px 36px;
    gap: 16px;
  }
}
.today-card {
  display: grid;
  gap: 10px;
  padding: 10px;
  margin: 0;
}
.home-more {
  margin: 0;
}
.home-more > summary {
  cursor: pointer;
  color: var(--primary-deep);
  font-size: 13px;
  font-weight: 700;
}
.home-more-content {
  display: grid;
  gap: 12px;
  margin-top: 14px;
  min-width: 0;
}
.task-heading-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.task-heading-actions .btn {
  min-height: 34px;
  padding: 5px 10px;
  font-size: 12px;
}
.task-period-group h3 {
  color: var(--primary-deep);
  font-size: 12px;
  margin: 8px 0 0;
}
.task-period-select {
  max-width: 90px;
  color: var(--primary-deep);
  background: var(--glass);
  border: 1px solid var(--line);
  border-radius: 999px;
  padding: 4px 9px;
  font-size: 13px;
}
.task-celebration {
  color: #8b5cf6;
  animation: task-spark 620ms ease-out both;
}
@keyframes task-spark {
  0% {
    opacity: 0;
    transform: translateY(3px) scale(0.65);
  }
  32% {
    opacity: 1;
    transform: translateY(-3px) scale(1.3);
  }
  100% {
    opacity: 0;
    transform: translateY(-9px) scale(1);
  }
}
@media (prefers-reduced-motion: reduce) {
  .task-celebration {
    display: none;
  }
}
/* R3：数字动效载体、主题过渡、快捷卡图标与专注入口按压、考试日期错误 */
.metric-num {
  display: inline-block;
  transform-origin: 50% 70%;
}
:global(body.theme-transition)
  .home-layout
  :is(.today-card, .exam-strip, .home-more, .home-shortcuts a, .v3-card) {
  transition:
    background-color 0.28s ease,
    color 0.28s ease,
    border-color 0.28s ease;
}
.home-shortcuts .shortcut-ic {
  transition: transform 0.3s cubic-bezier(0.16, 1, 0.3, 1);
}
.home-shortcuts a:hover .shortcut-ic,
.home-shortcuts a:focus-visible .shortcut-ic {
  transform: scale(1.12);
}
.home-shortcuts a:active .shortcut-ic {
  transform: scale(0.86);
}
.start-focus svg:first-child {
  transition: transform 0.34s cubic-bezier(0.16, 1, 0.3, 1);
}
.start-focus:active svg:first-child {
  transform: scale(0.86) rotate(-7deg);
}
.exam-error {
  color: #b53333;
  font-size: 12px;
}
@media (prefers-reduced-motion: reduce) {
  .home-shortcuts .shortcut-ic,
  .start-focus svg:first-child {
    transition: none;
  }
}
.home-greeting {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.greeting-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: end;
  gap: 6px;
}
.home-greeting-text span {
  display: block;
  font-size: 12px;
  color: var(--sub);
}
.home-greeting h1 {
  font-size: clamp(21px, 3vw, 34px);
  line-height: 1.25;
  margin: 4px 0;
}
.home-greeting .btn {
  font-size: 12px;
  flex-shrink: 0;
}
.btn-glass {
  background: rgba(255, 255, 255, 0.68);
  border: 1px solid rgba(255, 255, 255, 0.88);
  border-radius: 999px;
  color: var(--primary);
  backdrop-filter: blur(22px) saturate(170%);
  -webkit-backdrop-filter: blur(22px) saturate(170%);
  box-shadow: var(--shadow-soft);
}
.exam-strip {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  min-height: 48px;
  border-radius: 20px;
  background: var(--glass);
  border: 1px solid rgba(255, 255, 255, 0.88);
  backdrop-filter: blur(22px) saturate(170%);
  -webkit-backdrop-filter: blur(22px) saturate(170%);
  box-shadow: var(--shadow);
  color: var(--primary-deep);
  font-size: 16px;
}
.exam-strip-link {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 8px;
  color: inherit;
  text-decoration: none;
}
.exam-strip strong {
  font-size: 28px;
}
.exam-date {
  font-size: 13px;
  color: var(--sub);
}
.exam-edit-btn {
  flex-shrink: 0;
  font-size: 12px;
}
.exam-date-input {
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 6px 8px;
  font-size: 14px;
  background: var(--bg);
  max-width: 150px;
}
.exam-save-btn {
  flex-shrink: 0;
  font-size: 12px;
  padding: 6px 12px;
}
.due-review-banner {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 14px;
  border-radius: 12px;
  background: linear-gradient(135deg, #fff7ed, #ffe9d6);
  color: var(--accent-deep);
  font-size: 14px;
  font-weight: 600;
  text-decoration: none;
}
.due-review-banner strong {
  font-size: 16px;
}
.due-review-go {
  margin-left: auto;
}
.today-overview {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  padding: 12px !important;
  margin: 0 !important;
  text-align: center;
}
.today-overview > div + div,
.today-overview > .due-stat {
  border-left: 1px solid var(--line);
}
.today-overview strong {
  display: block;
  font-size: 24px;
  line-height: 32px;
}
.today-overview span {
  font-size: 14px;
  color: var(--sub);
}
.due-stat {
  display: block;
  text-decoration: none;
  color: inherit;
}
.due-stat strong {
  color: #d97706;
}
.focus-card {
  background: #8d2737;
  border-radius: 16px;
  overflow: hidden;
}
.home-layout .start-focus[class] {
  width: 100%;
  background: linear-gradient(108deg, #ae273c, #a53833);
  color: #fff;
  border-color: transparent;
  box-shadow: none;
  min-height: 76px !important;
  font-size: 20px !important;
  display: flex;
  gap: 12px;
  padding: 16px;
}
@media (hover: hover) and (prefers-reduced-motion: no-preference) {
  .start-focus:hover svg:last-child {
    transform: translateX(5px);
  }
}
@media (prefers-reduced-motion: no-preference) {
  .exam-digit-enter-active {
    animation: exam-digit-enter 220ms var(--ease-out) both;
  }
  .exam-digit-leave-active {
    display: none;
  }
}
@keyframes exam-digit-enter {
  from {
    transform: translateY(5px);
    opacity: 0.5;
  }
  to {
    transform: translateY(0);
    opacity: 1;
  }
}
.start-focus span {
  flex: 1;
  text-align: left;
}
.running-clock {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 12px 16px;
  color: #fff;
  text-decoration: none;
}
.running-clock span {
  font-size: 14px;
}
.running-clock strong {
  font-size: 24px;
}
.focus-actions {
  display: flex;
  gap: 8px;
  padding: 0 12px 12px;
}
.focus-actions button {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}
.focus-actions .btn-primary {
  border-color: #fff;
}
.goal-card {
  padding: 0 4px;
}
.goal-card > div:first-child {
  display: flex;
  justify-content: space-between;
  font-size: 14px;
  line-height: 24px;
}
.goal-card span {
  color: var(--sub);
}
.goal-track {
  height: 8px;
  background: var(--line);
  border-radius: 8px;
  overflow: hidden;
  margin-top: 8px;
}
.goal-track span {
  display: block;
  height: 100%;
  background: var(--primary-grad);
  border-radius: 8px;
}
.today-tasks {
  padding: 12px !important;
  margin: 0 !important;
}
.today-tasks header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}
.today-tasks h2 {
  font-size: 16px;
  line-height: 24px;
  margin: 0;
}
.today-tasks header a {
  display: flex;
  align-items: center;
  font-size: 14px;
  color: var(--sub);
  text-decoration: none;
}
.empty {
  font-size: 14px;
  color: var(--sub);
  margin: 12px 0;
}
.task-row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 36px;
  font-size: 14px;
}
.task-row input {
  width: 18px;
  height: 18px;
  accent-color: var(--primary);
}
.task-row span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.done {
  text-decoration: line-through;
  color: var(--sub);
}
form {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}
form > input {
  flex: 1;
  min-width: 0;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 8px 12px;
  font-size: 14px;
  background: var(--bg);
}
form .btn {
  padding: 8px 12px;
}
.home-shortcuts {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
}
.home-shortcuts a {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  text-decoration: none;
  color: var(--ink);
  font-size: 14px;
  font-weight: 600;
  padding: 16px 8px;
  background: var(--glass);
  border: 1px solid rgba(255, 255, 255, 0.88);
  border-radius: 20px;
  box-shadow: var(--shadow-soft);
  backdrop-filter: blur(22px) saturate(170%);
  -webkit-backdrop-filter: blur(22px) saturate(170%);
}
.shortcut-ic {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border-radius: 12px;
  background: rgba(79, 70, 229, 0.08);
  color: var(--primary);
}
.home-shortcuts a:nth-child(1) .shortcut-ic {
  background: rgba(239, 68, 68, 0.1);
  color: #ef4444;
}
.home-shortcuts a:nth-child(3) .shortcut-ic {
  background: rgba(245, 158, 11, 0.12);
  color: #d97706;
}

.home-week {
  padding: 16px !important;
  margin: 0 !important;
  border-radius: 20px;
}
.home-week header {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 10px;
}
.week-eyebrow {
  display: block;
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 1.5px;
  color: var(--faint);
}
.home-week h2 {
  margin: 3px 0 0;
  font-size: 17px;
  line-height: 24px;
}
.home-week header strong {
  color: var(--primary);
  font-size: 26px;
  line-height: 30px;
}
.home-week header strong small {
  display: inline;
  margin-left: 2px;
  color: var(--sub);
  font-size: 10px;
  letter-spacing: 0;
  font-weight: 500;
}
.home-week-bars {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 7px;
  margin: 14px 0 12px;
}
.home-week-day {
  display: grid;
  justify-items: center;
  gap: 5px;
  min-width: 0;
}
.home-week-track {
  display: flex;
  align-items: flex-end;
  justify-content: center;
  width: 100%;
  height: 60px;
  border-radius: 8px;
  background: linear-gradient(180deg, rgba(79, 70, 229, 0.02), rgba(79, 70, 229, 0.065));
  overflow: hidden;
}
.home-week-track i {
  display: block;
  width: 100%;
  border-radius: 7px;
  background: linear-gradient(180deg, #8b7cf8, #5b4bea);
}
.home-week-day small {
  font-size: 9px;
  color: var(--faint);
  white-space: nowrap;
}
.home-week footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-top: 10px;
  border-top: 1px solid var(--line);
  font-size: 10px;
  color: var(--faint);
}
.home-week footer strong {
  color: var(--sub);
  font-size: 12px;
}
.home-week footer a {
  display: flex;
  align-items: center;
  gap: 3px;
  color: var(--primary);
  font-size: 10px;
  text-decoration: none;
}
/* ---- v3 今日首页卡片（靛蓝 #4f46e5、渐变、玻璃卡，与 product-v1 视觉一致） ---- */
.v3-home {
  display: grid;
  gap: 12px;
}
.v3-grid {
  display: grid;
  gap: 12px;
}
@media (min-width: 960px) {
  .v3-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
  }
}
.v3-card {
  padding: 16px !important;
  margin: 0 !important;
  border-radius: 20px;
}
.v3-card header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
}
.v3-card h2 {
  font-size: 16px;
  line-height: 24px;
  margin: 0;
}
.v3-count {
  font-size: 12px;
  color: var(--sub);
  font-weight: 600;
}
.v3-note {
  font-size: 13px;
  color: var(--sub);
  margin: 0 0 10px;
  line-height: 20px;
}
.v3-big-row {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  text-align: center;
  padding: 8px 0;
}
.v3-big-row > div + div {
  border-left: 1px solid var(--line);
}
.v3-big-row strong {
  display: block;
  font-size: 26px;
  line-height: 32px;
  color: var(--primary);
}
.v3-big-row span {
  font-size: 13px;
  color: var(--sub);
}
.v3-streak {
  background:
    linear-gradient(135deg, rgba(79, 70, 229, 0.08), rgba(139, 92, 246, 0.08)), var(--glass);
}
.v3-bio-group h3 {
  font-size: 13px;
  color: var(--primary);
  margin: 10px 0 2px;
}
.v3-bio-row input {
  width: 18px;
  height: 18px;
  accent-color: var(--primary);
}
.v3-input {
  width: 100%;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 8px 12px;
  font-size: 14px;
  background: var(--bg);
  margin-bottom: 8px;
}
.v3-btn {
  width: 100%;
}
.v3-checkin {
  padding: 6px 14px;
  min-height: 0;
  font-size: 13px;
}
.v3-form {
  display: flex;
  gap: 8px;
  margin: 0 0 8px;
}
.v3-form > input {
  flex: 1;
  min-width: 0;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 8px 12px;
  font-size: 14px;
  background: var(--bg);
}
.v3-form .btn {
  padding: 8px 12px;
}
.v3-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 6px;
}
.v3-list li {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  min-height: 32px;
}
.v3-list li > span {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.v3-del {
  flex-shrink: 0;
  border: none;
  background: none;
  color: var(--faint);
  font-size: 12px;
  cursor: pointer;
  padding: 4px 6px;
}
.v3-del:hover {
  color: #b53333;
}
.v3-slot-main {
  flex: 1;
  min-width: 0;
  display: grid;
}
.v3-slot-main strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 14px;
}
.v3-slot-main small {
  color: var(--sub);
  font-size: 12px;
}
.v3-mini {
  padding: 6px 12px;
  min-height: 0;
  font-size: 13px;
}
.v3-slot-form {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  margin-top: 10px;
}
.v3-slot-form input {
  min-width: 0;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 8px 12px;
  font-size: 14px;
  background: var(--bg);
}
.v3-slot-form .btn {
  grid-column: 1 / -1;
}
.v3-entries {
  grid-template-columns: repeat(2, 1fr);
}
.v3-entries a:nth-child(1) .shortcut-ic {
  background: rgba(79, 70, 229, 0.1);
  color: #4f46e5;
}
.v3-entries a:nth-child(2) .shortcut-ic {
  background: rgba(139, 92, 246, 0.12);
  color: #8b5cf6;
}
@media (max-width: 600px) {
  .home-greeting {
    align-items: flex-start;
  }
  .home-greeting h1 {
    font-size: 19px;
    line-height: 26px;
  }
  .exam-strip {
    padding: 7px 9px;
    gap: 5px;
    min-height: 44px;
    font-size: 13px;
  }
  .exam-strip strong {
    font-size: 22px;
  }
  .exam-date {
    font-size: 11px;
  }
  .exam-edit-btn {
    padding: 6px 8px;
    font-size: 11px;
  }
  .due-review-banner {
    padding: 10px 11px;
    font-size: 12px;
  }
  .today-overview strong {
    font-size: 21px;
  }
  .today-overview span {
    font-size: 12px;
  }
  .home-layout .start-focus[class] {
    min-height: 68px !important;
    font-size: 17px !important;
  }
  .home-shortcuts a {
    font-size: 12px;
    gap: 5px;
  }
  .home-shortcuts svg {
    width: 17px;
    height: 17px;
  }
}
</style>

<style scoped src="../assets/styles/home-redesign.css"></style>
