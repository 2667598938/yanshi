<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import NoticeBar from '../../notifications/components/NoticeBar.vue'
import SiteHero from '../../../app/components/SiteHero.vue'
import SchoolHero from '../../schools/components/SchoolHero.vue'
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
  LayoutGrid, BookOpenCheck, BarChart3, Target, ListChecks,
} from 'lucide-vue-next'
import { http } from '../../../platform/http/client'
import { taskDay, remainingMinutes } from '../utils/weeklyPlan'
import { useSubjectsStore } from '../stores/subjects'
import { useTimerStore } from '../stores/timer'
import { useTasksStore } from '../stores/tasks'
import { useMistakesStore } from '../stores/mistakes'
import { goalCompletionPercent, useDailyGoalMinutes } from '../composables/useStudyGoal'
import { useAppStore } from '../../../app/stores/app'
import { useAuthStore } from '../../account/stores/auth'
import { useClockStore } from '../../../shared/stores/clock'
import { useProfileStore } from '../../account/stores/profile'
import { useAppearanceStore } from '../../operations/stores/appearance'
import { askConfirm } from '../../../shared/composables/useConfirm'
import { useToast } from '../../../shared/composables/useToast'
import { useExamCountdown } from '../composables/useExamCountdown'
import { fmtClock } from '../../../shared/utils/date'
import { syncNow, prepareTaskRollover } from '../../../platform/sync/engine'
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
const subjects = useSubjectsStore()
const quickSubject = ref('')
// P2：错题到期提醒置顶在首页（站内提醒，不做浏览器推送）。
const dueCount = computed(() => mistakes.dueReview.length)
const goalRate = computed(() => goalCompletionPercent(timer.todayMin, goal.value))
const goalFill = computed(() => Math.min(100, Math.max(0, goalRate.value)))
const periods = [
  { id: 'morning', label: '上午' },
  { id: 'afternoon', label: '下午' },
  { id: 'evening', label: '晚间' },
]
function currentPeriod() {
  const hour = new Date((clock.now || Date.now()) + 8 * 3600000).getUTCHours()
  return hour < 12 ? 'morning' : hour < 18 ? 'afternoon' : 'evening'
}
const taskPeriod = ref(currentPeriod())
watch(() => clock.today, () => { taskPeriod.value = currentPeriod() })
const dayLabel = computed(() => {
  const d = new Date(clock.today + 'T00:00:00Z')
  return `${d.getUTCMonth()+1}月${d.getUTCDate()}日  星期${'日一二三四五六'[d.getUTCDay()]}`
})
const unfinished = computed(() => tasks.todayAll.filter(t => !t.done))
const doneCount = computed(() => tasks.todayAll.length - unfinished.value.length)
const nextTask = computed(() => unfinished.value.find(t=>t.dayPeriod === currentPeriod()) || unfinished.value[0])
const overdue = computed(() => (tasks.dueToday || []).filter(t=>taskDay(t) < clock.today))
const workload = computed(() => unfinished.value.reduce((sum,t)=>sum + remainingMinutes(t,timer.taskSeconds),0))
const overBudget = computed(() => goal.value > 0 && workload.value > Math.max(0,goal.value-Math.round(timer.todayMin)))
const starterTasks = [
  {subject:/^英语/, title:'精读一篇英语真题阅读', minutes:25, check:'标出定位句，整理不熟悉的表达'},
  {subject:/^(专业课|408)/, title:'默写一组专业课知识点', minutes:30, check:'合上书写出框架，对照教材补全遗漏'},
  {title:'复盘一道错题', minutes:15, check:'独立重做，并写下错因和下次的检查方法'},
]
async function addStarter(item) {
  if (saving.value) return
  saving.value = true
  try {
    const subjectId = item.subject ? subjects.active.find(s => item.subject.test(s.name))?.id : mistakes.dueReview[0]?.subjectId
    await tasks.add({subjectId:subjectId || quickSubject.value || 'other', title:item.title, estimatedMin:item.minutes, acceptCriteria:item.check, dueDate:clock.today, dayPeriod:currentPeriod()})
  } catch (e) { toast(e.message || '未能创建任务，请重试') }
  finally {saving.value=false}
}
function focusTask(task) {
  if (!task || timer.current || timer.isResting) return '/focus'
  const query = new URLSearchParams({taskId: task.id})
  if (task.subjectId && task.subjectId !== 'other') query.set('subjectId',task.subjectId)
  return '/focus?' + query
}
async function bringForward(task) {
  if (saving.value) return
  saving.value=true
  try {
    const change = task.scheduledDay ? {scheduledDay:clock.today} : {dueDate:clock.today}
    await tasks.update(task.id, {...change, dayPeriod:currentPeriod()})
    toast('已加入今天的计划')
  } catch(e) {toast(e.message || '任务调整失败')}
  finally {saving.value=false}
}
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
})

