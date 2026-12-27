<script setup>
import { ref, computed, reactive, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  ChevronLeft,
  Plus,
  Check,
  Trash2,
  Pencil,
  AlertTriangle,
  Play,
  ListChecks,
} from 'lucide-vue-next'
import { taskDay } from '../utils/weeklyPlan'
import SubjectIcon from '../components/SubjectIcon.vue'
import TaskSeriesEdit from '../components/TaskSeriesEdit.vue'
import TaskSeries from '../components/TaskSeries.vue'
import TaskWeekPlanner from '../components/TaskWeekPlanner.vue'
import { useTasksStore } from '../stores/tasks'
import { useSubjectsStore } from '../stores/subjects'
import { useClockStore } from '../../../shared/stores/clock'
import { useTimerStore } from '../stores/timer'
import { PHASES, PHASE_MAP } from '../data/subjects'
import { todayKey, mdWeekLabel, isDayKey } from '../../../shared/utils/date'
import { useToast } from '../../../shared/composables/useToast'

defineProps({ guest: Boolean })

const router = useRouter()
const tasks = useTasksStore()
const subjects = useSubjectsStore()
const clock = useClockStore()
const timer = useTimerStore()
const taskEffort = computed(() => timer.taskSeconds || {})
const { toast } = useToast()
const changingCompletion = reactive(new Set())

const saving = ref(false)
const repeating = ref(false)
const editScope = ref('single')
const original = ref(null)
const editingRange = computed(() => original.value && editScope.value !== 'single')
const scheduleDate = computed(() => {
  const day = router.currentRoute?.value?.query?.schedule
  return isDayKey(day) ? day : ''
})
const schedulePeriod = computed(() => {
  const requested = router.currentRoute?.value?.query?.period
  return scheduleDate.value && ['day', 'month'].includes(requested) ? requested : 'week'
})
const view = ref('list')
watch(scheduleDate, (date) => (view.value = date ? 'calendar' : 'list'), { immediate: true })
const sheet = ref(false)
const editor = ref(null)
const titleInput = ref(null)
let calendarEditTrigger
const editingId = ref(null)
const fTitle = ref('')
const fSubject = ref('')
const fPhase = ref('custom')
const fCriteria = ref('')
const fDue = ref(todayKey())
const fScheduledDay = ref('')
const confirmedLateSchedule = ref(false)
const fEstimated = ref(0)
const editedTask = computed(() => tasks.list.find((task) => task.id === editingId.value))
const scheduleAfterDeadline = computed(() =>
  Boolean(fDue.value && fScheduledDay.value > fDue.value),
)
watch([fScheduledDay, fDue], () => (confirmedLateSchedule.value = false))
watch(
  sheet,
  (open) => {
    if (view.value !== 'calendar') return
    if (open) {
      calendarEditTrigger = document.activeElement
      editor.value.showModal()
      titleInput.value?.focus()
    } else {
      calendarEditTrigger?.focus()
      calendarEditTrigger = null
    }
  },
  { flush: 'post' },
)

const today = computed(() => clock.today)
const overdue = computed(() => tasks.open.filter((t) => taskDay(t) && taskDay(t) < today.value))
const todayTasks = computed(() => tasks.open.filter((t) => taskDay(t) === today.value))
const future = computed(() =>
  tasks.open
    .filter((t) => !taskDay(t) || taskDay(t) > today.value)
    .sort((a, b) => (taskDay(a) || '9999').localeCompare(taskDay(b) || '9999')),
)
const doneList = computed(() =>
  tasks.list
    .filter((t) => t.done)
    .sort((a, b) => (b.doneAt || 0) - (a.doneAt || 0))
    .slice(0, 30),
)

const todayTotal = computed(() => tasks.todayAll.length)
const todayCompleted = computed(() => tasks.todayAll.filter((t) => t.done).length)
const todayRate = computed(() =>
  todayTotal.value ? Math.round((todayCompleted.value / todayTotal.value) * 100) : null,
)

const dueLabel = computed(() => {
  if (!fDue.value) return ''
  try {
    return mdWeekLabel(fDue.value)
  } catch {
    return ''
  }
})
function stepEstimated(delta) {
  fEstimated.value = Math.max(0, Math.min(1440, (Number(fEstimated.value) || 0) + delta))
}

function subjOf(id) {
  return subjects.byId[id] || subjects.byId.other
}
function dateLabel(key) {
  if (!key) return '未设截止日期'
  if (key === today.value) return '今天'
  return mdWeekLabel(key)
}

