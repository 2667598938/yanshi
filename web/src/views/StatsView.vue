<script setup>
import { ref, computed, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  Clock3,
  Timer as TimerIcon,
  Flame,
  CalendarDays,
  Play,
  ChevronLeft,
  ChevronRight,
  ChevronDown,
  Download,
  FileImage,
  CheckCircle2,
  NotebookPen,
  Target,
  ListChecks,
} from 'lucide-vue-next'
import Heatmap from '../components/Heatmap.vue'
import StatsTrend from '../components/StatsTrend.vue'
import SubjectIcon from '../components/SubjectIcon.vue'
import { useTimerStore } from '../stores/timer'
import { useSubjectsStore } from '../stores/subjects'
import { useTasksStore } from '../stores/tasks'
import { useMistakesStore } from '../stores/mistakes'
import { useAppearanceStore } from '../stores/appearance'
import { useClockStore } from '../stores/clock'
import { ACTIVITIES, ACTIVITY_MAP } from '../data/subjects'
import { fmtMinutes, todayKey, addDaysKey, diffDayKeys, isDayKey, mdLabel } from '../utils/date'
import {
  filterSessions,
  sumMin,
  dailySeries,
  weeklySeries,
  subjectBreakdown,
  buildYearWeeks,
  buildMonthWeeks,
  buildWeekDays,
  monthLabels,
  firstDate,
  weekStartKey,
  periodBounds,
  contentBreakdown,
  STATS_GLOSSARY,
} from '../utils/stats'
import { goalCompletionPercent, useDailyGoalMinutes } from '../composables/useStudyGoal'
import { useToast } from '../composables/useToast'
import { buildSessionsCsv } from '../utils/csv'

const router = useRouter()
const timer = useTimerStore()
const subjects = useSubjectsStore()
const tasks = useTasksStore()
const mistakes = useMistakesStore()
const clock = useClockStore()
const appearance = useAppearanceStore()
const { toast } = useToast()

const rows = computed(() => timer.effectiveSessions)
const today = computed(() => clock.today)
const thisMonday = computed(() => weekStartKey(today.value))
const isEmpty = computed(() => timer.totalMin === 0)
const contentPeriod = ref('day')
const contentOpen = ref(typeof window === 'undefined' || window.innerWidth >= 960)
// 未指定历史日期时，统计随学习日跨天。
const pickedDate = ref('')
const contentDate = computed({
  get: () => pickedDate.value || today.value,
  set: (key) => {
    pickedDate.value = isDayKey(key) && key !== today.value ? key : ''
  },
})
const contentBounds = computed(() => periodBounds(contentPeriod.value, contentDate.value))
const periodLabel = computed(() => {
  const { start, end } = contentBounds.value
  if (start <= today.value && today.value <= end) {
    return { day: '今日', week: '本周', month: '本月', year: '今年' }[contentPeriod.value]
  }
  if (contentPeriod.value === 'week') return `${start} 至 ${end}`
  const year = start.slice(0, 4)
  if (contentPeriod.value === 'month') return `${year}年${Number(start.slice(5, 7))}月`
  if (contentPeriod.value === 'year') return `${year}年`
  return start
})
const contentStats = computed(() =>
  contentBreakdown(filterSessions(rows.value, contentBounds.value)),
)
const contentTotal = computed(() => contentStats.value.reduce((sum, row) => sum + row.sec, 0))
const totalLabel = computed(() => `${Math.round(contentTotal.value / 60)} 分钟`)
const selectedContent = ref('')
watch(contentBounds, () => {
  selectedContent.value = ''
})
const pieSlices = computed(() => {
  let offset = 0
  return contentStats.value.map((item) => {
    const slice = { ...item, offset }
    offset += item.pct
    return slice
  })
})
const activeContent = computed(() =>
  contentStats.value.find((item) => item.name === selectedContent.value),
)

// ===== 本周 =====
const weekRows = computed(() =>
  filterSessions(rows.value, { start: thisMonday.value, end: today.value }),
)
const weekMin = computed(() => sumMin(weekRows.value))
const weekDaysPassed = computed(() => diffDayKeys(thisMonday.value, today.value) + 1)
const weekAvg = computed(() => Math.round(weekMin.value / weekDaysPassed.value))
const dailyGoalMin = useDailyGoalMinutes()
const weekGoal = computed(() => (dailyGoalMin.value > 0 ? dailyGoalMin.value * 7 : null))
const weekRate = computed(() => goalCompletionPercent(weekMin.value, weekGoal.value))
const weekGoalFill = computed(() => Math.min(100, weekRate.value))
const weekTaskRate = computed(() => tasks.rangeRate(thisMonday.value, today.value))
const weekMistakes = computed(() => mistakes.countByDateRange(thisMonday.value, today.value))
const masteredMistakes = computed(() => mistakes.list.filter((mistake) => mistake.mastered).length)
const lastSevenDays = computed(() =>
  dailySeries(rows.value, addDaysKey(today.value, -6), today.value),
)
const dailyMax = computed(() => Math.max(1, ...lastSevenDays.value.map((day) => day.min)))

// ===== 科目占比 =====
function breakdownBySubject(sessions) {
  const byId = subjects.byId
  const categorizedRows = sessions.map((row) =>
    row.subjectId && Object.hasOwn(byId, row.subjectId) ? row : { ...row, subjectId: '' },
  )
  return subjectBreakdown(categorizedRows, subjects)
}
const breakdown = computed(() => breakdownBySubject(rows.value))

// ===== 学习类型占比 =====
const actStats = computed(() => {
  const secondsByType = {}
  for (const session of rows.value) {
    const type = Object.hasOwn(ACTIVITY_MAP, session.activityType) ? session.activityType : '_none'
    secondsByType[type] = (secondsByType[type] || 0) + Number(session.actualSec)
  }
  const totalSeconds = Object.values(secondsByType).reduce((sum, seconds) => sum + seconds, 0)
  if (!totalSeconds) return []

  return [...ACTIVITIES, { id: '_none', name: '未标注', color: '#9aa7b8' }]
    .map(({ id, name, color }) => ({ name, color, seconds: secondsByType[id] || 0 }))
    .filter((row) => row.seconds > 0)
    .sort((a, b) => b.seconds - a.seconds)
    .map((row) => ({ ...row, pct: Math.round((row.seconds / totalSeconds) * 100) }))
})

