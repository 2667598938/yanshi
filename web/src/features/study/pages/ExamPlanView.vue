<script setup>
import { computed, ref, onMounted, onBeforeUnmount, watch } from 'vue'
import { ArrowRight, CalendarDays, GraduationCap } from 'lucide-vue-next'
import { useAuthStore } from '../../account/stores/auth'
import { useSchoolsStore } from '../../schools/stores/schools'
import { useClockStore } from '../../../shared/stores/clock'
import { mdWeekLabel } from '../../../shared/utils/date'
import { useExamCountdown } from '../composables/useExamCountdown'
import { useDailyGoalMinutes } from '../composables/useStudyGoal'
import { useLearningSettingsStore } from '../stores/learningSettings'
import { useSubjectsStore } from '../stores/subjects'
import { useMistakesStore } from '../stores/mistakes'
import { useTimerStore } from '../stores/timer'
import { useTasksStore } from '../stores/tasks'
import { loadPaperScores } from '../api/paperScores'
import { assessSubjects, taskSnapshot, validateExamPlan, weeklyPlan } from '../utils/weeklyPlan'
import { localAccountScope } from '../../../platform/db'

const auth = useAuthStore()
const schools = useSchoolsStore()
const subjects = useSubjectsStore()
const mistakes = useMistakesStore()
const settings = useLearningSettingsStore()
const tasks = useTasksStore()
const timer = useTimerStore()
const clock = useClockStore()
const goal = useDailyGoalMinutes()
const { days, examDate } = useExamCountdown()
const scope = localAccountScope()
const schoolKey = auth.user?.target_school || ''
const schoolName = computed(() => schools.nameFor(schoolKey))
const saved = settings.value.examPlan
const changedSchool = ref(saved && saved.schoolKey !== schoolKey)
const major = ref(saved?.major || '')
const budget = ref(
  saved ? settings.value.planningBudgetMin : settings.value.planningBudgetMin || goal.value || 0,
)
const rows = ref(
  subjects.active.map((s) => {
    const previous = saved?.subjects.find((row) => row.id === s.id)
    return {
      id: s.id,
      name: s.name,
      selected: !!previous,
      total: previous?.total ?? '',
      target: previous?.target ?? '',
    }
  }),
)
const selected = computed(() => rows.value.filter((s) => s.selected))
const paperStatus = ref('loading')
const papers = ref([])
const saving = ref(false)
const message = ref('')
const resultAt = ref('targets')
const error = ref('')
let active = true
onBeforeUnmount(() => {
  active = false
})
async function load() {
  paperStatus.value = 'loading'
  try {
    const history = await loadPaperScores(() => active && scope.isCurrent())
    if (!history) return
    papers.value = history
    paperStatus.value = 'ready'
  } catch {
    if (active && scope.isCurrent()) paperStatus.value = 'offline'
  }
}
onMounted(load)

function validate() {
  if (!scope.isCurrent() || schoolKey !== (auth.user?.target_school || ''))
    throw new Error('账号或院校已变化，请重新打开计划')
  if (!Number.isInteger(budget.value) || budget.value < 0 || budget.value > 1440)
    throw new Error('每天可用时间须为 0 至 1440 的整数分钟')
  if (
    selected.value.some(
      (row) => !subjects.active.some((s) => s.id === row.id && s.name === row.name),
    )
  )
    throw new Error('科目已变化，请重新打开计划')
  return validateExamPlan({ schoolKey, major: major.value, subjects: selected.value })
}
const analysis = computed(() => {
  try {
    return assessSubjects(
      validate().subjects,
      subjects.active,
      mistakes.list,
      papers.value,
      clock.now,
    )
  } catch {
    return []
  }
})
const targets = computed(() => analysis.value.reduce((sum, s) => sum + s.target, 0))
const preview = ref(null)
const chosen = computed(
  () => preview.value?.days.flatMap((d) => d.items.filter((t) => t.include)) || [],
)
const explanations = {
  existing_task: '当天已有同科任务',
  original_slot: '保留原排期，不重复添加',
  insufficient_time: '剩余时间不足 5 分钟',
  daily_limit: '当天已排满 3 项',
}
const coverage = computed(() => {
  if (!preview.value) return []
  return analysis.value.map(({ id, name }) => {
    const days = preview.value.days.map((day) => {
      const entry = day.coverage.find((row) => row.id === id)
      return { date: day.date, ...entry }
    })
    return {
      id, name, days,
      suggested: days.reduce((sum, row) => sum + row.minutes, 0),
      selected: chosen.value.filter((item) => item.subjectId === id)
        .reduce((sum, item) => sum + item.estimatedMin, 0),
    }
  })
})
const totalMinutes = computed(() => chosen.value.reduce((sum, t) => sum + t.estimatedMin, 0))
watch(
  [rows, major, budget, examDate, () => clock.today, papers, () => settings.value.focusMin, () => subjects.active.map((s) => [s.id, s.name])],
  () => {
    preview.value = null
    message.value = ''
    error.value = ''
  },
  { deep: true },
)

