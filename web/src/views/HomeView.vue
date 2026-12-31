<script setup>
import CampaignStrip from '../components/CampaignStrip.vue'
import { computed, onMounted, ref } from 'vue'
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
  CalendarDays,
  ChevronDown,
  ListChecks,
  ChartColumn,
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
import { fmtClock, fmtMinutes } from '../utils/date'
import { syncNow, waitForSync } from '../sync/engine'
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
  savingExam = ref(false)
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
    toast('日期格式不对，请选一个有效日期')
    return
  }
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
const dayLabel = computed(() => {
  const date = new Date(clock.today + 'T00:00:00Z')
  return (
    date.getUTCMonth() +
    1 +
    ' 月 ' +
    date.getUTCDate() +
    ' 日  ·  周' +
    weekLabels[date.getUTCDay()]
  )
})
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
})

// ---- v3 今日首页：生物钟 / 请假条 / 高光打卡 / 快捷任务槽 / 结转 / 星光 ----
// 字段口径以 server/app/routers/v3.py 的返回为准；数字一律取接口返回，不写死。
const bioItems = ref([])
const streakInfo = ref(null)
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
  <div class="page home-layout">
    <div v-if="!app.heroCollapsed" id="home-dream-school" class="home-dream-school">
      <SchoolHero compact class="hero-home-presentation" :admission="admission" />
    </div>
    <header class="home-greeting">
      <div class="day-name">
        <span><CalendarDays :size="16" />{{ dayLabel }}</span>
        <h1>{{ auth.user?.nickname || app.nickname }}，欢迎回来</h1>
      </div>
      <div class="greeting-actions">
        <button
          class="fold-cover"
          :aria-expanded="!app.heroCollapsed"
          aria-controls="home-dream-school"
          @click="app.setHeroCollapsed(!app.heroCollapsed)"
        >
          {{ app.heroCollapsed ? '展开梦校' : '收起梦校' }}
        </button>
      </div>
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
          <input v-model="examDraft" class="exam-date-input" type="date" aria-label="考试日期" />
          <button class="btn btn-primary exam-save-btn" :disabled="savingExam" @click="saveExam">
            保存
          </button>
          <button class="btn btn-ghost" @click="editingExam = false">取消</button>
        </template>
        <button v-else class="btn btn-outline exam-edit-btn" @click="startEditExam">
          {{ examDate ? '修改' : '设置' }}
        </button>
      </div>
    </header>
    <SiteHero v-if="appearance.config.show_home_hero" />
    <NoticeBar />
    <CampaignStrip placement="home" />
    <section class="today-card" aria-label="今日进度与专注">
      <section class="today-overview" aria-label="今日概览">
        <div>
          <strong class="tnum">{{ Math.round(timer.todayMin) }}</strong><span>今日分钟</span>
        </div>
        <div>
          <strong class="tnum">{{ timer.todayCount }}</strong><span>专注颗数</span>
        </div>
        <div>
          <strong class="tnum">{{ streakInfo?.streak ?? timer.streak }}</strong><span
            >连续天数</span
          >
        </div>
        <router-link class="due-stat" to="/mistakes"
          ><strong class="tnum">{{ dueCount }}</strong
          ><span>到期复习</span></router-link
        >
      </section>
      <section class="goal-card" aria-label="今日目标">
        <div>
          <strong>今日目标</strong>
          <span v-if="goalRate !== null"
            >{{ fmtMinutes(timer.todayMin) }} / {{ fmtMinutes(goal) }} ({{ goalRate }}%)</span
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
    </section>
    <router-link v-if="dueCount" class="due-review-banner" to="/mistakes"
      ><AlarmClock :size="18" /><span
        >今天有 <strong>{{ dueCount }}</strong> 道错题到期复习</span
      ><span class="due-review-go">去复习</span><ChevronRight :size="16"
    /></router-link>
    <div class="study-spread">
      <section class="card today-tasks" aria-label="今日任务">
        <header>
          <h2><ListChecks :size="20" />今日任务</h2>
          <div class="task-heading-actions">
            <button type="button" class="btn btn-glass" :disabled="rolloverBusy" @click="rollover">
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
      <section class="card home-week" aria-label="近 7 天专注">
        <header>
          <div>
            <h2><ChartColumn :size="20" />近 7 天专注</h2>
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
    </div>
    <nav class="home-shortcuts" aria-label="学习快捷入口">
      <router-link to="/mistakes"
        ><span class="shortcut-ic"><NotebookPen :size="20" /></span>错题复习</router-link
      ><router-link to="/posts"
        ><span class="shortcut-ic"><MessagesSquare :size="20" /></span>动态广场</router-link
      ><router-link to="/resources"
        ><span class="shortcut-ic"><FolderOpen :size="20" /></span>资料库</router-link
      >
      <span class="v3-entries"
        ><router-link to="/ai"
          ><span class="shortcut-ic"><Sparkles :size="20" /></span>AI 助教</router-link
        ><router-link to="/overview"
          ><span class="shortcut-ic"><LayoutGrid :size="20" /></span>全功能总览板</router-link
        >
      </span>
    </nav>
    <TimeNodesHome :primary-exam-date="examDate" />
    <details class="home-more">
      <summary>学习工具与详细进度 <ChevronDown :size="18" /></summary>
      <div class="home-more-content">
        <section class="v3-home" aria-label="打卡与备考工具">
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
  background: linear-gradient(135deg, var(--mint), rgba(139, 92, 246, 0.08)), var(--glass);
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
</style>
<style scoped src="../assets/styles/home-redesign.css"></style>