// ===== 12 周趋势（可选科目）=====
const trendSub = ref('')
const trendRows = computed(() =>
  filterSessions(rows.value, { subjectId: trendSub.value || undefined }),
)
const trend = computed(() =>
  weeklySeries(trendRows.value, 12, today.value).map((w) => ({
    ...w,
    label: mdLabel(w.weekStart),
  })),
)

// ===== 热力图 =====
const view = ref('recent')
const heatSub = ref('')
const now = new Date(today.value + 'T00:00:00')
const yCursor = ref(now.getFullYear())
const mCursor = ref({ year: now.getFullYear(), month: now.getMonth() })
const wCursor = ref(weekStartKey(today.value))
const selected = ref(today.value)
const heatShotRef = ref(null)

const minYear = computed(() => Number(firstDate(rows.value).slice(0, 4)))
const minWeek = computed(() => weekStartKey(firstDate(rows.value)))
const heatRows = computed(() =>
  filterSessions(rows.value, { subjectId: heatSub.value || undefined }),
)
const heatMinMap = computed(() => {
  const map = {}
  heatRows.value.forEach((s) => {
    map[s.date] = (map[s.date] || 0) + s.actualSec / 60
  })
  return map
})
const recentStart = computed(() => addDaysKey(thisMonday.value, -13 * 7))
const heatColumns = computed(() => {
  if (view.value === 'year') return buildYearWeeks(yCursor.value, heatMinMap.value)
  if (view.value !== 'recent') return []
  return Array.from({ length: 14 }, (_, index) =>
    buildWeekDays(addDaysKey(recentStart.value, index * 7), heatMinMap.value, today.value).map(
      (day) => ({ ...day, inYear: true }),
    ),
  )
})
const heatMonthLabels = computed(() => monthLabels(heatColumns.value))
const monthWeeks = computed(() =>
  view.value === 'month'
    ? buildMonthWeeks(mCursor.value.year, mCursor.value.month, heatMinMap.value)
    : [],
)
const weekDays = computed(() =>
  view.value === 'week' ? buildWeekDays(wCursor.value, heatMinMap.value) : [],
)

const cursorLabel = computed(() => {
  if (view.value === 'recent') return `${mdLabel(recentStart.value)} – ${mdLabel(today.value)}`
  if (view.value === 'year') return yCursor.value + '年'
  if (view.value === 'month') return mCursor.value.year + '年' + (mCursor.value.month + 1) + '月'
  const end = addDaysKey(wCursor.value, 6)
  return wCursor.value.slice(5).replace('-', '/') + ' – ' + end.slice(5).replace('-', '/')
})
function canPrev() {
  if (view.value === 'year') return yCursor.value > minYear.value
  if (view.value === 'month')
    return mCursor.value.year * 12 + mCursor.value.month > minYear.value * 12
  return wCursor.value > minWeek.value
}
function canNext() {
  if (view.value === 'year') return yCursor.value < Number(today.value.slice(0, 4))
  if (view.value === 'month') {
    return (
      mCursor.value.year * 12 + mCursor.value.month <
      Number(today.value.slice(0, 4)) * 12 + Number(today.value.slice(5, 7)) - 1
    )
  }
  return wCursor.value < weekStartKey(today.value)
}
function prev() {
  if (!canPrev()) return
  if (view.value === 'year') yCursor.value -= 1
  else if (view.value === 'month') {
    let { year, month } = mCursor.value
    month -= 1
    if (month < 0) {
      month = 11
      year -= 1
    }
    mCursor.value = { year, month }
  } else {
    wCursor.value = weekStartKey(addDaysKey(wCursor.value, -7))
  }
}
function next() {
  if (!canNext()) return
  if (view.value === 'year') yCursor.value += 1
  else if (view.value === 'month') {
    let { year, month } = mCursor.value
    month += 1
    if (month > 11) {
      month = 0
      year += 1
    }
    mCursor.value = { year, month }
  } else {
    wCursor.value = weekStartKey(addDaysKey(wCursor.value, 7))
  }
}

// 选中当天详情
const selRows = computed(() => heatRows.value.filter((s) => s.date === selected.value))
const selMin = computed(() => Math.round(selRows.value.reduce((a, s) => a + s.actualSec / 60, 0)))
const selCount = computed(() => selRows.value.length)
const selDetail = computed(() => breakdownBySubject(selRows.value))
const selMistakes = computed(() => mistakes.byDate[selected.value] || [])
const dueTasks = computed(() => tasks.list.filter((t) => t.dueDate === selected.value))
const scheduledTasks = computed(() => tasks.list.filter((t) => t.scheduledDay === selected.value))
const selTitle = computed(() => {
  const d = new Date(selected.value + 'T00:00:00')
  const dow = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'][d.getDay()]
  return selected.value.replace(/-/g, '/') + ' ' + dow
})

// ===== 无效计时：不计入任何数字，但条数与分钟数都在页上可见 =====
const invalidSessions = computed(() =>
  timer.sessions.filter((row) => row.conflict_flag || row.validation_issue),
)
const invalidMin = computed(() =>
  Math.round(
    invalidSessions.value.reduce((sum, row) => {
      const seconds = row.conflict_duration_sec ?? row.actualSec
      return Number.isFinite(seconds) && seconds > 0 ? sum + seconds : sum
    }, 0) / 60,
  ),
)
const glossaryEntries = Object.entries(STATS_GLOSSARY)