function openAdd(scheduledDay = '') {
  repeating.value = false
  original.value = null
  editingId.value = null
  fTitle.value = ''
  fSubject.value = subjects.active[0]?.id || 'other'
  fPhase.value = 'custom'
  fCriteria.value = ''
  fScheduledDay.value = scheduledDay
  fDue.value = scheduledDay ? '' : today.value
  fEstimated.value = 0
  sheet.value = true
}
function openEdit(t) {
  repeating.value = false
  editScope.value = 'single'
  original.value = t.recurringSeries ? { ...t } : null
  editingId.value = t.id
  fTitle.value = t.title
  fSubject.value = t.subjectId
  fPhase.value = t.phase
  fCriteria.value = t.acceptCriteria || ''
  fScheduledDay.value = ''
  fDue.value = t.dueDate ?? ''
  fEstimated.value = t.estimatedMin || 0
  sheet.value = true
}
async function focusTask(task, calendarDay, calendarPeriod) {
  if (calendarDay) {
    const current = router.currentRoute.value
    await router.replace({
      query: {
        ...current.query,
        schedule: calendarDay,
        period: calendarPeriod === 'week' ? undefined : calendarPeriod,
      },
    })
  }
  router.push({
    path: '/focus',
    query: { taskId: task.id, subjectId: task.subjectId },
  })
}
async function save() {
  if (saving.value || (scheduleAfterDeadline.value && !confirmedLateSchedule.value)) return
  if (!fTitle.value.trim()) {
    toast('请填写任务标题')
    return
  }
  const payload = {
    title: fTitle.value,
    subjectId: fSubject.value,
    phase: fPhase.value,
    acceptCriteria: fCriteria.value,
    dueDate: fDue.value,
    estimatedMin: Math.max(0, Math.min(1440, Math.trunc(Number(fEstimated.value) || 0))),
  }
  saving.value = true
  try {
    if (editingId.value) {
      await tasks.update(editingId.value, payload)
      toast('已更新任务')
    } else {
      await tasks.add(
        fScheduledDay.value ? { ...payload, scheduledDay: fScheduledDay.value } : payload,
      )
      toast('已添加任务')
    }
    sheet.value = false
  } catch (e) {
    toast(e.message || '任务保存失败，请重试')
  } finally {
    saving.value = false
  }
}
async function toggleTask(task) {
  if (changingCompletion.has(task.id)) return
  changingCompletion.add(task.id)
  const wasDone = task.done
  try {
    await tasks.toggle(task.id)
    toast(wasDone ? '已重开任务' : '已完成任务')
  } catch {
    toast(wasDone ? '任务重开失败，请重试' : '任务完成失败，请重试')
  } finally {
    changingCompletion.delete(task.id)
  }
}
async function remove(id) {
  try {
    await tasks.remove(id)
    toast('已删除任务')
  } catch {
    toast('任务删除失败，请重试')
  }
}
</script>

