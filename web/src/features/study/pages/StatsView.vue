<script setup>
import { ref, computed } from 'vue'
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
import { useAppearanceStore } from '../../operations/stores/appearance'
import { useClockStore } from '../../../shared/stores/clock'
import { weakChapters } from '../utils/weeklyPlan'
import { activityBreakdown } from '../utils/activityBreakdown'
import { ACTIVITY_MAP } from '../data/subjects'
import { fmtMinutes, todayKey, addDaysKey, diffDayKeys, mdLabel } from '../../../shared/utils/date'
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
import { useToast } from '../../../shared/composables/useToast'
import { buildSessionsCsv } from '../../../shared/utils/csv'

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
// 饼图标题随当前周期动态显示：默认周期是“日”。
const periodLabel = computed(
  () => ({ day: '今日', week: '本周', month: '本月', year: '今年' })[contentPeriod.value] || '今日',
)
const contentDate = ref(today.value)
const contentStats = computed(() =>
  contentBreakdown(
    filterSessions(rows.value, periodBounds(contentPeriod.value, contentDate.value || today.value)),
  ),
)
const contentTotal = computed(() => contentStats.value.reduce((sum, row) => sum + row.sec, 0))
const totalLabel = computed(() => `${Math.round(contentTotal.value / 60)} 分钟`)
const selectedContent = ref('')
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
const priorities = computed(() => weakChapters(mistakes.list, clock.now).slice(0, 3))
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
const actStats = computed(() => activityBreakdown(rows.value))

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
  Math.round(invalidSessions.value.reduce((a, s) => a + (s.actualSec || 0) / 60, 0)),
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
        <div class="nav-title">学习统计</div>
        <div class="nav-sub">核对学习时间、任务进度与复习情况</div>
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
          <div class="tri-cap">本周任务完成率</div>
        </router-link>
        <router-link to="/mistakes" class="tri-card">
          <NotebookPen :size="17" class="tri-ic t3" />
          <div class="tri-num tnum">{{ masteredMistakes }} / {{ mistakes.list.length }}</div>
          <div class="tri-cap">完成周期 / 总数</div>
          <div v-if="weekMistakes" class="tri-cap">本周新增 {{ weekMistakes }} 道</div>
        </router-link>
      </div>
      <section v-if="priorities.length" class="card review-priorities">
        <h2 class="card-title">优先复习</h2>
        <div v-for="point in priorities" :key="point.key" class="review-point">
          <strong>{{ subjects.byId[point.subjectId]?.name || '未分类' }} · {{ point.name }}</strong>
          <span>{{ point.count }} 道未完成 · {{ point.due }} 道到期<span v-if="point.failed"> · {{ point.failed }} 道上次未记住</span></span>
        </div>
        <router-link to="/mistakes">去错题本 <ChevronRight :size="16" /></router-link>
      </section>
      <!-- 空态 -->
      <div v-if="isEmpty" class="card empty-block">
        <TimerIcon :size="40" :stroke-width="1.5" class="empty-ic" />
        <div class="empty-title">还没有专注记录</div>
        <div class="sub">完成一次专注后，这里会显示时长和科目分布。</div>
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
          连续天数按完成专注的日期计算。本周日均从周一算到今天。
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
          <div v-if="weekRate !== null" class="goal-bar" role="progressbar" aria-label="本周学习目标完成进度" aria-valuemin="0" aria-valuemax="100" :aria-valuenow="weekGoalFill">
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

<style scoped src="../styles/stats-view.css"></style>