// 导出
function downloadFile(content, filename, mime, isDataUrl) {
  let href
  if (isDataUrl) href = content
  else {
    const blob = new Blob([content], { type: mime + ';charset=utf-8' })
    href = URL.createObjectURL(blob)
  }
  const a = document.createElement('a')
  a.href = href
  a.download = filename
  a.click()
  if (!isDataUrl) setTimeout(() => URL.revokeObjectURL(href), 1000)
}
async function exportPng() {
  if (!heatShotRef.value) return
  try {
    const { toPng } = await import('html-to-image')
    const dataUrl = await toPng(heatShotRef.value, {
      backgroundColor: '#ffffff',
      pixelRatio: 2,
      cacheBust: false,
    })
    downloadFile(dataUrl, `研时热力图_${cursorLabel.value}.png`, '', true)
    toast('已导出热力图')
  } catch {
    toast('导出失败，请截图保存')
  }
}
function exportCsv() {
  // 导出范围：当前科目筛选下的全部有效计时；年/月/周定位只影响热力图展示。
  const subjectsById = subjects.byId
  const csv = buildSessionsCsv(
    heatRows.value,
    (s) => (Object.hasOwn(subjectsById, s.subjectId) ? subjectsById[s.subjectId].name : '未分类'),
    (s) =>
      Object.hasOwn(ACTIVITY_MAP, s.activityType) ? ACTIVITY_MAP[s.activityType].name : '未标注',
  )
  const suffix = heatSub.value ? subjects.byId[heatSub.value]?.name || '所选科目' : '全部'
  downloadFile(csv, `研时学习记录_${suffix}.csv`, 'text/csv')
  toast(`已导出 ${heatRows.value.length} 条（当前科目筛选，全部日期）`)
}
</script>