<template>
  <div class="nav">
    <router-link v-if="guest" to="/login" class="btn btn-outline">登录</router-link>
    <button v-else class="back-btn" aria-label="返回" @click="router.back()">
      <ChevronLeft :size="20" />
    </button>
    <div>
      <div class="nav-title">{{ guest ? '游客任务' : '任务计划' }}</div>
      <div v-if="guest" class="nav-sub">任务保存在此浏览器。登录后仍保留在游客空间。</div>
    </div>
    <div v-if="!sheet" class="task-view-switch" role="group" aria-label="任务视图">
      <button type="button" :aria-pressed="view === 'list'" @click="view = 'list'">列表</button>
      <button type="button" :aria-pressed="view === 'calendar'" @click="view = 'calendar'">
        排期日历
      </button>
    </div>
  </div>

  <div class="task-workspace unbound-r2" :class="{ 'calendar-workspace': view === 'calendar' }">
    <TaskWeekPlanner
      v-if="view === 'calendar'"
      :today="today"
      :selected-date="scheduleDate"
      :selected-period="schedulePeriod"
      :changing-completion="changingCompletion"
      :allow-focus="!guest"
      @add="openAdd"
      @edit="openEdit"
      @focus="focusTask"
      @toggle="toggleTask"
    />
    <div v-else class="page">
      <!-- 今日完成率 -->
      <div class="rate-card" :class="{ unscheduled: !todayTotal }">
        <div class="rate-l">
          <div class="rate-num tnum" :class="{ 'is-empty': todayRate === null }">
            {{ todayRate === null ? '暂无' : todayRate + '%' }}
          </div>
          <div class="rate-cap">{{ todayTotal ? '今日计划完成率' : '今天还没安排任务' }}</div>
          <small v-if="todayTotal || tasks.doneCountBetween(today, today)">
            今天实际完成 {{ tasks.doneCountBetween(today, today) }} 项（含补做）
          </small>
        </div>
        <div class="rate-r">
          <div>今天 {{ todayCompleted }}/{{ todayTotal }} 项</div>
          <div v-if="todayRate !== null" class="ub-task-meter" role="progressbar" aria-label="今日计划完成率" aria-valuemin="0" aria-valuemax="100" :aria-valuenow="todayRate"><span :style="{ width: Math.max(0, Math.min(100, todayRate)) + '%' }"></span></div>
          <div v-if="overdue.length" class="overdue">
            <AlertTriangle :size="13" /> {{ overdue.length }} 项已逾期
          </div>
        </div>
      </div>

      <button class="btn btn-primary task-add mt12" @click="openAdd()">
        <Plus :size="18" />新建任务
      </button>

      <router-link v-if="!guest" to="/plan" class="btn btn-outline task-plan mt12">
        <ListChecks :size="18" />分科周计划
      </router-link>

      <!-- 逾期 -->
      <template v-if="overdue.length">
        <div class="section-title">已逾期</div>
        <div class="card">
          <div v-for="t in overdue" :key="t.id" class="task-row">
            <button class="check" :aria-label="`完成任务：${t.title}`" @click="toggleTask(t)">
              <Check :size="15" :stroke-width="3" />
            </button>
            <div class="task-body" role="button" tabindex="0" :aria-label="`编辑任务：${t.title}`" @keydown.enter.self.prevent="openEdit(t)" @keydown.space.self.prevent="openEdit(t)" @click="openEdit(t)">
              <div class="task-title danger">{{ t.title }}</div>
              <div class="task-crit">
                已投入 {{ Math.round((taskEffort[t.id] || 0) / 60) }} 分钟 · 预估
                {{ t.estimatedMin || 0 }} 分钟
              </div>
              <div v-if="t.acceptCriteria" class="task-crit">{{ t.acceptCriteria }}</div>
              <div v-if="t.scheduledDay && t.dueDate" class="task-crit" :class="{ danger: t.scheduledDay > t.dueDate }">
                截止 {{ dateLabel(t.dueDate) }}{{ t.scheduledDay > t.dueDate ? ' · 排期晚于截止日' : '' }}
              </div>
              <div class="task-meta">
                <span class="meta-subj" :style="{ color: subjOf(t.subjectId)?.color }">
                  <SubjectIcon :name="subjOf(t.subjectId)?.icon" :size="12" />
                  {{ subjOf(t.subjectId)?.name }}
                </span>
                <span
                  class="phase-tag"
                  :style="{
                    background: (PHASE_MAP[t.phase]?.color || '#999') + '1a',
                    color: PHASE_MAP[t.phase]?.color,
                  }"
                >
                  {{ PHASE_MAP[t.phase]?.name }}
                </span>
                <span class="due overdue-text">{{ dateLabel(taskDay(t)) }}</span>
              </div>
            </div>
            <button class="del" :aria-label="`删除任务：${t.title}`" @click="remove(t.id)">
              <Trash2 :size="15" />
            </button>
            <button
              v-if="!guest"
              class="edit"
              title="为此任务专注"
              :aria-label="`为此任务专注：${t.title}`"
              @click="focusTask(t)"
            >
              <Play :size="15" />
            </button>
            <button class="edit" :aria-label="`编辑任务：${t.title}`" @click="openEdit(t)">
              <Pencil :size="15" />
            </button>
          </div>
        </div>
      </template>

      <!-- 今日 -->
      <div class="section-title">今天</div>
      <div class="card">
        <div v-if="!todayTasks.length" class="empty">
          {{ todayTotal ? '今天的计划已完成' : '按科目写下要做的事和完成标准。' }}
        </div>
        <div v-for="t in todayTasks" :key="t.id" class="task-row">
          <button class="check" :aria-label="`完成任务：${t.title}`" @click="toggleTask(t)">
            <Check :size="15" :stroke-width="3" />
          </button>
          <div class="task-body" role="button" tabindex="0" :aria-label="`编辑任务：${t.title}`" @keydown.enter.self.prevent="openEdit(t)" @keydown.space.self.prevent="openEdit(t)" @click="openEdit(t)">
            <div class="task-title">{{ t.title }}</div>
            <div class="task-crit">
              已投入 {{ Math.round((taskEffort[t.id] || 0) / 60) }} 分钟 · 预估
              {{ t.estimatedMin || 0 }} 分钟
            </div>
            <div v-if="t.acceptCriteria" class="task-crit">{{ t.acceptCriteria }}</div>
            <div v-if="t.scheduledDay && t.dueDate" class="task-crit" :class="{ danger: t.scheduledDay > t.dueDate }">
                截止 {{ dateLabel(t.dueDate) }}{{ t.scheduledDay > t.dueDate ? ' · 排期晚于截止日' : '' }}
              </div>
              <div class="task-meta">
              <span class="meta-subj" :style="{ color: subjOf(t.subjectId)?.color }">
                <SubjectIcon :name="subjOf(t.subjectId)?.icon" :size="12" />
                {{ subjOf(t.subjectId)?.name }}
              </span>
              <span
                class="phase-tag"
                :style="{
                  background: (PHASE_MAP[t.phase]?.color || '#999') + '1a',
                  color: PHASE_MAP[t.phase]?.color,
                }"
              >
                {{ PHASE_MAP[t.phase]?.name }}
              </span>
            </div>
          </div>
          <button
            v-if="!guest"
            class="edit"
            title="为此任务专注"
            :aria-label="`为此任务专注：${t.title}`"
            @click="focusTask(t)"
          >
            <Play :size="15" />
          </button>
          <button class="edit" :aria-label="`编辑任务：${t.title}`" @click="openEdit(t)">
            <Pencil :size="15" />
          </button>
        </div>
      </div>

      <!-- 未来 -->
      <template v-if="future.length">
        <div class="section-title">其他待办</div>
        <div class="card">
          <div v-for="t in future" :key="t.id" class="task-row">
            <button class="check" :aria-label="`完成任务：${t.title}`" @click="toggleTask(t)">
              <Check :size="15" :stroke-width="3" />
            </button>
            <div class="task-body" role="button" tabindex="0" :aria-label="`编辑任务：${t.title}`" @keydown.enter.self.prevent="openEdit(t)" @keydown.space.self.prevent="openEdit(t)" @click="openEdit(t)">
              <div class="task-title">{{ t.title }}</div>
              <div class="task-crit">
                已投入 {{ Math.round((taskEffort[t.id] || 0) / 60) }} 分钟 · 预估
                {{ t.estimatedMin || 0 }} 分钟
              </div>
              <div v-if="t.acceptCriteria" class="task-crit">{{ t.acceptCriteria }}</div>
              <div v-if="t.scheduledDay && t.dueDate" class="task-crit" :class="{ danger: t.scheduledDay > t.dueDate }">
                截止 {{ dateLabel(t.dueDate) }}{{ t.scheduledDay > t.dueDate ? ' · 排期晚于截止日' : '' }}
              </div>
              <div class="task-meta">
                <span class="meta-subj" :style="{ color: subjOf(t.subjectId)?.color }">
                  <SubjectIcon :name="subjOf(t.subjectId)?.icon" :size="12" />
                  {{ subjOf(t.subjectId)?.name }}
                </span>
                <span
                  class="phase-tag"
                  :style="{
                    background: (PHASE_MAP[t.phase]?.color || '#999') + '1a',
                    color: PHASE_MAP[t.phase]?.color,
                  }"
                >
                  {{ PHASE_MAP[t.phase]?.name }}
                </span>
                <span class="due">{{ dateLabel(taskDay(t)) }}</span>
              </div>
            </div>
            <button
              v-if="!guest"
              class="edit"
              title="为此任务专注"
              :aria-label="`为此任务专注：${t.title}`"
              @click="focusTask(t)"
            >
              <Play :size="15" />
            </button>
            <button class="edit" :aria-label="`编辑任务：${t.title}`" @click="openEdit(t)">
              <Pencil :size="15" />
            </button>
          </div>
        </div>
      </template>

      <!-- 已完成 -->
      <template v-if="doneList.length">
        <div class="section-title">已完成</div>
        <div class="card">
          <div v-for="t in doneList" :key="t.id" class="task-row done">
            <button class="check on" :aria-label="`重开任务：${t.title}`" @click="toggleTask(t)">
              <Check :size="15" :stroke-width="3" />
            </button>
            <div class="task-body">
              <div class="task-title">{{ t.title }}</div>
              <div class="task-crit">
                累计投入 {{ Math.round((taskEffort[t.id] || 0) / 60) }} 分钟
              </div>
            </div>
            <button class="del" :aria-label="`删除任务：${t.title}`" @click="remove(t.id)">
              <Trash2 :size="15" />
            </button>
          </div>
        </div>
      </template>
    </div>

    <!-- 新建/编辑 -->
    <component
      v-if="sheet"
      :is="view === 'calendar' ? 'dialog' : 'div'"
      ref="editor"
      :class="view === 'calendar' ? 'calendar-editor' : 'mask task-editor-mask'"
      :aria-labelledby="view === 'calendar' ? 'task-editor-title' : undefined"
      @click.self="!saving && (sheet = false)"
      @cancel.prevent="!saving && (sheet = false)"
    >
      <div class="sheet">
        <div id="task-editor-title" class="sheet-title">
          {{ editingId ? '编辑任务' : '新建任务' }}
        </div>
        <p
          v-if="editedTask?.originalScheduledDay || editedTask?.scheduledDay"
          class="task-schedule-summary"
        >
          <span v-if="editedTask.recurringSeries">重复任务 · 版本 {{ editedTask.recurringSeries.version }} · </span>
          排期 {{ editedTask.scheduledDay ? mdWeekLabel(editedTask.scheduledDay) : '待排' }}
          <span v-if="editedTask.originalScheduledDay">
            · 原定 {{ mdWeekLabel(editedTask.originalScheduledDay) }}
          </span>
        </p>
        <p v-else-if="fScheduledDay" class="task-schedule-summary">
          排期 {{ mdWeekLabel(fScheduledDay) }}
        </p>

        <label v-if="original && !guest" class="form-field">
          <span class="f-label">编辑范围</span>
          <select v-model="editScope" class="input" :disabled="saving">
            <option value="single">仅本次</option>
            <option value="following">本次及此后</option>
            <option value="all_unstarted">全部未开始任务</option>
            <option value="roll">续排下一批</option>
          </select>
        </label>
        <template v-if="editScope !== 'roll'">
        <div class="f-label">任务标题</div>
        <input
          ref="titleInput"
          v-model="fTitle"
          class="input"
          placeholder="如：高数极限章节习题做完"
          maxlength="200"
        />

        <div class="f-label">所属科目</div>
        <div class="pill-row">
          <button
            v-for="s in subjects.active"
            :key="s.id"
            type="button"
            class="pill"
            :class="{ active: fSubject === s.id }"
            :style="fSubject === s.id ? { background: s.color } : {}"
            @click="fSubject = s.id"
          >
            <span class="dot" :style="{ background: fSubject === s.id ? '#fff' : s.color }"></span
            >{{ s.name }}
          </button>
        </div>

        <div class="f-label">考研阶段</div>
        <div class="pill-row">
          <button
            v-for="p in PHASES"
            :key="p.id"
            class="pill"
            :class="{ active: fPhase === p.id }"
            :style="fPhase === p.id ? { background: p.color } : {}"
            @click="fPhase = p.id"
          >
            {{ p.name }}
          </button>
        </div>

        <div class="f-label">验收标准（做完的标准是什么）</div>
        <textarea
          v-model="fCriteria"
          class="criteria-input"
          rows="2"
          placeholder="如：极限章节课后习题全做完、错题能独立讲清"
        ></textarea>

        <label v-if="!guest && !editingId" class="repeat-toggle">
          <input v-model="repeating" type="checkbox" :disabled="saving" />创建重复任务
        </label>
        <div class="form-grid">
          <label v-if="!repeating && !editingRange" class="form-field">
            <span class="f-label">截止日期</span>
            <input v-model="fDue" type="date" class="input" />
            <span v-if="dueLabel" class="date-hint">{{ dueLabel }}</span>
          </label>
          <div class="form-field">
            <span class="f-label">预计用时</span>
            <div class="stepper">
              <button type="button" aria-label="预计用时减 15 分钟" @click="stepEstimated(-15)">
                −</button
              ><span class="tnum">{{ fEstimated || 0 }} 分钟</span
              ><button type="button" aria-label="预计用时加 15 分钟" @click="stepEstimated(15)">
                ＋
              </button>
            </div>
            <span class="field-hint">0 表示未设置</span>
          </div>
        </div>

        <label v-if="!repeating && scheduleAfterDeadline" class="schedule-warning">
          <input v-model="confirmedLateSchedule" type="checkbox" />
          排期晚于截止日，仍按所选日期排期
        </label>
        </template>
        <TaskSeries
          v-if="repeating && !guest && !editingId"
          :initial-day="fScheduledDay"
          :task="{
            title: fTitle,
            subjectId: fSubject,
            phase: fPhase,
            acceptCriteria: fCriteria,
            estimatedMin: fEstimated,
          }"
          @busy="saving = $event"
          @saved="sheet = false"
        />
        <TaskSeriesEdit
          v-else-if="editingRange && !guest"
          :key="original.id + editScope"
          :anchor="original"
          :scope="editScope"
          :task="{ title: fTitle, subjectId: fSubject, phase: fPhase, acceptCriteria: fCriteria, estimatedMin: fEstimated }"
          @busy="saving = $event"
          @saved="sheet = false"
        />
        <button
          v-else
          class="btn btn-primary btn-block mt16"
          :disabled="saving || (scheduleAfterDeadline && !confirmedLateSchedule)"
          @click="save"
        >
          <Check :size="18" />保存
        </button>
        <button class="btn btn-ghost btn-block mt8" :disabled="saving" @click="sheet = false">
          取消
        </button>
      </div>
    </component>
    <aside v-if="!sheet && view === 'list'" class="workspace-placeholder">
      <ListChecks :size="32" />
      <h3>今日安排</h3>
      <p>
        已排期的任务按执行日显示，其他任务按截止日显示。调整排期会保留原截止日。
      </p>
      <div class="ws-kpis">
        <div>
          <b>{{ todayTotal }}</b><span>今日任务</span>
        </div>
        <div>
          <b>{{ todayCompleted }}</b><span>今日完成</span>
        </div>
        <div>
          <b>{{ overdue.length }}</b><span>逾期</span>
        </div>
      </div>
    </aside>
  </div>
