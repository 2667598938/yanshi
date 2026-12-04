<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import FocusTimer from '../components/FocusTimer.vue'
import Heatmap from '../components/Heatmap.vue'
import StatePanel from '../components/StatePanel.vue'
import { planApi } from '../api/plan'
import { ApiError } from '../api/http'
import { useFocusStore } from '../stores/focus'
import { usePlanStore } from '../stores/plan'
import { useSessionStore } from '../stores/session'

/**
 * 学习计划：考试目标、每日任务、完成证据与进度。
 *
 * 任务由用户显式创建——自动排期规则尚未冻结，页面不会伪造一份"系统生成"的计划。
 * 完成记录区分两种来源（审计 C5-R7 F05/F11）：计时器证据按精确整数秒写入，
 * 手工申报按用户填写的分钟数写入；两者都不做"向上取整"之类的夸大换算。
 */
const router = useRouter()
const session = useSessionStore()
const plan = usePlanStore()
const focus = useFocusStore()

const showGoalForm = ref(false)
const showTaskForm = ref(false)
const completingId = ref('')

const goalForm = ref({
  title: '',
  exam_name: '',
  exam_year: new Date().getFullYear() + 1,
  exam_date: '',
  target_score: null as number | null,
  weekly_hours: 20,
})

const taskForm = ref({
  goal_id: '',
  title: '',
  subject: '数学',
  due_date: new Date().toISOString().slice(0, 10),
  planned_minutes: 45,
})

const subjects = ['数学', '英语', '政治', '专业课']

const overview = computed(() => plan.overview)
const stats = computed(() => plan.overview?.stats ?? null)
const today = computed(() => plan.overview?.today ?? null)
const goals = computed(() => plan.overview?.goals ?? [])

const goalFormValid = computed(
  () =>
    goalForm.value.title.trim().length > 0 &&
    goalForm.value.exam_name.trim().length > 0 &&
    goalForm.value.exam_year >= 2000 &&
    goalForm.value.exam_year <= 2100 &&
    goalForm.value.weekly_hours >= 1 &&
    goalForm.value.weekly_hours <= 168 &&
    (!goalForm.value.exam_date ||
      Number(goalForm.value.exam_date.slice(0, 4)) === goalForm.value.exam_year),
)

const taskFormValid = computed(
  () =>
    taskForm.value.goal_id.length > 0 &&
    taskForm.value.title.trim().length > 0 &&
    taskForm.value.subject.trim().length > 0 &&
    !!taskForm.value.due_date &&
    taskForm.value.planned_minutes >= 5 &&
    taskForm.value.planned_minutes <= 480,
)

async function submitGoal() {
  if (!goalFormValid.value) return
  const created = await plan.createGoal({
    title: goalForm.value.title.trim(),
    exam_name: goalForm.value.exam_name.trim(),
    exam_year: goalForm.value.exam_year,
    exam_date: goalForm.value.exam_date || null,
    target_score: goalForm.value.target_score,
    weekly_hours: goalForm.value.weekly_hours,
  })
  if (created) {
    goalForm.value = { ...goalForm.value, title: '', exam_name: '', exam_date: '', target_score: null }
    showGoalForm.value = false
    taskForm.value.goal_id = created.goal_id
  }
}

async function submitTask() {
  if (!taskFormValid.value) return
  const created = await plan.createTask(taskForm.value.goal_id, {
    title: taskForm.value.title.trim(),
    subject: taskForm.value.subject.trim(),
    due_date: taskForm.value.due_date,
    planned_minutes: taskForm.value.planned_minutes,
  })
  if (created) {
    taskForm.value = { ...taskForm.value, title: '' }
    showTaskForm.value = false
  }
}

// ------------------------------------------------------------ completion

/** 手工申报的分钟数（用户显式声明，与计时证据分开）。 */
const spentInput = ref(0)
/** 完成框来源：'evidence' 使用计时器证据的精确秒数；'manual' 使用手工分钟。 */
const completeSource = ref<'evidence' | 'manual'>('manual')
/** 正在随完成框一起提交的证据段 id（避免提交期间被替换的段误消费）。 */
const consumingSegmentId = ref('')