<template>
  <div>
    <div class="nav">
      <div>
        <div class="nav-title">数据仪表盘</div>
        <div class="nav-sub">时长 + 任务 + 错题一起看，拒绝假努力</div>
      </div>
    </div>

    <div class="page stats-layout unbound-r2">
      <nav class="mobile-section-nav" aria-label="统计页快速定位">
        <a href="#stats-overview">概览</a>
        <template v-if="!isEmpty">
          <a href="#stats-goal">目标</a>
          <a href="#stats-daily">近 7 天</a>
          <a href="#stats-heatmap">热力</a>
          <a href="#stats-content">内容</a>
          <a href="#stats-trend">趋势</a>
        </template>
        <a href="#stats-glossary">口径</a>
      </nav>
      <p v-if="invalidSessions.length" class="card invalid-sessions-note">
        有 {{ invalidSessions.length }} 条计时记录（共
        {{
          fmtMinutes(invalidMin)
        }}）因冲突或校验问题暂不计入统计。请联网后通过计时冲突提示处理，处理后重新计入。
      </p>
      <details
        id="stats-content"
        v-if="!isEmpty"
        class="card content-summary"
        :class="{ empty: !contentStats.length }"
        :open="contentOpen"
        @toggle="contentOpen = $event.target.open"
      >
        <summary class="content-summary-head">
          <span class="card-title">学习内容分布</span>
          <ChevronDown class="summary-chevron" :size="18" />
        </summary>
        <div class="pill-row">
          <button
            v-for="[key, label] in [
              ['day', '日'],
              ['week', '周'],
              ['month', '月'],
              ['year', '年'],
            ]"
            :key="key"
            class="pill"
            :class="{ active: contentPeriod === key }"
            :aria-pressed="contentPeriod === key"
            @click="contentPeriod = key"
          >
            {{ label }}
          </button>
        </div>
        <div class="date-field">
          <CalendarDays :size="16" />
          <input v-model="contentDate" aria-label="统计日期" type="date" class="input" />
          <button type="button" class="date-today" @click="contentDate = today">今天</button>
        </div>
        <div class="content-chart">
          <div class="content-pie-wrap">
            <svg
              class="content-pie"
              viewBox="0 0 120 120"
              role="img"
              :aria-label="`${periodLabel}专注${Math.round(contentTotal / 60)}分钟`"
            >
              <circle class="pie-track" cx="60" cy="60" r="47" />
              <circle
                v-for="slice in pieSlices"
                :key="slice.name"
                class="pie-slice"
                :class="{ dimmed: activeContent && activeContent.name !== slice.name }"
                cx="60"
                cy="60"
                r="47"
                pathLength="100"
                :stroke="slice.color"
                :style="{ strokeDasharray: `${slice.pct} 100`, strokeDashoffset: -slice.offset }"
              />
            </svg>
            <div class="content-pie-center">
              <strong>{{
                activeContent
                  ? fmtMinutes(activeContent.sec / 60)
                  : contentStats.length
                    ? totalLabel
                    : '暂无'
              }}</strong>
              <small>{{
                activeContent?.name || (contentStats.length ? '总专注' : periodLabel)
              }}</small>
            </div>
          </div>
          <div v-if="contentStats.length" class="content-legend">
            <button
              v-for="item in contentStats"
              :key="item.name"
              type="button"
              class="legend-row"
              :aria-pressed="selectedContent === item.name"
              @click="selectedContent = selectedContent === item.name ? '' : item.name"
            >
              <span class="legend-name"
                ><i :style="{ background: item.color }"></i>{{ item.name }}</span
              >
              <small>{{ (item.sec / 60).toFixed(1) }} 分钟 · {{ item.pct.toFixed(1) }}%</small>
            </button>
          </div>
          <p v-else class="content-empty">{{ periodLabel }}还没有专注记录</p>
        </div>
      </details>
      <div id="stats-overview" class="triad">
        <div class="tri-card">
          <Clock3 :size="17" class="tri-ic t1" />
          <div class="tri-num tnum">{{ fmtMinutes(weekMin) }}</div>
          <div class="tri-cap">本周时长</div>
        </div>
        <router-link to="/tasks" class="tri-card">
          <ListChecks :size="17" class="tri-ic t2" />
          <div class="tri-num tnum">{{ weekTaskRate === null ? '—' : weekTaskRate + '%' }}</div>
          <div class="tri-cap">任务完成</div>
        </router-link>
        <router-link to="/mistakes" class="tri-card">
          <NotebookPen :size="17" class="tri-ic t3" />
          <div class="tri-num tnum">{{ masteredMistakes }} / {{ mistakes.list.length }}</div>
          <div class="tri-cap">错题已掌握 · 总数</div>
          <div v-if="weekMistakes" class="tri-cap">本周新增 {{ weekMistakes }} 道</div>
        </router-link>
      </div>
      <!-- 空态 -->
      <div v-if="isEmpty" class="card empty-block">
        <TimerIcon :size="40" :stroke-width="1.5" class="empty-ic" />
        <div class="empty-title">还没有专注记录</div>
        <div class="sub">开始第一次专注，数据会在这里慢慢长成森林。</div>
        <button class="btn btn-tomato btn-sm mt12" @click="router.push('/focus')">
          <Play :size="15" />去专注
        </button>
      </div>

      <template v-else>
        <!-- 核心指标 -->
        <div class="card overview">
          <div class="ov-item">
            <div class="ov-ic c1"><Clock3 :size="16" /></div>
            <div class="ov-num tnum">{{ fmtMinutes(timer.totalMin) }}</div>
            <div class="ov-label">累计专注</div>
          </div>
          <div class="ov-item">
            <div class="ov-ic c4"><CalendarDays :size="16" /></div>
            <div class="ov-num tnum">{{ fmtMinutes(weekAvg) }}</div>
            <div class="ov-label">本周日均</div>
          </div>
          <div class="ov-item">
            <div class="ov-ic c3"><Flame :size="16" /></div>
            <div class="ov-num tnum">{{ timer.streak }}</div>
            <div class="ov-label">连续天数</div>
          </div>
          <div class="ov-item">
            <div class="ov-ic c2"><TimerIcon :size="16" /></div>
            <div class="ov-num tnum">{{ fmtMinutes(Math.round(timer.longestSec / 60)) }}</div>
            <div class="ov-label">最长单次</div>
          </div>
        </div>
        <p class="ov-note">
          连续天数只计已完成（done）的专注，断 1 天归零；本周日均 = 本周时长 ÷ 本周一到今天的天数。
        </p>

        <!-- 本周目标 -->
        <div id="stats-goal" class="goal-card">
          <div class="goal-top">
            <div>
              <div class="goal-label">
                {{ weekGoal === null ? '本周专注' : `本周目标（${fmtMinutes(weekGoal)}）` }}
              </div>
              <div class="goal-num tnum">
                {{ fmtMinutes(weekMin) }}
                <span v-if="weekGoal !== null" class="goal-unit">/ {{ fmtMinutes(weekGoal) }}</span>
              </div>
            </div>
            <div
              v-if="weekRate !== null"
              class="goal-ring"
              :style="{
                background: `conic-gradient(var(--primary) ${weekGoalFill * 3.6}deg, #e3edf7 0deg)`,
              }"
            >
              <div class="ring-inner tnum">{{ weekRate }}%</div>
            </div>
          </div>
          <div
            v-if="weekRate !== null"
            class="goal-bar"
            role="progressbar"
            aria-label="本周学习目标完成进度"
            aria-valuemin="0"
            aria-valuemax="100"
            :aria-valuenow="weekGoalFill"
          >
            <div class="goal-fill" :style="{ width: weekGoalFill + '%' }"></div>
          </div>
          <p class="goal-note">
            {{
              weekGoal !== null
                ? '每周目标 = 每日目标 × 7'
                : dailyGoalMin === 0
                  ? '每日目标为休息日'
                  : '未设置每日目标'
            }}
          </p>
        </div>

        <section id="stats-daily" class="card daily-focus">
          <h2 class="card-title">近 7 天专注</h2>
          <ol class="daily-focus-list">
            <li v-for="day in lastSevenDays" :key="day.date">
              <time :datetime="day.date">{{ mdLabel(day.date) }}</time>
              <span class="daily-focus-track" aria-hidden="true"
                ><i :style="{ width: `${(day.min / dailyMax) * 100}%` }"></i
              ></span>
              <strong>{{ fmtMinutes(day.min) }}</strong>
            </li>
          </ol>
        </section>

        <!-- 热力图 -->
        <div id="stats-heatmap" class="card heatmap-card">
          <div class="heat-toolbar">
            <div class="seg">
              <button
                :class="{ on: view === 'recent' }"
                :aria-pressed="view === 'recent'"
                @click="view = 'recent'"
              >
                近 14 周
              </button>
              <button
                :class="{ on: view === 'year' }"
                :aria-pressed="view === 'year'"
                @click="view = 'year'"
              >
                年
              </button>
              <button
                :class="{ on: view === 'month' }"
                :aria-pressed="view === 'month'"
                @click="view = 'month'"
              >
                月
              </button>
              <button
                :class="{ on: view === 'week' }"
                :aria-pressed="view === 'week'"
                @click="view = 'week'"
              >
                周
              </button>
            </div>
            <div class="export-btns">
              <button class="exp" @click="exportPng"><FileImage :size="15" />图片</button>
              <button
                class="exp"
                title="CSV 导出当前科目筛选下的全部有效计时（不受年/月/周定位影响）"
                @click="exportCsv"
              >
                <Download :size="15" />CSV
              </button>
            </div>
          </div>

          <!-- 科目筛选 -->
          <div class="filter-row">
            <button class="fpill" :class="{ on: !heatSub }" @click="heatSub = ''">全部</button>
            <button
              v-for="s in subjects.active"
              :key="s.id"
              class="fpill"
              :class="{ on: heatSub === s.id }"
              :style="heatSub === s.id ? { background: s.color } : {}"
              @click="heatSub = heatSub === s.id ? '' : s.id"
            >
              <SubjectIcon :name="s.icon" :size="12" />{{ s.name }}
            </button>
          </div>

          <!-- 截图区域 -->
          <div ref="heatShotRef" class="heat-shot">
            <div class="shot-title">{{ appearance.config.brand_name }} · 专注热力</div>
            <div class="heat-nav">
              <button
                v-if="view !== 'recent'"
                aria-label="上一个周期"
                :disabled="!canPrev()"
                @click="prev"
              >
                <ChevronLeft :size="16" />
              </button>
              <span class="heat-cur tnum">{{ cursorLabel }}</span>
              <button
                v-if="view !== 'recent'"
                aria-label="下一个周期"
                :disabled="!canNext()"
                @click="next"
              >
                <ChevronRight :size="16" />
              </button>
            </div>
            <Heatmap
              :view="view"
              :year-weeks="heatColumns"
              :month-weeks="monthWeeks"
              :month-labs="heatMonthLabels"
              :week-days="weekDays"
              :selected="selected"
              @select="selected = $event"
            />
            <div class="shot-foot">大雪深埋，静候春来</div>
          </div>

          <!-- 当天详情 -->
          <div class="day-detail">
            <div class="dd-head">
              <span class="dd-date">{{ selTitle }}</span>
              <span class="dd-sum tnum">{{ fmtMinutes(selMin) }} · {{ selCount }} 次专注</span>
            </div>
            <label class="heat-date-select">
              <span>查看日期</span>
              <input
                type="date"
                :value="selected"
                @change="selected = $event.target.value || today"
              />
            </label>
            <div v-if="selDetail.length" class="dd-subs">
              <div v-for="d in selDetail" :key="d.subjectId" class="dd-sub">
                <span class="dot" :style="{ background: d.color }"></span>
                <span class="dd-subj-name">{{ d.name }}</span>
                <span class="dd-subj-min tnum">{{ fmtMinutes(d.min) }}</span>
              </div>
            </div>
            <div v-else class="dd-empty">
              {{ heatSub ? '这一天没有该科目的专注记录' : '这一天没有专注记录' }}
            </div>

            <div v-if="selMistakes.length" class="dd-link" @click="router.push('/mistakes')">
              <NotebookPen :size="13" />当天收录 {{ selMistakes.length }} 道错题
            </div>
            <router-link v-if="dueTasks.length" to="/tasks" class="dd-link">
              <ListChecks :size="13" />当天截止 {{ dueTasks.length }} 项（{{
                dueTasks.filter((t) => t.done).length
              }}
              项已完成）
            </router-link>
            <router-link
              v-if="scheduledTasks.length"
              :to="{ path: '/tasks', query: { schedule: selected } }"
              class="dd-link"
            >
              <CalendarDays :size="13" />当天排期 {{ scheduledTasks.length }} 项
            </router-link>
          </div>
        </div>

        <!-- 科目占比 -->
        <div v-if="breakdown.length" class="card">
          <div class="card-title">各科投入占比</div>
          <div v-for="b in breakdown" :key="b.subjectId" class="subj-row">
            <div class="subj-head">
              <span class="subj-name" :style="{ color: b.color }">
                <SubjectIcon :name="subjects.byId[b.subjectId]?.icon" :size="14" />
                {{ b.name }}
              </span>
              <span class="subj-val tnum">{{ fmtMinutes(b.min) }} · {{ b.pct }}%</span>
            </div>
            <div class="subj-track">
              <div class="subj-fill" :style="{ width: b.pct + '%', background: b.color }"></div>
            </div>
          </div>
        </div>

        <!-- 学习类型 -->
        <div v-if="actStats.length" class="card">
          <div class="card-title">学习类型（别只听课，多做题）</div>
          <div class="type-track">
            <div
              v-for="a in actStats"
              :key="a.name"
              class="type-seg"
              :style="{ width: a.pct + '%', background: a.color }"
              :title="`${a.name} ${a.pct}%`"
            ></div>
          </div>
          <div class="type-legend">
            <span v-for="a in actStats" :key="a.name" class="tl-item">
              <i class="tl-dot" :style="{ background: a.color }"></i>{{ a.name }} {{ a.pct }}%
            </span>
          </div>
        </div>

        <!-- 12 周趋势 -->
        <div id="stats-trend" class="card">
          <div class="card-title">
            近 12 周投入
            <select v-model="trendSub" class="trend-select" aria-label="趋势科目">
              <option value="">全部科目</option>
              <option v-for="s in subjects.active" :key="s.id" :value="s.id">{{ s.name }}</option>
            </select>
          </div>
          <StatsTrend :weeks="trend" />
        </div>
      </template>

      <!-- 统计口径说明书：本页每个数字的定义都在这里 -->
      <details id="stats-glossary" class="card stats-glossary">
        <summary class="glossary-summary">统计口径说明</summary>
        <dl>
          <div v-for="[term, def] in glossaryEntries" :key="term" class="glossary-row">
            <dt>{{ term }}</dt>
            <dd>{{ def }}</dd>
          </div>
        </dl>
      </details>
    </div>
  </div>