</template>

<style scoped>
.task-workspace.calendar-workspace {
  display: block;
  padding: 0;
}
.calendar-editor {
  width: min(520px, calc(100% - 28px));
  margin: auto;
  padding: 0;
  border: 0;
  border-radius: 18px;
  background: transparent;
  color: inherit;
}
.calendar-editor::backdrop {
  background: rgba(15, 23, 42, 0.45);
}
@media (prefers-color-scheme: dark) {
  .calendar-editor {
    --bg: #141f34;
    --card: #1d2b44;
    --ink: #eff3ff;
    --sub: #bcc9e1;
    --faint: #a5b3d1;
    --line: #39486a;
    --primary: #b5c1ff;
    --primary-deep: #c2cbff;
    color: var(--ink);
    color-scheme: dark;
  }
  .calendar-editor .sheet {
    background: var(--bg);
  }
  .calendar-editor :is(.input, .criteria-input, .pill:not(.active), .stepper button, .btn-ghost) {
    color: var(--ink);
    background: var(--card);
    border-color: var(--line);
  }
}
.task-view-switch {
  display: flex;
  flex: none;
  gap: 2px;
  margin-left: auto;
  padding: 3px;
  border: 1px solid var(--line);
  border-radius: 11px;
}
.task-view-switch button {
  min-height: 40px;
  padding: 0 7px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--sub);
  font-size: 13px;
}
.task-view-switch button[aria-pressed='true'] {
  background: color-mix(in srgb, var(--primary) 14%, transparent);
  color: var(--primary);
}
.task-schedule-summary {
  margin: 0 0 10px;
  color: var(--sub);
  font-size: 13px;
}
.schedule-warning {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin-top: 10px;
  color: var(--primary-deep);
  font-size: 13px;
}
.form-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 12px;
}
.ws-kpis {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
  width: 100%;
  margin-top: 18px;
}
.ws-kpis div {
  padding: 10px 8px;
  border-radius: 12px;
  background: #f7f9fd;
  text-align: center;
}
.ws-kpis b {
  display: block;
  font-size: 17px;
  color: var(--ink);
}
.ws-kpis span {
  display: block;
  margin-top: 2px;
  font-size: 11px;
  color: var(--faint);
}
.form-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 4px;
}
.form-field .f-label {
  margin: 0;
}
@media (max-width: 520px) {
  .form-grid {
    grid-template-columns: 1fr;
    gap: 8px;
  }
}
.back-btn {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  border: 1px solid var(--line);
  background: #fff;
  color: var(--ink);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
}
.rate-card {
  background: linear-gradient(135deg, var(--night2), var(--night));
  border-radius: 18px;
  padding: 18px 20px;
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.rate-num {
  font-size: 32px;
  font-weight: 800;
  line-height: 1;
}
.rate-num.is-empty {
  font-size: 22px;
  font-weight: 700;
}
.rate-cap {
  font-size: 14px;
  opacity: 0.75;
  margin-top: 5px;
}
.rate-r {
  font-size: 14px;
  text-align: right;
  opacity: 0.9;
}
.overdue {
  margin-top: 6px;
  color: #ffb4ab;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 14px;
}

.task-row {
  display: flex;
  align-items: flex-start;
  gap: 11px;
  padding: 11px 0;
}
.task-row + .task-row {
  border-top: 1px solid var(--line);
}
.check {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  border: 2px solid var(--faint);
  background: #fff;
  color: transparent;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
  margin-top: 1px;
}
.check.on {
  background: var(--green);
  border-color: var(--green);
  color: #fff;
}
.task-body {
  flex: 1;
  min-width: 0;
  cursor: pointer;
}
.task-title {
  font-size: 14px;
  font-weight: 600;
  line-height: 1.4;
}
.task-title.danger {
  color: var(--red);
}
.task-crit {
  font-size: 14px;
  color: var(--sub);
  margin-top: 3px;
  line-height: 1.5;
}
.task-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 6px;
}
.meta-subj {
  font-size: 14px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  gap: 3px;
}
.phase-tag {
  font-size: 12px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
}
.due {
  font-size: 14px;
  color: var(--faint);
}
.due.overdue-text {
  color: var(--red);
  font-weight: 600;
}
.edit,
.del {
  border: none;
  background: none;
  color: var(--faint);
  width: 30px;
  height: 30px;
  border-radius: 9px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.del {
  color: #d98b8b;
}
.task-row.done .task-title {
  color: var(--faint);
  text-decoration: line-through;
}

.f-label {
  font-size: 14px;
  font-weight: 700;
  margin: 14px 0 8px;
}
.criteria-input {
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
.criteria-input:focus {
  border-color: var(--primary);
}
.mask {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.45);
  display: flex;
  align-items: flex-end;
  justify-content: center;
  z-index: 150;
}
.sheet {
  width: 100%;
  max-width: 520px;
  background: #fff;
  border-radius: 22px 22px 0 0;
  padding: 22px 18px calc(22px + env(safe-area-inset-bottom));
  max-height: 86vh;
  overflow-y: auto;
}
.repeat-toggle {
  display: flex;
  gap: 8px;
  align-items: center;
  min-height: 44px;
  font-size: 14px;
}
.sheet-title {
  font-size: 16px;
  font-weight: 800;
  text-align: center;
  margin-bottom: 4px;
}
.pill-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.date-hint {
  display: block;
  font-size: 13px;
  color: var(--primary);
  margin-top: 6px;
}
.field-hint {
  display: block;
  font-size: 12px;
  color: var(--faint);
  margin-top: 6px;
}
.stepper {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1.5px solid var(--line);
  border-radius: 12px;
  padding: 4px;
  background: #fff;
}
.stepper button {
  width: 34px;
  height: 34px;
  border: none;
  border-radius: 9px;
  background: #f1f4fa;
  color: var(--primary);
  font-size: 17px;
  font-weight: 700;
  cursor: pointer;
}
.stepper span {
  min-width: 76px;
  text-align: center;
  font-size: 14px;
  font-weight: 700;
}
</style>

<style scoped>
/* Unbound R2: local presentation only; existing data/store contracts remain authoritative. */
@keyframes ub-r2-rise { from { opacity:0; transform:translateY(5px); } to { opacity:1; transform:none; } }
@keyframes ub-r2-grow-x { from { transform:scaleX(0); } to { transform:scaleX(1); } }
@keyframes ub-r2-grow-y { from { transform:scaleY(0); } to { transform:scaleY(1); } }
@media(prefers-reduced-motion:reduce) {
  .unbound-r2 :where(*, *::before, *::after) { animation:none!important; transition:none!important; }
}
.unbound-r2 { --ub-panel:var(--card,#fff); --ub-stroke:var(--line,#e2e8f0); --ub-blue:var(--primary,#2866d2); --ub-muted:var(--sub,#64748b); min-width:0; }
.unbound-r2 :is(button,a,input,select,textarea,[tabindex]):focus-visible { outline:2px solid var(--ub-blue); outline-offset:3px; }
.unbound-r2 .glass-card { background:var(--ub-panel); border:1px solid var(--ub-stroke); border-radius:18px; box-shadow:0 4px 20px #243a5e08; backdrop-filter:none; }
.unbound-r2 .page-head h1 { color:var(--ink); font-size:clamp(24px,3vw,32px); letter-spacing:-.035em; font-weight:650; }
.unbound-r2 .page-head .sub { color:var(--ub-muted); line-height:1.65; }
.unbound-r2 .glass-card h2 { color:var(--ink); font-weight:650; }
.unbound-r2 .summary-row { display:grid; grid-template-columns:repeat(auto-fit,minmax(132px,1fr)); gap:10px; }
.unbound-r2 .summary-item { min-width:0; padding:14px; border:1px solid var(--ub-stroke); border-radius:12px; }
.unbound-r2 .summary-item strong { font-size:clamp(18px,2.5vw,26px); color:var(--ink); font-variant-numeric:tabular-nums; overflow-wrap:anywhere; }
.unbound-r2 .summary-label,.unbound-r2 .hint { color:var(--ub-muted); }
.unbound-r2 .field :is(input,select,textarea),.unbound-r2 .list-head select { background:var(--ub-panel); color:var(--ink); border-color:var(--ub-stroke); min-height:44px; }
.unbound-r2 :is(.btn-primary,.btn-ghost,.btn-danger) { min-height:40px; }
.unbound-r2 .btn-primary { background:var(--ub-blue); }
.unbound-r2 .empty { padding:30px 12px; color:var(--ub-muted); }
@media(max-width:520px) { .unbound-r2 .summary-row {grid-template-columns:repeat(2,minmax(0,1fr));} .unbound-r2 .summary-item{padding:11px;} .unbound-r2 .glass-card{padding:14px;} .unbound-r2 .field :is(input,textarea,select){font-size:16px;} }
.unbound-r2 .rate-card {background:var(--ub-panel);color:var(--ink);border:1px solid var(--ub-stroke);box-shadow:0 5px 22px #243a5e08;gap:16px;}
.unbound-r2 .rate-num {color:var(--ub-blue);font-size:clamp(28px,4vw,42px);font-weight:650;letter-spacing:-.04em;}
.unbound-r2 .rate-cap,.unbound-r2 .rate-l small {color:var(--ub-muted);opacity:1;}
.unbound-r2 .rate-r {min-width:95px;}
.unbound-r2 .overdue {color:#c94e5d;}
.ub-task-meter {width:100%;height:7px;background:var(--ub-stroke);border-radius:999px;overflow:hidden;margin-bottom:9px;}
.ub-task-meter span {display:block;height:100%;background:var(--ub-blue);border-radius:inherit;transform-origin:left;animation:ub-r2-grow-x .55s both;transition:width .45s;}
.unbound-r2 .task-row {padding:14px 2px;gap:9px;}
.unbound-r2 .task-body {min-width:0;cursor:pointer;border-radius:7px;}
.unbound-r2 .task-title {overflow-wrap:anywhere;}
.unbound-r2 :is(.edit,.del,.check) {min-width:44px;min-height:44px;transition:background .18s,transform .18s;}
.unbound-r2 :is(.edit,.del,.check):active {transform:scale(.94);}
@media(max-width:520px){.unbound-r2 .task-row{flex-wrap:wrap;}.unbound-r2 .task-body{flex:1 1 calc(100% - 54px);}.unbound-r2 .task-row .edit,.unbound-r2 .task-row .del{margin-top:0;}.unbound-r2 .rate-card{padding:15px;}}
.unscheduled .rate-num {
  display: none;
}
.unscheduled .rate-l .rate-cap {
  font-size: 16px;
  color: var(--ink);
  font-weight: 650;
  margin-top: 0;
}
.task-workspace .task-row .check {
  position: relative;
  background: transparent;
  border: none;
  box-shadow: none;
  margin: -9px -6px 0 -8px;
  color: transparent;
}
.task-row .check::before {
  content: '';
  width: 22px;
  height: 22px;
  border: 2px solid #91a6bf;
  border-radius: 8px;
}
.task-row .check.on::before {
  background: #0a806b;
  border-color: #0a806b;
}
.task-row .check svg { position: absolute; }
.task-row .check.on svg { color: white; }
.task-workspace .task-row .edit {
  background: var(--bg);
  box-shadow: none;
  border-color: var(--line);
  color: var(--sub);
}
.task-workspace .task-row .edit[title] {
  color: #086455;
  background: #e7f5f1;
}
@media (max-width: 520px) {
  .task-workspace .task-row { column-gap: 6px; }
  .task-workspace .task-row .task-body { flex-basis: calc(100% - 40px); }
  .task-workspace .task-row button:nth-child(3) { margin-left: 36px; }
}
.task-add, .task-plan {
  width: calc(50% - 7px);
  vertical-align: middle;
  min-height: 48px;
  padding-inline: 5px;
}
.task-add:not(:has(+ .task-plan)) { width: 100%; }
.task-plan {
  margin-left: 10px;
  text-decoration: none;
}
.task-view-switch button {
  min-width: 44px;
  min-height: 44px;
}
</style>
