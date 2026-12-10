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
import SubjectIcon from '../components/SubjectIcon.vue'
import TaskWeekPlanner from '../components/TaskWeekPlanner.vue'
import { useTasksStore } from '../stores/tasks'
import { useSubjectsStore } from '../stores/subjects'
import { useClockStore } from '../stores/clock'
import { useTimerStore } from '../stores/timer'
import { PHASES, PHASE_MAP } from '../data/subjects'
import { todayKey, mdWeekLabel, isDayKey } from '../utils/date'
import { useToast } from '../composables/useToast'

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
const overdue = computed(() => tasks.open.filter((t) => t.dueDate && t.dueDate < today.value))
const todayTasks = computed(() => tasks.open.filter((t) => t.dueDate === today.value))
const future = computed(() =>
  tasks.open
    .filter((t) => !t.dueDate || t.dueDate > today.value)
    .sort((a, b) => (a.dueDate || '9999').localeCompare(b.dueDate || '9999')),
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
    query: { taskId: task.id, subjectId: task.subjectId, content: task.title.slice(0, 100) },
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
  <div class="ub-page ub-arrive tasks-page">
  <div class="ub-page-head">
    <router-link v-if="guest" to="/login" class="ub-btn ub-btn--secondary">登录</router-link>
    <button v-else class="ub-icon-btn" aria-label="返回" @click="router.back()">
      <ChevronLeft :size="20" />
    </button>
    <div>
      <div class="ub-title">{{ guest ? '游客任务' : '任务计划' }}</div>
      <div class="ub-subtitle">
        {{ guest ? '任务保存在此浏览器。登录后仍保留在游客空间。' : '用验收标准检验，不只看时长' }}
      </div>
    </div>
    <div v-if="!sheet" class="ub-segmented task-view-switch" role="group" aria-label="任务视图">
      <button type="button" :aria-pressed="view === 'list'" @click="view = 'list'">列表</button>
      <button type="button" :aria-pressed="view === 'calendar'" @click="view = 'calendar'">
        排期日历
      </button>
    </div>
  </div>

  <div class="task-workspace" :class="{ 'calendar-workspace': view === 'calendar' }">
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
    <div v-else class="page-main">
      <!-- 今日完成率 -->
      <div class="rate-card">
        <div class="rate-l">
          <div class="rate-num ub-num" :class="{ 'is-empty': todayRate === null }">
            {{ todayRate === null ? '暂无' : todayRate + '%' }}
          </div>
          <div class="rate-cap">今日计划完成率（按截止日）</div>
          <small
            >今天实际完成 {{ tasks.doneCountBetween(today, today) }} 项，包含补做的旧任务</small
          >
        </div>
        <div class="rate-r">
          <div>今天 {{ todayCompleted }}/{{ todayTotal }} 项</div>
          <div v-if="todayRate !== null" class="ub-progress task-meter" role="progressbar" aria-label="今日计划完成率" aria-valuemin="0" aria-valuemax="100" :aria-valuenow="todayRate"><span class="ub-progress__bar" :style="{ width: Math.max(0, Math.min(100, todayRate)) + '%' }"></span></div>
          <div v-if="overdue.length" class="overdue">
            <AlertTriangle :size="13" /> {{ overdue.length }} 项已逾期
          </div>
        </div>
      </div>

      <button class="ub-btn ub-btn--primary ub-btn--block mt12" @click="openAdd()">
        <Plus :size="18" />新建任务
      </button>

      <!-- 逾期 -->
      <template v-if="overdue.length">
        <div class="ub-section-title">已逾期</div>
        <div class="ub-card">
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
                <span class="due overdue-text">{{ dateLabel(t.dueDate) }}</span>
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
      <div class="ub-section-title">今天</div>
      <div class="ub-card">
        <div v-if="!todayTasks.length" class="ub-empty">今天没有任务，新建一个吧</div>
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
        <div class="ub-section-title">其他待办</div>
        <div class="ub-card">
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
                <span class="due">{{ dateLabel(t.dueDate) }}</span>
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
        <div class="ub-section-title">已完成</div>
        <div class="ub-card">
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
          排期 {{ editedTask.scheduledDay ? mdWeekLabel(editedTask.scheduledDay) : '待排' }}
          <span v-if="editedTask.originalScheduledDay">
            · 原定 {{ mdWeekLabel(editedTask.originalScheduledDay) }}
          </span>
        </p>
        <p v-else-if="fScheduledDay" class="task-schedule-summary">
          排期 {{ mdWeekLabel(fScheduledDay) }}
        </p>

        <div class="ub-label">任务标题</div>
        <input
          ref="titleInput"
          v-model="fTitle"
          class="ub-input"
          placeholder="如：高数极限章节习题做完"
          maxlength="200"
        />

        <div class="ub-label">所属科目</div>
        <div class="pill-row">
          <button
            v-for="s in subjects.active"
            :key="s.id"
            type="button"
            class="ub-pill"
            :class="{ 'is-active': fSubject === s.id }"
            :style="fSubject === s.id ? { background: s.color } : {}"
            @click="fSubject = s.id"
          >
            <span class="dot" :style="{ background: fSubject === s.id ? '#fff' : s.color }"></span
            >{{ s.name }}
          </button>
        </div>

        <div class="ub-label">考研阶段</div>
        <div class="pill-row">
          <button
            v-for="p in PHASES"
            :key="p.id"
            class="ub-pill"
            :class="{ 'is-active': fPhase === p.id }"
            :style="fPhase === p.id ? { background: p.color } : {}"
            @click="fPhase = p.id"
          >
            {{ p.name }}
          </button>
        </div>

        <div class="ub-label">验收标准（做完的标准是什么）</div>
        <textarea
          v-model="fCriteria"
          class="criteria-input ub-textarea"
          rows="2"
          placeholder="如：极限章节课后习题全做完、错题能独立讲清"
        ></textarea>

        <div class="form-grid">
          <label class="form-field">
            <span class="ub-label">截止日期</span>
            <input v-model="fDue" type="date" class="ub-input" />
            <span v-if="dueLabel" class="date-hint">{{ dueLabel }}</span>
          </label>
          <div class="form-field">
            <span class="ub-label">预计用时</span>
            <div class="stepper">
              <button type="button" aria-label="预计用时减 15 分钟" @click="stepEstimated(-15)">
                −</button
              ><span class="ub-num">{{ fEstimated || 0 }} 分钟</span
              ><button type="button" aria-label="预计用时加 15 分钟" @click="stepEstimated(15)">
                ＋
              </button>
            </div>
            <span class="ub-field-hint">0 表示未设置</span>
          </div>
        </div>

        <label v-if="scheduleAfterDeadline" class="schedule-warning">
          <input v-model="confirmedLateSchedule" type="checkbox" />
          排期晚于截止日，仍按所选日期排期
        </label>
        <button
          class="ub-btn ub-btn--primary ub-btn--block mt16"
          :disabled="saving || (scheduleAfterDeadline && !confirmedLateSchedule)"
          @click="save"
        >
          <Check :size="18" />保存
        </button>
        <button class="ub-btn ub-btn--ghost ub-btn--block mt8" :disabled="saving" @click="sheet = false">
          取消
        </button>
      </div>
    </component>
    <aside v-if="!sheet && view === 'list'" class="workspace-placeholder">
      <ListChecks :size="32" />
      <h3>把目标拆成今天能完成的事</h3>
      <p>
        从左侧列表选一个任务开始编辑，或点上方「新建任务」写清验收标准。右侧不会再重复一个入口。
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
    --bg: var(--ub-ink);
    --card: var(--ub-ink);
    --ink: var(--ub-surface);
    --sub: var(--ub-blue);
    --faint: var(--ub-faint);
    --line: var(--ub-ink);
    --primary: var(--ub-blue);
    --primary-deep: var(--ub-blue);
    color: var(--ub-ink);
    color-scheme: dark;
  }
  .calendar-editor .sheet {
    background: var(--ub-canvas);
  }
  .calendar-editor :is(.ub-input, .criteria-input, .ub-pill:not(.active), .stepper button, .ub-btn--ghost) {
    color: var(--ub-ink);
    background: var(--ub-surface);
    border-color: var(--ub-border);
  }
}
.task-view-switch {
  display: flex;
  flex: none;
  gap: 2px;
  margin-left: auto;
  padding: 3px;
  border: 1px solid var(--ub-border);
  border-radius: 11px;
}
.task-view-switch button {
  min-height: 40px;
  padding: 0 7px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--ub-sub);
  font-size: 13px;
}
.task-view-switch button[aria-pressed='true'] {
  background: color-mix(in srgb, var(--ub-blue) 14%, transparent);
  color: var(--ub-blue);
}
.task-schedule-summary {
  margin: 0 0 10px;
  color: var(--ub-sub);
  font-size: 13px;
}
.schedule-warning {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin-top: 10px;
  color: var(--ub-blue-deep);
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
  background: var(--ub-surface);
  text-align: center;
}
.ws-kpis b {
  display: block;
  font-size: 17px;
  color: var(--ub-ink);
}
.ws-kpis span {
  display: block;
  margin-top: 2px;
  font-size: 11px;
  color: var(--ub-faint);
}
.form-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 4px;
}
.form-field .ub-label {
  margin: 0;
}
@media (max-width: 520px) {
  .form-grid {
    grid-template-columns: 1fr;
    gap: 8px;
  }
}
.ub-icon-btn {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  border: 1px solid var(--ub-border);
  background: var(--ub-surface);
  color: var(--ub-ink);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
}
.rate-card {
  background: linear-gradient(135deg, var(--ub-blue), var(--ub-ink));
  border-radius: 18px;
  padding: 18px 20px;
  color: var(--ub-surface);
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
  color: var(--ub-danger);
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
  border-top: 1px solid var(--ub-border);
}
.check {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  border: 2px solid var(--ub-faint);
  background: var(--ub-surface);
  color: transparent;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
  margin-top: 1px;
}
.check.on {
  background: var(--ub-success);
  border-color: var(--ub-success);
  color: var(--ub-surface);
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
  color: var(--ub-danger);
}
.task-crit {
  font-size: 14px;
  color: var(--ub-sub);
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
  color: var(--ub-faint);
}
.due.overdue-text {
  color: var(--ub-danger);
  font-weight: 600;
}
.edit,
.del {
  border: none;
  background: none;
  color: var(--ub-faint);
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
  color: var(--ub-danger);
}
.task-row.done .task-title {
  color: var(--ub-faint);
  text-decoration: line-through;
}