</template>

<style scoped>
@media (max-width: 959px) {
  .mobile-section-nav {
    position: sticky;
    top: 0;
    z-index: 20;
    display: flex;
    gap: 6px;
    margin: 0 -4px 10px;
    padding: 8px 4px;
    overflow-x: auto;
    background: rgba(247, 249, 252, 0.92);
    backdrop-filter: blur(12px);
    scrollbar-width: none;
  }
  .mobile-section-nav::-webkit-scrollbar {
    display: none;
  }
  .mobile-section-nav a {
    flex: 0 0 auto;
    height: 32px;
    padding: 0 13px;
    border-radius: 999px;
    display: inline-flex;
    align-items: center;
    background: #fff;
    border: 1px solid var(--line);
    color: var(--sub);
    font-size: 13px;
    font-weight: 700;
    text-decoration: none;
  }
  .stats-layout [id] {
    scroll-margin-top: 72px;
  }
  .stats-layout {
    display: flex;
    flex-direction: column;
  }
  .stats-layout > .card,
  .stats-layout > .stats-glossary {
    order: 6;
  }
  .stats-layout > .invalid-sessions-note {
    order: 0;
  }
  .stats-layout > .overview {
    order: 1;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .stats-layout > .ov-note {
    order: 1;
    margin-top: 0;
  }
  .stats-layout > .goal-card {
    order: 2;
  }
  .stats-layout > .triad {
    order: 3;
  }
  .stats-layout > .heatmap-card {
    order: 4;
  }
  .stats-layout > .content-summary,
  .stats-layout > .empty-block {
    order: 5;
  }
  .overview {
    padding: 12px 6px;
    gap: 2px;
  }
  .ov-ic {
    width: 30px;
    height: 30px;
    margin-bottom: 5px;
  }
  .ov-num {
    font-size: 15px;
  }
  .ov-label {
    font-size: 11px;
  }
  .ov-note {
    font-size: 11px;
    line-height: 1.55;
  }
  .goal-card {
    padding: 13px 14px;
    margin-top: 10px;
    border-radius: 16px;
  }
  .goal-num {
    font-size: 22px;
  }
  .goal-ring {
    width: 52px;
    height: 52px;
  }
  .ring-inner {
    width: 40px;
    height: 40px;
    font-size: 13px;
  }
  .goal-note {
    font-size: 11px;
    line-height: 1.55;
  }
  .triad {
    gap: 8px;
    margin-top: 10px;
  }
  .tri-card {
    padding: 10px 4px;
    border-radius: 14px;
  }
  .tri-ic {
    margin-bottom: 4px;
  }
  .tri-num {
    font-size: 15px;
  }
  .tri-cap {
    font-size: 11px;
  }
  .heatmap-card {
    padding: 14px;
  }
  .day-detail {
    margin-top: 12px;
    padding-top: 12px;
  }
}
.mobile-section-nav {
  display: none;
}
.content-summary {
  padding: 18px;
}
.content-summary-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  cursor: pointer;
  list-style: none;
}
.content-summary-head::-webkit-details-marker {
  display: none;
}
.content-summary-head .card-title {
  margin: 0;
}
.summary-chevron {
  color: var(--primary);
  transition: transform 0.2s ease;
}
.content-summary[open] .summary-chevron {
  transform: rotate(180deg);
}
.content-summary.empty .content-chart {
  display: none;
}
@media (max-width: 959px) {
  .content-summary {
    padding: 15px 16px;
  }
  .content-summary:not([open]) {
    padding-bottom: 15px;
  }
}
.date-field {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 12px;
  color: var(--primary);
}
.date-field .input {
  flex: 1;
  min-width: 0;
  margin-top: 0;
  height: 44px;
}
.date-today {
  flex-shrink: 0;
  height: 40px;
  padding: 0 12px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: rgba(79, 70, 229, 0.06);
  color: var(--primary);
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
}
.content-chart {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 20px;
  margin-top: 18px;
}
.content-pie-wrap {
  position: relative;
  width: 144px;
  height: 144px;
  flex-shrink: 0;
}
.content-pie {
  width: 100%;
  height: 100%;
  display: block;
  transform: rotate(-90deg);
}
.content-pie circle {
  fill: none;
  stroke-width: 13px;
}
.pie-track {
  stroke: var(--line);
}
.pie-slice.dimmed {
  opacity: 0.28;
}
@media (prefers-reduced-motion: no-preference) {
  .pie-slice {
    transition:
      stroke-dasharray 360ms var(--ease-out),
      stroke-dashoffset 360ms var(--ease-out),
      opacity 150ms ease;
    animation: show-slice 400ms var(--ease-out) backwards;
  }
  .daily-focus-track i {
    animation: draw-bar 380ms var(--ease-out) both;
    transform-origin: left;
  }
}
@keyframes show-slice {
  from {
    stroke-dasharray: 0 100;
  }
}
@keyframes draw-bar {
  from {
    transform: scaleX(0);
  }
}
.content-pie-center {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  pointer-events: none;
  padding-inline: 25px;
  text-align: center;
}
.content-pie-center strong {
  font-size: 16px;
  font-weight: 800;
  color: var(--ink);
  letter-spacing: -0.3px;
}
.content-pie-center small {
  margin-top: 2px;
  font-size: 12px;
  color: var(--sub);
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.content-legend {
  flex: 1;
  min-width: 160px;
  display: grid;
  gap: 10px;
  font-size: 14px;
}
.legend-row {
  min-height: 44px;
  border: 1px solid var(--line);
  cursor: pointer;
  text-align: left;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 7px 10px;
  border-radius: 10px;
  background: #f8faff;
}
.legend-name {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
  overflow-wrap: anywhere;
  color: var(--ink);
  font-weight: 600;
}
.legend-name i {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}
.legend-row small {
  flex-shrink: 0;
  color: var(--sub);
  font-variant-numeric: tabular-nums;
}
.content-empty {
  margin: 0;
  color: var(--faint);
  font-size: 14px;
}
.empty-block {
  text-align: center;
  padding: 44px 20px;
}
.empty-ic {
  color: var(--faint);
  opacity: 0.5;
}
.empty-title {
  font-size: 16px;
  font-weight: 700;
  margin: 14px 0 6px;
}
.overview {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 6px;
  padding: 13px 8px;
}
.ov-item {
  text-align: center;
}
.ov-ic {
  width: 32px;
  height: 32px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 0 auto 7px;
}
.ov-ic.c1 {
  background: #e6f0fb;
  color: var(--primary);
}
.ov-ic.c2 {
  background: #fdece8;
  color: var(--tomato);
}
.ov-ic.c3 {
  background: #fff3df;
  color: var(--accent-deep);
}
.ov-ic.c4 {
  background: #eef0fe;
  color: var(--purple);
}
.ov-num {
  font-size: 14px;
  font-weight: 800;
  line-height: 1.3;
}
.ov-label {
  font-size: 12px;
  color: var(--faint);
  margin-top: 2px;
}

.goal-card {
  background: linear-gradient(135deg, #eef5fb, #e3edf7);
  border-radius: 18px;
  padding: 14px 16px;
  margin-top: 12px;
  align-self: stretch;
}
.goal-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.goal-label {
  font-size: 14px;
  color: var(--sub);
}
.goal-num {
  font-size: 24px;
  font-weight: 800;
  color: var(--primary-deep);
  margin-top: 1px;
}
.goal-unit {
  font-size: 14px;
  font-weight: 600;
  color: var(--faint);
}
.goal-ring {
  width: 56px;
  height: 56px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
}
.ring-inner {
  width: 44px;
  height: 44px;
  border-radius: 50%;
  background: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 14px;
  font-weight: 800;
  color: var(--primary-deep);
}
.goal-bar {
  height: 6px;
  border-radius: 999px;
  background: #d7e3ef;
  margin-top: 10px;
  overflow: hidden;
}
.goal-fill {
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, var(--primary), var(--primary-deep));
  transition: width 0.5s ease;
}
.ov-note,
.goal-note {
  margin: 8px 2px 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--faint);
}
.stats-glossary {
  margin-top: 12px;
}
.glossary-summary {
  font-size: 14px;
  font-weight: 700;
  cursor: pointer;
}
.glossary-row {
  margin-top: 10px;
  font-size: 14px;
  line-height: 1.7;
}
.glossary-row dt {
  font-weight: 700;
}
.glossary-row dd {
  margin: 2px 0 0;
  color: var(--sub);
}