// ---- v3 今日首页：生物钟 / 请假条 / 高光打卡 / 快捷任务槽 / 结转 / 星光 ----
// 字段口径以 server/app/modules/study/routes 的返回为准；数字一律取接口返回，不写死。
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
  const ids = unfinished.value.map(t => t.id)
  if (!ids.length) return toast('今天没有未完成任务')
  const day = clock.today
  const owner = auth.user?.id
  rolloverBusy.value = true
  try {
    if (!(await askConfirm(`把今天剩余的 ${ids.length} 项任务安排到明天？已排期的任务保留截止日，可能逾期。已完成和之前逾期的任务不变。`, { confirmLabel: '移到明天' }))) return
    if (day !== clock.today || auth.user?.id !== owner) return
    if (auth.isLoggedIn) {
      await prepareTaskRollover()
    }
    if (day !== clock.today || auth.user?.id !== owner) return
    const d = await http.post('/v3/tasks/rollover', { date: day, task_ids: ids })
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
    if (auth.isLoggedIn) await syncNow()
    toast(`已创建任务「${slot.title}」`)
  } catch (e) {
    toast(e.message || '开始失败')
  }
}
async function add() {
  if (saving.value || !title.value.trim()) return
  saving.value = true
  try {
    await tasks.add({ ...(quickSubject.value ? {subjectId:quickSubject.value} : {}), title: title.value, dueDate: clock.today, dayPeriod: taskPeriod.value })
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
    <header class="home-greeting">
      <div><p class="plan-date">{{ dayLabel }}</p><h1>今日备考</h1></div>
      <div class="greeting-actions">
        <router-link to="/spaces" class="btn btn-glass">学习空间</router-link>
        <button type="button" class="btn btn-glass" :aria-expanded="!app.heroCollapsed" aria-controls="home-dream-school" @click="app.setHeroCollapsed(!app.heroCollapsed)">{{ app.heroCollapsed ? '展开梦校' : '收起梦校' }}</button>
      </div>
    </header>
    <div class="study-columns">
      <div class="study-column main-plan">
        <section class="session-lead">
          <svg class="landscape" viewBox="0 0 560 218" preserveAspectRatio="xMaxYMax slice" aria-hidden="true">
            <circle cx="460" cy="86" r="43" fill="#ffdf9d"/>
            <path fill="#92c9d0" d="M0 190L200 153 320 117 358 125 434 77 470 107 507 91 560 123V218H0Z"/>
            <path fill="#5195aa" d="M0 192L175 142 247 165 381 121 408 129 492 100 560 68V218H0Z"/>
            <path fill="#276a86" d="M0 171Q130 140 293 178T560 111V218H0Z"/>
            <path fill="#164761" d="M0 179Q180 170 252 195T560 153V218H0Z"/>
            <path d="M392 51q6 -3 11 3q2 -6 9 -6 M365 68q5 -2 9 3q2 -5 8 -5" fill="none" stroke="#f8fbff" stroke-width="2" stroke-linecap="round"/>
          </svg>
          <div class="lead-copy">
            <span class="lead-label"><Target :size="16"/>{{ timer.current ? '正在进行' : nextTask ? '下一项任务' : '今日专注' }}</span>
            <h2 :title="timer.current ? undefined : nextTask?.title">{{timer.current ? '保持自己的节奏' : nextTask?.title || (doneCount ? '今天的计划已完成' : '从一次专注开始')}}</h2>
            <p v-if="!timer.current">{{ nextTask?.acceptCriteria || (nextTask ? '完成后回到这里，勾选已完成的任务。' : dueCount ? '还有 ' + dueCount + ' 道到期错题，适合先复习。' : '选好任务，开始一轮专注。') }}</p>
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
      <button v-else class="btn btn-primary start-focus" @click="router.push(focusTask(nextTask))">
        <Play :size="24" /><span>{{ timer.isResting ? '休息中 · 查看计时' : nextTask ? '开始专注' : '开始学习' }}</span
        ><ChevronRight :size="20" />
      </button>
    </section>
          </div>
        </section>
        <section class="card today-tasks" aria-label="今日任务">
          <header>
            <h2>今日任务</h2>
            <div class="task-heading-actions">
              <button
                type="button"
                class="btn btn-glass"
                :disabled="rolloverBusy || !unfinished.length"
                @click="rollover"
              >
                移到明天
              </button>
              <router-link to="/tasks"
                >全部 {{ tasks.todayAll.length }} 项 <ChevronRight :size="16"
              /></router-link>
            </div>
          </header>
          <div class="plan-status" v-if="taskGroups.length">
            <span>已完成 {{ doneCount }} / {{ tasks.todayAll.length }} 项</span>
            <span v-if="workload">剩余预估 {{ workload }} 分钟</span>
          </div>
          <p v-if="overBudget" class="load-note">预估时长超过今天剩余的专注目标，可以优先完成最重要的一项。</p>
          <p v-else-if="taskGroups.length && !unfinished.length" class="load-note">今日计划已完成，可以整理错题或休息一下。</p>
          <p v-if="!taskGroups.length" class="plan-intro">点选一项加入计划，或写下自己的任务。</p>
          <div class="starters" v-if="!taskGroups.length">
            <button v-for="item in starterTasks" :key="item.title" type="button" :disabled="saving" @click="addStarter(item)">
              <Plus :size="17"/><span>{{item.title}}</span><small>{{item.minutes}} 分钟</small>
            </button>
          </div>
          <div v-for="group in taskGroups" :key="group.id" class="task-period-group">
            <h3>{{ group.label }}</h3>
            <div v-for="task in group.rows" :key="task.id" class="plan-line"><label class="task-row">
              <input type="checkbox" :checked="!!task.done" @change="toggle(task)" />
              <span :class="{ done: task.done }">{{ task.title }}</span>
              <span v-if="celebratedTask === task.id" class="task-celebration" aria-hidden="true"
                >✦</span
              >
            </label><router-link v-if="!task.done && !timer.current && !timer.isResting" :to="focusTask(task)" :aria-label="'专注学习 ' + task.title" class="plan-start"><Play :size="15"/>专注</router-link></div>
          </div>
          <div class="quick-subject">
            <select v-model="quickSubject" aria-label="新任务科目">
              <option value="">选择科目（选填）</option>
              <option v-for="s in subjects.active" :key="s.id" :value="s.id">{{ s.name }}</option>
            </select>
            <router-link to="/plan">分科周计划 <ChevronRight :size="15" /></router-link>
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
              placeholder="添加今日任务"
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
          <details v-if="overdue.length" class="older-tasks">
            <summary>之前未完成的任务 · {{overdue.length}} 项</summary>
            <div v-for="task in overdue" :key="task.id" class="plan-line">
              <span>{{task.title}} <small>{{taskDay(task)}}</small></span>
              <button type="button" class="plan-start" :disabled="saving" @click="bringForward(task)">移到今天</button>
            </div>
          </details>
        </section>

        <nav class="exam-tools" aria-label="备考工具">
          <router-link to="/mistakes"><BookOpenCheck/><span>错题本<small>{{dueCount ? dueCount + ' 道待复习':'记录与复习'}}</small></span></router-link>
          <router-link to="/papers"><ListChecks/><span>真题套卷<small>录入与对比</small></span></router-link>
          <router-link to="/stats"><BarChart3/><span>学习统计<small>分析进度</small></span></router-link>
        </nav>
      </div>
      <div class="study-column metrics">
    <p v-if="auth.user?.custom_motto?.trim()" class="card personal-motto" aria-label="我的专属寄语">{{ auth.user.custom_motto }}</p>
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
    <section class="card today-card" aria-label="今日进度与专注">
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

        <router-link v-if="dueCount" class="due-review-banner" to="/mistakes"><AlarmClock :size="20"/><span><strong>{{dueCount}}</strong> 道错题到期复习</span><span class="due-review-go">去复习</span><ChevronRight :size="16"/></router-link>
        <section class="card home-week" aria-label="近 7 天专注">
          <header>
            <div>
              <span class="week-eyebrow">学习节奏</span>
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
        <TimeNodesHome :primary-exam-date="examDate" />
      </div>
    </div>
    <NoticeBar />
    <div class="extra-tools">
    <nav class="home-shortcuts v3-entries" aria-label="AI 与总览入口">
      <router-link to="/ai"
        ><span class="shortcut-ic"><Sparkles :size="20" /></span>AI 助教</router-link
      ><router-link to="/overview"
        ><span class="shortcut-ic"><LayoutGrid :size="20" /></span>功能总览</router-link
      >
    </nav>
        <nav class="home-shortcuts" aria-label="学习快捷入口">
          <router-link to="/mistakes"
            ><span class="shortcut-ic"><NotebookPen :size="20" /></span>错题复习</router-link
          ><router-link to="/posts"
            ><span class="shortcut-ic"><MessagesSquare :size="20" /></span>动态广场</router-link
          ><router-link to="/resources"
            ><span class="shortcut-ic"><FolderOpen :size="20" /></span>资料库</router-link
          >
        </nav>
    </div>
    <details class="home-more card">
      <summary>学习习惯、快捷任务与签到</summary>
      <div class="home-more-content">
        <section class="v3-home" aria-label="学习习惯与签到">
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
    <SiteHero v-if="appearance.config.show_home_hero" />
    <div v-if="!app.heroCollapsed" id="home-dream-school" class="home-dream-school">
      <SchoolHero compact class="hero-home-presentation" :admission="admission" />
    </div>
  </div>
</template>
<style scoped src="../styles/home-view.css"></style>

<style scoped src="../styles/home-redesign.css"></style>

<style scoped>
.quick-subject { display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px; margin-top:12px; }
.quick-subject select { max-width:60%; border:1px solid var(--line); background:var(--card); border-radius:10px; padding:0 8px; min-height:44px; }
.quick-subject a { min-height:44px; display:inline-flex; align-items:center; color:var(--primary); font-weight:600; }
</style>