async function saveTargets() {
  if (saving.value) return
  saving.value = true
  message.value = error.value = ''
  try {
    resultAt.value = 'targets'
    const examPlan = validate()
    await settings.save({ examPlan, planningBudgetMin: budget.value })
    changedSchool.value = false
    message.value = '目标已保存。调整目标不会改变已排好的任务。'
  } catch (e) {
    error.value = e.message || '目标保存失败'
  } finally {
    saving.value = false
  }
}

function generate() {
  message.value = error.value = ''
  preview.value = null
  resultAt.value = 'schedule'
  try {
    const plan = validate()
    if (changedSchool.value) throw new Error('院校已更换，请核对科目和分数，保存目标后再预览')
    if (!plan.subjects.length) throw new Error('至少选择一门科目并填写目标分和满分')
    if (!budget.value) throw new Error('请先填写每天可用的学习时间')
    if (days.value !== null && days.value <= 0)
      throw new Error('已到考试日，请先在首页更新考试日期')
    const date = clock.today
    const minutesLeft = Math.max(
      0,
      Math.floor((Date.parse(date + 'T23:59:59.999+08:00') - clock.now) / 60000),
    )
    const schedule = weeklyPlan({
      today: date,
      examDate: examDate.value,
      budget: budget.value,
      block: settings.value.focusMin,
      todayMinutes: timer.todayMin,
      minutesLeft,
      subjects: analysis.value,
      tasks: tasks.list,
      seconds: timer.taskSeconds,
    })
    for (const day of schedule) for (const item of day.items) item.include = true
    preview.value = { date, days: schedule, snapshot: taskSnapshot(tasks.list, timer.sessions, date) }
  } catch (e) {
    error.value = e.message
  }
}
async function apply() {
  if (saving.value || !preview.value || !chosen.value.length) return
  saving.value = true
  message.value = error.value = ''
  try {
    validate()
    const { snapshot, date } = preview.value
    const entries = chosen.value.map(({ include, ...item }) => item)
    await tasks.addWeeklyPlan(entries, snapshot, date)
    preview.value = null
    message.value = '已添加 ' + entries.length + ' 项任务。可在排期日历逐项调整。'
  } catch (e) {
    error.value = e.message || '保存失败，请重试'
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="exam-plan">
    <header class="goal-head">
      <div>
        <span><GraduationCap :size="19" /> {{ schoolName || '暂未选择目标院校' }}</span>
        <h2>分科周计划</h2>
        <p>
          {{
            days === null
              ? '未设置考试日，先规划未来 7 天'
              : days > 0
                ? '距考试还有 ' + days + ' 天'
                : '已到考试日'
          }}
        </p>
      </div>
      <router-link to="/schools/manage">管理院校 <ArrowRight :size="16" /></router-link>
    </header>
    <div class="plan-grid">
      <section class="card">
        <h3>备考目标</h3>
        <p v-if="changedSchool" class="warn">
          院校已更换。下方保留上次目标，请对照新院校招生目录核对后保存。
        </p>
        <label class="control"
          >报考专业或方向
          <input v-model.trim="major" maxlength="80" placeholder="例如 085404 计算机技术" />
        </label>
        <label class="control"
          >每天可用时间（分钟）
          <input v-model.number="budget" type="number" min="0" max="1440" inputmode="numeric" />
        </label>
        <div class="between">
          <h3>初试科目</h3>
          <router-link to="/subjects">管理科目</router-link>
        </div>
        <p>选择报考科目，按招生目录填写满分。</p>
        <div class="choices" role="group" aria-label="选择初试科目">
          <label v-for="row in rows" :key="row.id" :class="{ selected: row.selected }">
            <input v-model="row.selected" type="checkbox" />{{ row.name }}
          </label>
        </div>
        <div v-if="selected.length" class="target-row row-labels">
          <span>科目</span><span>目标分</span><span>满分</span>
        </div>
        <div v-for="row in selected" :key="row.id" class="target-row">
          <strong>{{ row.name }}</strong>
          <input
            v-model.number="row.target"
            :aria-label="row.name + '目标分'"
            type="number"
            min="1"
            max="1000"
            inputmode="numeric"
          />
          <input
            v-model.number="row.total"
            :aria-label="row.name + '满分'"
            type="number"
            min="1"
            max="1000"
            inputmode="numeric"
          />
        </div>
        <p v-if="!rows.length">请先在科目管理中添加考试科目。</p>
        <div class="between total">
          <strong>{{ selected.length }} 门 · 目标总分 {{ analysis.length ? targets : '—' }}</strong>
          <button class="btn btn-outline" :disabled="saving" @click="saveTargets">保存目标</button>
        </div>
        <div
          v-if="resultAt === 'targets' && (error || message)"
          class="feedback"
          :role="error ? 'alert' : 'status'"
        >
          {{ error || message }}
        </div>
      </section>
      <div class="right">
        <section class="card">
          <div class="between">
            <h3>分科复盘</h3>
            <router-link to="/papers">记录真题</router-link>
          </div>
          <p v-if="paperStatus === 'loading'" role="status">正在核对真题成绩…</p>
          <p v-if="paperStatus === 'offline'">
            暂时无法获取成绩，可先用本机错题规划。<button class="btn btn-outline" @click="load">
              重试
            </button>
          </p>
          <p>按同科目、同满分的最近成绩对比。优先安排到期错题、上次没记住的题和差距大的科目。</p>
          <div v-for="s in analysis" :key="s.id" class="assessment">
            <strong>{{ s.name }}</strong>
            <span>{{
              s.latest
                ? s.latest.score +
                  ' / ' +
                  s.total +
                  ' 分 · ' +
                  (s.gap ? '距目标 ' + Number(s.gap.toFixed(2)) + ' 分' : '已达目标')
                : '暂无可比成绩'
            }}</span>
            <small
              >{{ s.due }} 道到期 · {{ s.failed }} 道需巩固{{
                s.topic ? ' · ' + s.topic : ''
              }}</small
            >
          </div>
        </section>
        <section class="card">
          <h3><CalendarDays :size="19" />未来 7 天</h3>
          <details>
            <summary>每天最多 3 项，每科最多 1 项</summary>
            <p>
              扣除今日专注和待办剩余用时。未估时的任务按
              {{ settings.value.focusMin }} 分钟预留。考试当天起不再安排。
            </p>
          </details>
          <button
            class="btn btn-primary btn-block"
            :disabled="saving || paperStatus === 'loading'"
            @click="generate"
          >
            {{ preview ? '重新预览' : '预览分科任务' }}
          </button>
          <template v-if="preview">
            <details v-for="row in coverage" :key="row.id" class="subject-coverage">
              <summary>{{ row.name }} · 建议 {{ row.suggested }} 分钟，已选 {{ row.selected }} 分钟</summary>
              <p v-for="day in row.days" :key="day.date">
                {{ mdWeekLabel(day.date) }} ·
                {{ day.minutes ? '建议 ' + day.minutes + ' 分钟' : explanations[day.reason] }}
              </p>
            </details>
            <article v-for="day in preview.days" :key="day.date">
              <div class="between">
                <strong>{{ mdWeekLabel(day.date) }}</strong><span>可用 {{ day.free }} 分钟</span>
              </div>
              <small class="plan-budget">
                <template v-if="day.date === preview.date">今日已投入 {{ day.spent }} 分钟 · </template>
                待办预留 {{ day.reserved }} 分钟
                <template v-if="day.unknown">（含 {{ day.unknown }} 项未估时任务）</template>
              </small>
              <label v-for="item in day.items" :key="item.subjectId" class="proposal">
                <input type="checkbox" v-model="item.include" :disabled="saving" />
                <span
                  >{{ item.title }} · {{ item.estimatedMin }} 分钟<small>{{
                    item.acceptCriteria
                  }}</small></span
                >
              </label>
              <small v-if="!day.items.length">时间不足或所选科目已有安排，保留原计划。</small>
            </article>
            <button
              class="btn btn-primary btn-block"
              :disabled="saving || !chosen.length"
              @click="apply"
            >
              添加选中 {{ chosen.length }} 项 · {{ totalMinutes }} 分钟
            </button>
          </template>
          <div
            v-if="resultAt === 'schedule' && (error || message)"
            class="feedback"
            :role="error ? 'alert' : 'status'"
          >
            {{ error || message }}
          </div>
          <router-link class="calendar-link" to="/tasks"
            >查看任务与排期 <ArrowRight :size="16"
          /></router-link>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.exam-plan {
  max-width: 1060px;
  margin: auto;
  padding: 16px 16px 64px;
  overflow-wrap: anywhere;
}
.goal-head,
.between {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.goal-head {
  padding: 22px;
  background: linear-gradient(115deg, #103a50, #13665f);
  color: white;
  border-radius: 20px;
  margin-bottom: 16px;
}
.goal-head span,
h3,
a,
label {
  display: flex;
  align-items: center;
  gap: 8px;
}
.goal-head h2 {
  font-size: 26px;
  margin: 10px 0;
  color: white;
}
.goal-head p {
  color: #d9f3f0;
  margin: 0;
}
.goal-head a {
  color: white;
  border: 1px solid #ffffff65;
  border-radius: 12px;
  padding: 0 12px;
}
.plan-grid,
.right {
  display: grid;
  gap: 16px;
  align-items: start;
  grid-template-columns: minmax(0, 1fr);
}
@media (min-width: 800px) {
  .plan-grid {
    grid-template-columns: minmax(0, 1fr) minmax(0, 1.2fr);
  }
}
.card {
  padding: clamp(14px, 2vw, 22px);
  min-width: 0;
}
h3 {
  font-size: 17px;
  margin: 0;
}
a,
label {
  min-height: 44px;
}
a {
  color: var(--primary);
  font-weight: 650;
  text-decoration: none;
}
p,
small,
.row-labels {
  font-size: 13px;
  line-height: 1.65;
  color: var(--sub);
}
.control {
  display: grid;
  gap: 4px;
  margin: 12px 0;
}
.target-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) repeat(2, minmax(60px, 21%));
  gap: 8px;
  align-items: center;
  padding: 5px 0;
}
.choices {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 10px 0 14px;
}
.choices label {
  min-width: 0;
  font-size: 14px;
  padding: 0 10px;
  border-radius: 10px;
  border: 1px solid var(--line);
  cursor: pointer;
}
.choices .selected {
  background: color-mix(in srgb, var(--primary) 6%, white);
  border-color: var(--primary);
  color: var(--primary);
}
.row-labels {
  padding-bottom: 0;
}
.target-row strong {
  font-size: 14px;
}
input:not([type='checkbox']) {
  display: block;
  min-width: 0;
  width: 100%;
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 8px;
  min-height: 44px;
  background: var(--card);
  color: var(--ink);
}
input:disabled {
  opacity: 0.6;
  background: var(--bg);
}
input[type='checkbox'] {
  width: 19px;
  height: 19px;
  flex: none;
  accent-color: var(--primary);
}
.total,
article,
.assessment {
  padding: 12px 0;
  border-top: 1px solid var(--line);
}
.assessment,
.proposal {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.proposal {
  flex-wrap: nowrap;
  padding: 6px 0;
  cursor: pointer;
}
small {
  display: block;
  width: 100%;
}
.calendar-link {
  justify-content: center;
  margin-top: 8px;
}
summary {
  padding: 12px 0;
  color: var(--sub);
  cursor: pointer;
}
.feedback {
  margin: 8px 0;
  background: #104d46;
  color: white;
  border-radius: 12px;
  padding: 12px 16px;
  z-index: 2;
}
.feedback[role='alert'] {
  background: #913529;
}
.warn {
  color: #994710;
}
</style>