.triad {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
  margin-top: 12px;
  align-self: stretch;
}
.tri-card {
  background: #fff;
  border-radius: 16px;
  padding: 12px 6px;
  text-align: center;
  box-shadow: var(--shadow-soft);
  color: inherit;
  text-decoration: none;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
}
a.tri-card {
  cursor: pointer;
}
a.tri-card:hover {
  background: var(--glass);
}
.daily-focus-list {
  display: grid;
  gap: 8px;
  list-style: none;
  margin: 12px 0 0;
  padding: 0;
}
.daily-focus-list li {
  display: grid;
  grid-template-columns: 5em minmax(0, 1fr) 6.5em;
  align-items: center;
  gap: 8px;
  font-size: 12px;
}
.daily-focus-list strong {
  text-align: right;
}
.daily-focus-track {
  height: 7px;
  overflow: hidden;
  border-radius: 8px;
  background: var(--line);
}
.daily-focus-track i {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--primary);
}
.tri-ic {
  margin: 0 auto 6px;
}
.tri-ic.t1 {
  color: var(--primary);
}
.tri-ic.t2 {
  color: var(--green);
}
.tri-ic.t3 {
  color: var(--tomato);
}
.tri-num {
  font-size: 16px;
  font-weight: 800;
}
.tri-cap {
  font-size: 12px;
  color: var(--faint);
  margin-top: 2px;
}