.ub-label {
  font-size: 14px;
  font-weight: 700;
  margin: 14px 0 8px;
}
.criteria-input {
  width: 100%;
  border: 1.5px solid var(--ub-border);
  border-radius: 12px;
  padding: 11px 14px;
  font-size: 14px;
  font-family: inherit;
  resize: none;
  outline: none;
  background: var(--ub-surface);
}
.criteria-input:focus {
  border-color: var(--ub-blue);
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
  background: var(--ub-surface);
  border-radius: 22px 22px 0 0;
  padding: 22px 18px calc(22px + env(safe-area-inset-bottom));
  max-height: 86vh;
  overflow-y: auto;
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
  color: var(--ub-blue);
  margin-top: 6px;
}
.ub-field-hint {
  display: block;
  font-size: 12px;
  color: var(--ub-faint);
  margin-top: 6px;
}
.stepper {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1.5px solid var(--ub-border);
  border-radius: 12px;
  padding: 4px;
  background: var(--ub-surface);
}
.stepper button {
  width: 34px;
  height: 34px;
  border: none;
  border-radius: 9px;
  background: var(--ub-surface-soft);
  color: var(--ub-blue);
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
/* ===== Unbound 全站补齐（A 组学习类）：与批准页同一套令牌/共享类 =====
   页面骨架、标题层级、焦点、触控、弹层与减少动态在此收口；
   颜色一律 var(--ub-*)，深色随令牌切换，不写页面级深色色值。 */
.ub-page {
  min-height: calc(100dvh - var(--tabbar-h, 0px));
}
.ub-page-head {
  justify-content: flex-start;
  align-items: flex-start;
}
.ub-page-head > div {
  flex: 1;
  min-width: 0;
}
.ub-title {
  font-size: clamp(24px, 3vw, 32px);
}
.ub-page-head .ub-icon-btn {
  width: var(--ub-touch-min);
  height: var(--ub-touch-min);
  flex: none;
}
.ub-subtitle {
  margin-top: var(--ub-space-1);
  font-size: var(--ub-text-sm);
  line-height: var(--ub-leading-snug);
}
.ub-label {
  display: block;
  margin: var(--ub-space-4) 0 var(--ub-space-2);
}
.ub-field > .ub-label,
.ub-field > span {
  margin: 0;
}
:where(button, a, input, select, textarea, summary, [tabindex]):focus-visible {
  outline: 2px solid var(--ub-focus);
  outline-offset: 3px;
}
input[type='checkbox'],
input[type='radio'],
input[type='range'] {
  accent-color: var(--ub-blue);
}
.sheet {
  background: var(--ub-surface);
  color: var(--ub-ink);
  border: 1px solid var(--ub-border);
  box-shadow: var(--ub-shadow-raised);
}
.sheet-title {
  font-size: var(--ub-text-xl);
  font-weight: var(--ub-weight-heading);
  letter-spacing: var(--ub-tracking-tight);
  color: var(--ub-ink);
}
.mask {
  background: rgba(15, 23, 42, 0.42);
}
@media (prefers-reduced-motion: reduce) {
  :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}

.task-workspace > .page-main {
  min-width: 0;
}
.task-view-switch {
  margin-left: auto;
  flex: none;
}
.task-meter {
  margin-bottom: var(--ub-space-2);
}
.rate-card {
  background: var(--ub-surface);
  border: 1px solid var(--ub-border);
  border-radius: var(--ub-radius-xl);
  box-shadow: var(--ub-shadow-card);
  color: var(--ub-ink);
}
.rate-num {
  color: var(--ub-blue);
  font-weight: var(--ub-weight-heading);
  letter-spacing: var(--ub-tracking-tight);
}
.rate-cap,
.rate-r {
  color: var(--ub-sub);
  opacity: 1;
}
.check {
  position: relative;
}
.check::after {
  content: '';
  position: absolute;
  inset: -10px;
}
.workspace-placeholder {
  background: var(--ub-surface);
  border: 1px dashed var(--ub-border);
  border-radius: var(--ub-radius-xl);
  color: var(--ub-sub);
  box-shadow: none;
}
@media (min-width: 960px) {
  .task-workspace {
    padding-inline: 0;
  }
}
.task-view-switch button {
  min-height: var(--ub-touch-min);
}
.ub-page-head .task-view-switch {
  width: auto;
  flex: 0 0 auto;
}
.task-view-switch button {
  padding-inline: var(--ub-space-4);
  white-space: nowrap;
}
</style>