const pendingEvidence = computed(() => focus.evidence)

const evidenceText = computed(() => {
  const e = pendingEvidence.value
  if (!e) return ''
  const minutes = Math.floor(e.seconds / 60)
  const seconds = e.seconds % 60
  return `${minutes} 分 ${seconds} 秒（${e.seconds} 秒）`
})

function startComplete(taskId: string, plannedMinutes: number) {
  completingId.value = taskId
  if (pendingEvidence.value) {
    completeSource.value = 'evidence'
    consumingSegmentId.value = pendingEvidence.value.segmentId
  } else {
    completeSource.value = 'manual'
    spentInput.value = plannedMinutes
  }
}

function useManualInput() {
  completeSource.value = 'manual'
}

function cancelComplete() {
  completingId.value = ''
  consumingSegmentId.value = ''
}

/**
 * 只在回执成功后消费证据并关闭输入框（F11）：失败保留草稿与证据，可直接重试；
 * 证据按 segmentId 恰好消费一次（F04）。
 */
async function confirmComplete(taskId: string) {
  let spentSeconds: number
  if (completeSource.value === 'evidence' && pendingEvidence.value) {
    if (pendingEvidence.value.segmentId !== consumingSegmentId.value) {
      plan.actionError = '计时证据已变化，请重新选择。'
      return
    }
    spentSeconds = pendingEvidence.value.seconds
  } else {
    const minutes = spentInput.value
    if (!Number.isFinite(minutes) || !Number.isInteger(minutes) || minutes < 0 || minutes > 1440) {
      plan.actionError = '请输入 0–1440 的整数分钟。'
      return
    }
    spentSeconds = minutes * 60
  }

  const done = await plan.completeTask(taskId, spentSeconds)
  if (done) {
    if (completeSource.value === 'evidence') {
      focus.consumeEvidence(consumingSegmentId.value)
    }
    completingId.value = ''
    consumingSegmentId.value = ''
  }
  // 失败：保留输入框与证据，plan.actionError 已由 store 展示。
}

function isToday(date: string): boolean {
  return date === (plan.overview?.server_date ?? new Date().toISOString().slice(0, 10))
}

/** 精确展示：不足 1 分钟显示秒，避免 3 秒被显示成「0 分钟」。 */
function formatDuration(totalSeconds: number): string {
  const minutes = Math.floor(totalSeconds / 60)
  const seconds = totalSeconds % 60
  if (minutes === 0) return `${seconds} 秒`
  if (seconds === 0) return `${minutes} 分钟`
  return `${minutes} 分 ${seconds} 秒`
}

onMounted(() => {
  if (!session.authenticated) {
    router.push({ name: 'auth', query: { next: '/plan' } })
    return
  }
  if (plan.loadState === 'idle' || plan.loadState === 'error') plan.refresh()
})
</script>