.heat-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}
.seg {
  display: inline-flex;
  background: #eef2f7;
  border-radius: 10px;
  padding: 3px;
}
.seg button {
  border: none;
  background: none;
  font-size: 14px;
  font-weight: 600;
  color: var(--sub);
  padding: 6px 14px;
  border-radius: 8px;
  cursor: pointer;
}
.seg button.on {
  background: #fff;
  color: var(--primary-deep);
  box-shadow: 0 2px 6px rgba(22, 41, 77, 0.1);
}
.export-btns {
  display: flex;
  gap: 7px;
}
.exp {
  border: 1px solid var(--line);
  background: #fff;
  color: var(--sub);
  font-size: 14px;
  font-weight: 600;
  padding: 6px 10px;
  border-radius: 9px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  cursor: pointer;
}
.filter-row {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-bottom: 8px;
}
.fpill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  border: 1.5px solid var(--line);
  background: #fff;
  color: var(--sub);
  font-size: 14px;
  font-weight: 600;
  padding: 6px 11px;
  border-radius: 999px;
  white-space: nowrap;
  cursor: pointer;
}
.fpill.on {
  color: #fff;
  border-color: transparent;
  background: var(--primary);
}
.heat-shot {
  background: #fff;
}
.shot-title {
  font-size: 14px;
  font-weight: 800;
  margin-bottom: 8px;
}
.heat-nav {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 16px;
  margin-bottom: 8px;
}
.heat-nav button {
  border: 1px solid var(--line);
  background: #fff;
  border-radius: 8px;
  width: 28px;
  height: 28px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  color: var(--sub);
}
.heat-nav button:disabled {
  opacity: 0.35;
  cursor: default;
}
.heat-cur {
  font-size: 14px;
  font-weight: 700;
  min-width: 110px;
  text-align: center;
}
.shot-foot {
  text-align: center;
  font-size: 12px;
  color: var(--faint);
  margin-top: 10px;
  letter-spacing: 1px;
}

.day-detail {
  margin-top: 16px;
  padding-top: 14px;
  border-top: 1px dashed var(--line);
}
.dd-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
}
.dd-date {
  font-size: 14px;
  font-weight: 800;
}
.dd-sum {
  font-size: 14px;
  color: var(--primary);
  font-weight: 700;
}
.dd-subs {
  margin-top: 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.dd-sub {
  display: flex;
  align-items: center;
  gap: 8px;
}
.dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
}
.dd-subj-name {
  font-size: 14px;
  font-weight: 600;
  flex: 1;
}
.dd-subj-min {
  font-size: 14px;
  color: var(--sub);
}
.heat-date-select {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 8px;
  color: var(--sub);
  font-size: 13px;
}
.heat-date-select input {
  max-width: 100%;
  padding: 4px 8px;
  min-height: 44px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--card);
  color: var(--ink);
}
.dd-empty {
  font-size: 14px;
  color: var(--faint);
  margin-top: 8px;
}
.dd-link {
  margin-top: 10px;
  font-size: 14px;
  font-weight: 600;
  color: var(--primary);
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-right: 16px;
  cursor: pointer;
}
a.dd-link {
  min-height: 44px;
  text-decoration: none;
}
a.dd-link:hover,
a.dd-link:focus-visible {
  text-decoration: underline;
}