<template>
  <div class="page">
    <header class="page-header">
      <div>
        <p class="eyebrow">学习计划</p>
        <h1 class="page-title">目标、任务与进度</h1>
      </div>
      <div class="header-actions">
        <button class="btn btn-ghost" type="button" @click="showGoalForm = !showGoalForm">
          {{ showGoalForm ? '收起' : '新建目标' }}
        </button>
        <button
          class="btn btn-primary"
          type="button"
          :disabled="goals.length === 0"
          @click="showTaskForm = !showTaskForm"
        >
          {{ showTaskForm ? '收起' : '添加任务' }}
        </button>
      </div>
    </header>

    <StatePanel
      v-if="plan.loadState === 'loading' || plan.loadState === 'idle'"
      state="loading"
      title="正在读取学习计划…"
    />
    <StatePanel
      v-else-if="plan.loadState === 'error'"
      state="error"
      :message="plan.errorMessage"
      @retry="plan.refresh()"
    />

    <template v-else>
      <!-- Goal form -->
      <section v-if="showGoalForm" class="card">
        <h2>新建考试目标</h2>
        <form class="form form-grid" @submit.prevent="submitGoal">
          <label class="field">
            <span class="field-label">目标名称</span>
            <input v-model="goalForm.title" class="input" placeholder="例如：2027 考研上岸" required />
          </label>
          <label class="field">
            <span class="field-label">考试名称</span>
            <input v-model="goalForm.exam_name" class="input" placeholder="全国硕士研究生招生考试" required />
          </label>
          <label class="field">
            <span class="field-label">考试年份</span>
            <input v-model.number="goalForm.exam_year" class="input" type="number" min="2000" max="2100" required />
          </label>
          <label class="field">
            <span class="field-label">考试日期（可选）</span>
            <input v-model="goalForm.exam_date" class="input" type="date" />
          </label>
          <label class="field">
            <span class="field-label">目标分数（可选）</span>
            <input v-model.number="goalForm.target_score" class="input" type="number" min="0" max="1000" />
          </label>
          <label class="field">
            <span class="field-label">每周投入（小时）</span>
            <input v-model.number="goalForm.weekly_hours" class="input" type="number" min="1" max="168" required />
          </label>
          <div class="form-actions">
            <button
              class="btn btn-primary"
              type="submit"
              :disabled="!goalFormValid || plan.pendingAction === 'createGoal'"
            >
              {{ plan.pendingAction === 'createGoal' ? '正在创建…' : '创建目标' }}
            </button>
          </div>
        </form>
      </section>

      <!-- Task form -->
      <section v-if="showTaskForm" class="card">
        <h2>添加每日任务</h2>
        <form class="form form-grid" @submit.prevent="submitTask">
          <label class="field">
            <span class="field-label">所属目标</span>
            <select v-model="taskForm.goal_id" class="input" required>
              <option v-for="goal in goals" :key="goal.goal_id" :value="goal.goal_id">
                {{ goal.title }}
              </option>
            </select>
          </label>
          <label class="field">
            <span class="field-label">任务内容</span>
            <input v-model="taskForm.title" class="input" placeholder="例如：高数 · 特征值专题" required />
          </label>
          <label class="field">
            <span class="field-label">科目</span>
            <select v-model="taskForm.subject" class="input">
              <option v-for="subject in subjects" :key="subject" :value="subject">{{ subject }}</option>
            </select>
          </label>
          <label class="field">
            <span class="field-label">日期</span>
            <input v-model="taskForm.due_date" class="input" type="date" required />
          </label>
          <label class="field">
            <span class="field-label">计划分钟</span>
            <input v-model.number="taskForm.planned_minutes" class="input" type="number" min="5" max="480" required />
          </label>
          <div class="form-actions">
            <button
              class="btn btn-primary"
              type="submit"
              :disabled="!taskFormValid || plan.pendingAction === 'createTask'"
            >
              {{ plan.pendingAction === 'createTask' ? '正在添加…' : '添加任务' }}
            </button>
          </div>
        </form>
      </section>

      <StatePanel
        v-if="plan.actionError"
        state="error"
        :message="plan.actionError"
        @retry="plan.actionError = ''"
      />

      <!-- First-run empty state -->
      <StatePanel
        v-if="plan.loadState === 'empty'"
        state="empty"
        title="还没有考试目标"
        message="点右上角「新建目标」，填入考试与年份，学习计划会从这里开始。"
      />

      <template v-if="plan.loadState === 'ready' && stats && today">
        <!-- Goals -->
        <section class="card">
          <h2>目标</h2>
          <ul class="goal-list">
            <li v-for="goal in goals" :key="goal.goal_id" class="goal-row">
              <div class="goal-main">
                <p class="goal-title">{{ goal.title }}</p>
                <p class="goal-meta">
                  {{ goal.exam_name }} · {{ goal.exam_year }} 年
                  <template v-if="goal.exam_date"> · {{ goal.exam_date }}</template>
                  <template v-if="goal.target_score"> · 目标 {{ goal.target_score }} 分</template>
                </p>
              </div>
              <div class="goal-progress">
                <p class="goal-count">{{ goal.completed_task_count }}/{{ goal.task_count }}</p>
                <p class="goal-label">
                  {{ goal.days_to_exam === null ? '日期未定' : `距考试 ${goal.days_to_exam} 天` }}
                </p>
              </div>
            </li>
          </ul>
        </section>

        <!-- Stats -->
        <section class="stat-row">
          <article class="stat-card">
            <p class="stat-value">{{ today.tasks.length }}</p>
            <p class="stat-label">今日任务</p>
          </article>
          <article class="stat-card">
            <p class="stat-value">{{ stats.streak_days }}</p>
            <p class="stat-label">连续天数</p>
          </article>
          <article class="stat-card">
            <p class="stat-value">{{ stats.completed_tasks }}/{{ stats.total_tasks }}</p>
            <p class="stat-label">累计完成</p>
          </article>
          <article class="stat-card">
            <p class="stat-value">{{ stats.total_minutes }}</p>
            <p class="stat-label">专注分钟</p>
          </article>
        </section>

        <!-- Today's tasks -->
        <section class="card">
          <div class="card-head">
            <h2>今日任务 · {{ today.date }}</h2>
            <p class="muted">{{ today.completed_minutes }} / {{ today.planned_minutes }} 分钟</p>
          </div>

          <StatePanel
            v-if="today.tasks.length === 0"
            state="empty"
            title="今天还没有任务"
            message="添加一条任务，完成后记录真实专注时长。"
          />
          <ul v-else class="task-list">
            <li v-for="task in today.tasks" :key="task.task_id" class="task-row">
              <div class="task-main">
                <p class="task-title">{{ task.title }}</p>
                <p class="task-meta">
                  {{ task.subject }} · 计划 {{ task.planned_minutes }} 分钟
                  <template v-if="task.state === 'DONE'"> · 实际 {{ formatDuration(task.spent_seconds) }}</template>
                </p>
              </div>
              <span class="task-state" :class="task.state === 'DONE' ? 'done' : 'todo'">
                {{ task.state === 'DONE' ? '已完成' : '待完成' }}
              </span>
              <div v-if="completingId === task.task_id" class="complete-box">
                <template v-if="pendingEvidence && completeSource === 'evidence'">
                  <span class="evidence-chip">
                    计时证据：{{ evidenceText }}（按秒写入，不取整）
                  </span>
                  <button class="btn btn-primary btn-sm" type="button" :disabled="plan.pendingAction === 'completeTask'" @click="confirmComplete(task.task_id)">
                    使用证据记录
                  </button>
                  <button class="btn btn-ghost btn-sm" type="button" @click="useManualInput">改为手填</button>
                </template>
                <template v-else>
                  <label class="sr-only" :for="`spent-${task.task_id}`">实际专注分钟（手工申报）</label>
                  <input
                    :id="`spent-${task.task_id}`"
                    v-model.number="spentInput"
                    class="input complete-input"
                    type="number"
                    min="0"
                    max="1440"
                    step="1"
                  />
                  <span class="muted">分钟（手工申报）</span>
                  <button class="btn btn-primary btn-sm" type="button" :disabled="plan.pendingAction === 'completeTask'" @click="confirmComplete(task.task_id)">
                    保存记录
                  </button>
                </template>
                <button class="btn btn-ghost btn-sm" type="button" @click="cancelComplete">取消</button>
              </div>
              <button
                v-else-if="task.state === 'TODO'"
                class="btn btn-ghost btn-sm"
                type="button"
                @click="startComplete(task.task_id, task.planned_minutes)"
              >
                记录完成
              </button>
            </li>
          </ul>
        </section>

        <!-- Focus timer (PLAN-05) -->
        <section class="card">
          <h2>专注计时</h2>
          <FocusTimer />
          <p v-if="pendingEvidence" class="note">
            有一段 {{ evidenceText }} 的计时证据待使用：点任务上的「记录完成」会优先采用这段精确秒数。
          </p>
        </section>

        <!-- Heatmap -->
        <section class="card">
          <h2>最近 28 天</h2>
          <Heatmap :cells="plan.overview?.heatmap ?? []" />
        </section>
      </template>
    </template>
  </div>
</template>