.card-title {
  font-size: 14px;
  font-weight: 700;
  margin-bottom: 14px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.trend-select {
  font-size: 14px;
  font-weight: 600;
  color: var(--sub);
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 4px 8px;
  background: #fff;
}
.subj-row {
  margin-bottom: 14px;
}
.subj-row:last-child {
  margin-bottom: 0;
}
.subj-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 6px;
}
.subj-name {
  font-size: 14px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.subj-val {
  font-size: 14px;
  color: var(--sub);
}
.subj-track {
  height: 8px;
  border-radius: 999px;
  background: var(--line);
  overflow: hidden;
}
.subj-fill {
  height: 100%;
  border-radius: 999px;
  transition: width 0.5s ease;
}
.type-track {
  display: flex;
  height: 14px;
  border-radius: 999px;
  overflow: hidden;
  background: var(--line);
}
.type-seg {
  height: 100%;
}
.type-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 10px;
}
.tl-item {
  font-size: 14px;
  color: var(--sub);
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.tl-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
}
</style>

<style scoped>
/* Unbound R2: local presentation only; existing data/store contracts remain authoritative. */
@keyframes ub-r2-rise {
  from {
    opacity: 0;
    transform: translateY(5px);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
@keyframes ub-r2-grow-x {
  from {
    transform: scaleX(0);
  }
  to {
    transform: scaleX(1);
  }
}
@keyframes ub-r2-grow-y {
  from {
    transform: scaleY(0);
  }
  to {
    transform: scaleY(1);
  }
}
@media (prefers-reduced-motion: reduce) {
  .unbound-r2 :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}
.unbound-r2 {
  --ub-panel: var(--card, #fff);
  --ub-stroke: var(--line, #e2e8f0);
  --ub-blue: var(--primary, #2866d2);
  --ub-muted: var(--sub, #64748b);
  min-width: 0;
}
.unbound-r2 :is(button, a, input, select, textarea, [tabindex]):focus-visible {
  outline: 2px solid var(--ub-blue);
  outline-offset: 3px;
}
.unbound-r2 .glass-card {
  background: var(--ub-panel);
  border: 1px solid var(--ub-stroke);
  border-radius: 18px;
  box-shadow: 0 4px 20px #243a5e08;
  backdrop-filter: none;
}
.unbound-r2 .page-head h1 {
  color: var(--ink);
  font-size: clamp(24px, 3vw, 32px);
  letter-spacing: -0.035em;
  font-weight: 650;
}
.unbound-r2 .page-head .sub {
  color: var(--ub-muted);
  line-height: 1.65;
}
.unbound-r2 .glass-card h2 {
  color: var(--ink);
  font-weight: 650;
}
.unbound-r2 .summary-row {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(132px, 1fr));
  gap: 10px;
}
.unbound-r2 .summary-item {
  min-width: 0;
  padding: 14px;
  border: 1px solid var(--ub-stroke);
  border-radius: 12px;
}
.unbound-r2 .summary-item strong {
  font-size: clamp(18px, 2.5vw, 26px);
  color: var(--ink);
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}
.unbound-r2 .summary-label,
.unbound-r2 .hint {
  color: var(--ub-muted);
}
.unbound-r2 .field :is(input, select, textarea),
.unbound-r2 .list-head select {
  background: var(--ub-panel);
  color: var(--ink);
  border-color: var(--ub-stroke);
  min-height: 44px;
}
.unbound-r2 :is(.btn-primary, .btn-ghost, .btn-danger) {
  min-height: 40px;
}
.unbound-r2 .btn-primary {
  background: var(--ub-blue);
}
.unbound-r2 .empty {
  padding: 30px 12px;
  color: var(--ub-muted);
}
@media (max-width: 520px) {
  .unbound-r2 .summary-row {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .unbound-r2 .summary-item {
    padding: 11px;
  }
  .unbound-r2 .glass-card {
    padding: 14px;
  }
  .unbound-r2 .field :is(input, textarea, select) {
    font-size: 16px;
  }
}
.unbound-r2 .tri-card {
  border: 1px solid var(--ub-stroke);
  border-radius: 15px;
  background: var(--ub-panel);
  min-width: 0;
}
.unbound-r2 .tri-num,
.unbound-r2 .ov-num {
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.035em;
}
.unbound-r2 .content-pie-wrap {
  isolation: isolate;
}
.unbound-r2 .content-pie {
  transition: opacity 0.24s;
}
.unbound-r2 .legend-row {
  padding: 6px 0;
  border-bottom: 1px solid var(--ub-stroke);
}
.unbound-r2 .goal-fill,
.unbound-r2 .subj-fill,
.unbound-r2 .daily-focus-track i {
  transform-origin: left;
  animation: ub-r2-grow-x 0.58s cubic-bezier(0.2, 0.8, 0.2, 1) both;
  transition: width 0.45s cubic-bezier(0.2, 0.8, 0.2, 1);
}
.unbound-r2 .bar {
  transform-origin: bottom;
  animation: ub-r2-grow-y 0.55s cubic-bezier(0.2, 0.8, 0.2, 1) both;
  transition: height 0.4s;
}
.unbound-r2 .pill,
.unbound-r2 .fpill {
  min-height: 36px;
  transition:
    background 0.18s,
    border-color 0.18s,
    color 0.18s;
}
.unbound-r2 .day-detail {
  border: 1px solid var(--ub-stroke);
  border-radius: 14px;
}
@media (min-width: 960px) {
  .unbound-r2 .triad {
    gap: 14px;
  }
  .unbound-r2 .card-title {
    font-size: 16px;
  }
  .unbound-r2 .mobile-section-nav {
    display: none;
  }
}
@media (max-width: 520px) {
  .unbound-r2 .triad {
    gap: 6px;
  }
  .unbound-r2 .tri-card {
    padding-inline: 7px;
  }
  .unbound-r2 .legend-row {
    gap: 6px;
  }
}
</style>

<style scoped>
.ub-trend-selection {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  margin: 10px 0 14px;
  padding: 10px 13px;
  border: 1px solid var(--line);
  border-radius: 10px;
  color: var(--sub);
}
.ub-trend-selection strong {
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}
.ub-trend-hit {
  cursor: pointer;
  border-radius: 6px;
}
.ub-trend-hit[aria-pressed='true'] .bar {
  outline: 2px solid var(--primary);
  outline-offset: 2px;
}
.ub-trend-hit:focus-visible {
  outline: 2px solid var(--primary);
  outline-offset: 3px;
}
</style>
