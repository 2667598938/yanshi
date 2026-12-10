<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import {
  CalendarClock,
  Check,
  ChevronLeft,
  ChevronRight,
  Circle,
  GripVertical,
  Play,
  Plus,
  Undo2,
} from 'lucide-vue-next'
import TaskDayLoad from './TaskDayLoad.vue'
import { useTasksStore } from '../stores/tasks'
import {
  addDaysKey,
  calendarMonthKeys,
  isDayKey,
  mdLabel,
  mdWeekLabel,
  moveMonthKey,
  weekStartKey,
} from '../utils/date'

const props = defineProps({
  today: { type: String, required: true },
  selectedDate: { type: String, default: '' },
  selectedPeriod: { type: String, default: 'week' },
  changingCompletion: { type: Set, required: true },
  allowFocus: { type: Boolean, default: true },
})
const emit = defineEmits(['add', 'edit', 'focus', 'toggle'])
const tasks = useTasksStore()
const periods = {
  day: { title: '日排期', label: '日视图', previous: '前一天', next: '后一天', today: '今天' },
  week: { title: '周排期', label: '周视图', previous: '上周', next: '下周', today: '本周' },
  month: { title: '月排期', label: '月视图', previous: '上月', next: '下月', today: '本月' },
}
const weekdays = ['一', '二', '三', '四', '五', '六', '日']
const dateKeys = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }
const period = ref(props.selectedPeriod)
const selected = ref('')
const activeDay = computed(() => selected.value || props.selectedDate || props.today)
const activeMonth = computed(() => activeDay.value.slice(0, 7))
const firstDay = computed(() => weekStartKey(activeDay.value))
const week = computed(() =>
  Array.from({ length: 7 }, (_, index) => addDaysKey(firstDay.value, index)).filter(isDayKey),
)
const month = computed(() => calendarMonthKeys(activeDay.value))
const dateLabel = computed(() => {
  if (period.value === 'day') return mdWeekLabel(activeDay.value)
  if (period.value === 'week') return `${mdLabel(week.value[0])} – ${mdLabel(week.value.at(-1))}`
  return `${Number(activeDay.value.slice(0, 4))}年${Number(activeDay.value.slice(5, 7))}月`
})
const groupedTasks = computed(() => {
  const grouped = new Map()
  for (const task of tasks.sorted) {
    const day = task.scheduledDay || ''
    if (task.done && !day) continue
    if (!grouped.has(day)) grouped.set(day, [])
    grouped.get(day).push(task)
  }
  return grouped
})
const columns = computed(() => {
  const days = period.value === 'week' ? week.value : [activeDay.value]
  return [...days, ''].map((day) => ({ day, entries: groupedTasks.value.get(day) || [] }))
})
const heading = ref(null)
const dates = ref(null)
const dateDialog = ref(null)
const dateForm = ref(null)
const busy = ref(false)
const message = ref('')
const error = ref('')
const lastMove = ref(null)
const drag = ref(null)
const dropDay = ref(null)
const deadlineWarning = computed(() => {
  const { task, day } = dateForm.value || {}
  return Boolean(day && task.dueDate && day > task.dueDate)
})

function focusLinkedHeading() {
  if (props.selectedDate) heading.value?.focus()
}
onMounted(focusLinkedHeading)
watch(
  [() => props.selectedDate, () => props.selectedPeriod],
  () => {
    period.value = props.selectedPeriod
    selected.value = ''
    focusLinkedHeading()
  },
  { flush: 'post' },
)

function adjacentPeriod(offset) {
  if (period.value === 'month') return moveMonthKey(activeDay.value, offset)
  const day = period.value === 'week' ? firstDay.value : activeDay.value
  const next = addDaysKey(day, offset * (period.value === 'week' ? 7 : 1))
  return isDayKey(next) ? next : ''
}

async function handleDateKey(event, day) {
  const offset = dateKeys[event.key]
  if (!offset || (period.value === 'week' && Math.abs(offset) === 7)) return
  event.preventDefault()
  const next = addDaysKey(day, offset)
  if (!isDayKey(next)) return
  selected.value = next
  await nextTick()
  dates.value?.querySelector(`[data-date="${next}"]`)?.focus()
}

async function chooseDate(task, day = task.scheduledDay || props.today) {
  if (busy.value || task.done) return
  error.value = ''
  dateForm.value = { task, day, previous: task.scheduledDay || '' }
  await nextTick()
  dateDialog.value.showModal()
}

function closeDate() {
  dateForm.value = null
  if (document.activeElement === document.body) heading.value?.focus()
}

async function move(task, day, previous, undo = false) {
  if (busy.value) return
  error.value = ''
  if (day === previous) {
    if (dateDialog.value.open) dateDialog.value.close()
    return
  }
  busy.value = true
  try {
    await tasks.schedule(task.id, day, previous)
    lastMove.value = undo ? null : { task, day, previous }
    if (day) selected.value = day
    message.value = undo
      ? `已撤销「${task.title}」的排期变更`
      : `「${task.title}」已${day ? `排到${mdWeekLabel(day)}` : '移回待排'}`
    if (dateDialog.value.open) dateDialog.value.close()
    await nextTick()
    if (document.activeElement === document.body) heading.value?.focus()
  } catch (exception) {
    error.value = exception.message || '排期保存失败，请重试'
  } finally {
    busy.value = false
  }
}

function startDrag(event, task) {
  if (busy.value) {
    event.preventDefault()
    return
  }
  drag.value = task
  event.dataTransfer.effectAllowed = 'move'
  event.dataTransfer.setData('text/plain', task.id)
}

function clearDrag() {
  drag.value = null
  dropDay.value = null
}

function overDay(event, day) {
  if (!drag.value || busy.value) return
  event.preventDefault()
  event.dataTransfer.dropEffect = 'move'
  dropDay.value = day
}

function leaveDay(event, day) {
  if (dropDay.value === day && !event.currentTarget.contains(event.relatedTarget)) {
    dropDay.value = null
  }
}

function dropTask(event, day) {
  if (!drag.value) return
  event.preventDefault()
  const task = drag.value
  clearDrag()
  if (event.dataTransfer.getData('text/plain') !== task.id) return
  if (day && task.dueDate && day > task.dueDate && day !== task.scheduledDay) {
    void chooseDate(task, day)
    return
  }
  void move(task, day, task.scheduledDay || '')
}
</script>

<template>
  <section class="week-planner" aria-labelledby="task-week-title">
    <header class="week-heading">
      <h2 id="task-week-title" ref="heading" tabindex="-1">{{ periods[period].title }}</h2>
      <div class="calendar-periods" role="group" aria-label="排期视图">
        <button
          v-for="(view, key) in periods"
          :key="key"
          type="button"
          :aria-pressed="period === key"
          @click="period = key"
        >
          {{ view.label }}
        </button>
      </div>
      <div class="week-navigation" role="group" aria-label="切换排期日期">
        <button
          type="button"
          :aria-label="periods[period].previous"
          :disabled="!adjacentPeriod(-1)"
          @click="selected = adjacentPeriod(-1)"
        >
          <ChevronLeft :size="19" />
        </button>
        <span aria-live="polite">{{ dateLabel }}</span>
        <button
          type="button"
          :aria-label="periods[period].next"
          :disabled="!adjacentPeriod(1)"
          @click="selected = adjacentPeriod(1)"
        >
          <ChevronRight :size="19" />
        </button>
        <button type="button" @click="selected = today">{{ periods[period].today }}</button>
      </div>
    </header>

    <div
      v-if="period === 'week'"
      ref="dates"
      class="week-days"
      role="group"
      aria-label="选择排期日期"
    >
      <button
        v-for="(day, index) in week"
        :key="day"
        type="button"
        :data-date="day"
        :tabindex="day === activeDay ? 0 : -1"
        :aria-label="mdWeekLabel(day)"
        :aria-pressed="day === activeDay"
        :aria-current="day === today ? 'date' : undefined"
        :class="{ 'drop-target': dropDay === day }"
        @click="selected = day"
        @keydown="handleDateKey($event, day)"
        @dragover="overDay($event, day)"
        @dragleave="leaveDay($event, day)"
        @drop="dropTask($event, day)"
      >
        <span>{{ weekdays[index] }}</span>
        <strong>{{ Number(day.slice(-2)) }}</strong>
        <small>{{ columns[index].entries.length }} 项</small>
      </button>
    </div>

    <div
      v-else-if="period === 'month'"
      :key="activeMonth"
      ref="dates"
      class="week-days month-days"
      role="group"
      :aria-label="`${dateLabel}排期`"
    >
      <span v-for="day in weekdays" :key="day" class="month-weekday" aria-hidden="true">{{
        day
      }}</span>
      <template v-for="(day, index) in month" :key="day || index">
        <button
          v-if="day"
          type="button"
          :data-date="day"
          :tabindex="day === activeDay ? 0 : -1"
          :aria-label="`${mdWeekLabel(day)}，${groupedTasks.get(day)?.length || 0} 项任务`"
          :aria-pressed="day === activeDay"
          :aria-current="day === today ? 'date' : undefined"
          :class="{ adjacent: !day.startsWith(activeMonth), 'drop-target': dropDay === day }"
          @click="selected = day"
          @keydown="handleDateKey($event, day)"
          @dragover="overDay($event, day)"
          @dragleave="leaveDay($event, day)"
          @drop="dropTask($event, day)"
        >
          <strong>{{ Number(day.slice(-2)) }}</strong>
          <small v-if="groupedTasks.has(day)">{{ groupedTasks.get(day).length }} 项</small>
        </button>
        <span v-else aria-hidden="true"></span>
      </template>
    </div>

    <TaskDayLoad v-if="period === 'day'" :day="activeDay" :tasks="columns[0].entries" />

    <div v-if="message || (error && !dateForm)" class="week-feedback">
      <p v-if="error && !dateForm" role="alert">{{ error }}</p>
      <p v-if="message" role="status">{{ message }}</p>
      <button
        v-if="lastMove"
        type="button"
        class="undo"
        :disabled="busy"
        @click="move(lastMove.task, lastMove.previous, lastMove.day, true)"
      >
        <Undo2 :size="16" />撤销
      </button>
    </div>

    <div class="week-board" :class="{ 'is-daily': period !== 'week' }">
      <section
        v-for="column in columns"
        :key="column.day"
        class="week-column"
        :class="{
          selected: column.day === activeDay,
          unplanned: !column.day,
          'drop-target': dropDay === column.day,
        }"
        :data-day="column.day"
        :aria-label="column.day ? mdWeekLabel(column.day) : '待排任务'"
        @dragover="overDay($event, column.day)"
        @dragleave="leaveDay($event, column.day)"
        @drop="dropTask($event, column.day)"
      >
        <header class="column-heading">
          <h3>{{ column.day ? mdWeekLabel(column.day) : '待排任务' }}</h3>
          <button
            v-if="column.day === activeDay"
            type="button"
            class="schedule-add"
            :aria-label="`在${mdWeekLabel(column.day)}新建任务`"
            @click="emit('add', column.day)"
          >
            <Plus :size="16" />新建
          </button>
        </header>
        <p v-if="!column.entries.length" class="week-empty">暂无任务</p>
        <TransitionGroup tag="ul" name="schedule-move" class="scheduled-tasks">
          <li
            v-for="task in column.entries"
            :key="task.id"
            :class="{ 'just-moved': lastMove?.task.id === task.id, done: task.done }"
          >
            <button
              v-if="column.day"
              type="button"
              class="task-state"
              :aria-label="`${task.done ? '重开' : '完成'}任务：${task.title}`"
              :aria-disabled="changingCompletion.has(task.id)"
              @click="emit('toggle', task)"
            >
              <Check v-if="task.done" :size="17" />
              <Circle v-else :size="16" />
            </button>
            <span
              v-if="!task.done"
              class="task-grip"
              aria-hidden="true"
              draggable="true"
              @dragstart="startDrag($event, task)"
              @dragend="clearDrag"
              ><GripVertical :size="16"
            /></span>
            <div class="scheduled-task">
              <button type="button" class="task-name" @click="emit('edit', task)">
                {{ task.title }}
              </button>
              <small v-if="task.done">已完成</small>
              <small v-else-if="task.dueDate" :class="{ overdue: column.day > task.dueDate }">
                {{ mdLabel(task.dueDate) }} 截止
              </small>
            </div>
            <div v-if="!task.done" class="task-actions">
              <button
                v-if="allowFocus"
                type="button"
                class="schedule-action"
                :aria-label="`为此任务专注：${task.title}`"
                @click="emit('focus', task, activeDay, period)"
              >
                <Play :size="16" />
              </button>
              <button
                type="button"
                class="schedule-action"
                :aria-label="`调整排期：${task.title}`"
                :disabled="busy"
                @click="chooseDate(task)"
              >
                <CalendarClock :size="17" />
              </button>
            </div>
          </li>
        </TransitionGroup>
      </section>
    </div>

    <dialog
      ref="dateDialog"
      aria-labelledby="schedule-date-title"
      @close="closeDate"
      @cancel="busy && $event.preventDefault()"
    >
      <form v-if="dateForm" @submit.prevent="move(dateForm.task, dateForm.day, dateForm.previous)">
        <h3 id="schedule-date-title">调整排期</h3>
        <p>{{ dateForm.task.title }}</p>
        <label for="schedule-date">排期日期</label>
        <input
          id="schedule-date"
          v-model="dateForm.day"
          type="date"
          required
          autofocus
          :disabled="busy"
        />
        <p v-if="dateForm.task.originalScheduledDay" class="schedule-note">
          原定 {{ mdWeekLabel(dateForm.task.originalScheduledDay) }}
        </p>
        <p v-if="deadlineWarning" class="schedule-note overdue" role="status">
          所选日期晚于 {{ mdWeekLabel(dateForm.task.dueDate) }} 的截止日。
        </p>
        <p v-if="error" class="schedule-note overdue" role="alert">{{ error }}</p>
        <div class="schedule-dialog-actions">
          <button
            v-if="dateForm.previous"
            type="button"
            :disabled="busy"
            @click="move(dateForm.task, '', dateForm.previous)"
          >
            移回待排
          </button>
          <button type="button" :disabled="busy" @click="dateDialog.close()">取消</button>
          <button type="submit" class="ub-btn ub-btn--primary" :disabled="busy">
            {{ deadlineWarning ? '确认排期' : '保存排期' }}
          </button>
        </div>
      </form>
    </dialog>
  </section>
</template>

<style scoped>
.week-planner {
  max-width: 1180px;
  margin: 0 auto;
  padding: clamp(12px, 2vw, 28px);
}
.week-heading,
.week-navigation,
.calendar-periods,
.week-feedback,
.schedule-dialog-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.week-heading {
  justify-content: space-between;
  margin-bottom: 12px;
}
.week-heading h2 {
  margin: 0;
  font-size: 22px;
}
.week-navigation span {
  color: var(--sub);
  font-size: 13px;
}
.week-navigation button,
.calendar-periods button,
.week-feedback button,
.schedule-action,
.schedule-add,
.task-state,
.schedule-dialog-actions button:not(.ub-btn) {
  min-width: 44px;
  min-height: 44px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  border: 1px solid var(--line);
  border-radius: 10px;
  color: var(--ink);
  background: transparent;
  padding: 0 8px;
}
.week-navigation button:disabled,
.schedule-action:disabled {
  opacity: 0.5;
}
.calendar-periods button[aria-pressed='true'] {
  color: var(--primary);
  border-color: var(--primary);
  background: color-mix(in srgb, var(--primary) 12%, transparent);
}
.week-days {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 3px;
  padding: 3px;
  border: 1px solid var(--line);
  border-radius: 16px;
  background: var(--card, var(--bg));
}
.week-days button {
  display: grid;
  justify-items: center;
  gap: 1px;
  padding: 7px 0;
  border: 1px solid transparent;
  border-radius: 11px;
  background: transparent;
  color: var(--sub);
  font-size: 12px;
}
.week-days strong {
  font-size: 19px;
  font-variant-numeric: tabular-nums;
  color: var(--ink);
}
.week-days button[aria-pressed='true'] {
  border-color: color-mix(in srgb, var(--primary) 60%, var(--line));
  background: color-mix(in srgb, var(--primary) 12%, transparent);
}
.week-days button.drop-target {
  border-color: var(--primary);
  background: color-mix(in srgb, var(--primary) 22%, transparent);
}
.week-days button[aria-current='date'] strong {
  color: var(--primary);
}
.month-days {
  animation: calendar-arrival 200ms cubic-bezier(0.18, 0.7, 0.3, 1);
}
.month-weekday {
  text-align: center;
  color: var(--sub);
  font-size: 12px;
  padding: 4px 0;
}
.month-days button {
  min-height: 48px;
  align-content: start;
  border-color: var(--line);
}
.month-days button.adjacent strong {
  color: var(--sub);
}
@keyframes calendar-arrival {
  from {
    transform: translateY(5px);
  }
  to {
    transform: translateY(0);
  }
}
.week-board {
  display: grid;
  gap: 8px;
  margin-top: 14px;
}
.week-column {
  min-width: 0;
  min-height: 100px;
  padding: 8px;
  border: 1px solid var(--line);
  border-radius: 13px;
  background: var(--card, var(--bg));
  transition:
    border-color 170ms ease,
    background-color 170ms ease;
}
.week-column:not(.selected, .unplanned) {
  display: none;
}
.week-column.drop-target {
  border-color: var(--primary);
  background: color-mix(in srgb, var(--primary) 10%, var(--card, var(--bg)));
}
.column-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0 4px;
}
.week-column h3 {
  margin: 1px 4px 5px;
  font-size: 13px;
}
.week-empty {
  margin: 8px 4px;
  font-size: 12px;
  color: var(--sub);
}
.week-feedback {
  min-height: 44px;
  margin-top: 8px;
  font-size: 13px;
}
.week-feedback p {
  margin: 2px 0;
  overflow-wrap: anywhere;
}
.scheduled-tasks {
  list-style: none;
  padding: 0;
  margin: 0;
}
.scheduled-tasks li {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 3px;
  border-top: 1px solid var(--line);
}
.scheduled-tasks li.just-moved,
.schedule-move-enter-active {
  animation: schedule-arrival 260ms cubic-bezier(0.18, 0.7, 0.3, 1);
}
.schedule-move-move {
  transition: transform 240ms cubic-bezier(0.18, 0.7, 0.3, 1);
}
@keyframes schedule-arrival {
  from {
    transform: translateY(-7px);
    background: color-mix(in srgb, var(--primary) 24%, transparent);
  }
  to {
    transform: translateY(0);
    background: transparent;
  }
}
.task-grip {
  display: none;
  color: var(--sub);
  cursor: grab;
}
.scheduled-task {
  flex: 1;
  min-width: 0;
}
.task-name {
  min-height: 44px;
  border: 0;
  background: none;
  padding: 4px;
  color: var(--ink);
  text-align: left;
  overflow-wrap: anywhere;
}
.scheduled-task small {
  display: block;
  padding: 0 4px 4px;
  color: var(--sub);
}
.week-feedback [role='alert'],
.scheduled-task .overdue,
.schedule-note.overdue {
  color: var(--danger, #be3452);
}
.schedule-action {
  border-color: transparent;
  color: var(--primary);
}
.task-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
}
.task-state {
  align-self: start;
  border-color: transparent;
  color: var(--sub);
}
.task-state[aria-disabled='true'] {
  opacity: 0.5;
}
.scheduled-tasks li.done .task-state {
  color: var(--primary);
}
.scheduled-tasks li.done .task-state :deep(path) {
  stroke-dasharray: 20;
  animation: task-check 240ms cubic-bezier(0.18, 0.7, 0.3, 1);
}
@keyframes task-check {
  from {
    stroke-dashoffset: 20;
  }
  to {
    stroke-dashoffset: 0;
  }
}
.week-planner :is(button, input):focus-visible {
  outline: 2px solid var(--primary);
  outline-offset: 2px;
}
.week-planner dialog {
  width: min(480px, calc(100% - 28px));
  margin: auto;
  padding: 20px;
  border: 1px solid var(--line);
  border-radius: 18px;
  color: var(--ink);
  background: var(--bg);
}
.week-planner dialog::backdrop {
  background: #10182c99;
}
.week-planner dialog h3 {
  margin: 0;
}
.week-planner dialog p {
  overflow-wrap: anywhere;
}
.week-planner dialog label {
  display: block;
  margin-bottom: 4px;
}
.week-planner dialog input {
  width: 100%;
  min-height: 44px;
  padding: 6px 8px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--bg);
  color: var(--ink);
  font-size: 16px;
}
.schedule-note {
  font-size: 13px;
}
.schedule-dialog-actions {
  justify-content: flex-end;
  margin-top: 16px;
}
@media (pointer: fine) {
  .task-grip {
    display: inline-flex;
    padding: 6px 2px;
  }
}
@media (min-width: 1260px) {
  .week-board:not(.is-daily) {
    grid-template-columns: repeat(7, minmax(0, 1fr));
  }
  .week-column:not(.selected, .unplanned) {
    display: block;
  }
  .week-column.unplanned {
    grid-column: 1 / -1;
  }
  .week-board:not(.is-daily) .week-column:not(.unplanned) .scheduled-tasks li {
    display: grid;
    grid-template-columns: 27px minmax(0, 1fr);
    align-items: start;
  }
  .week-board:not(.is-daily) .week-column:not(.unplanned) .task-state {
    min-width: 27px;
    grid-area: 1 / 1;
    padding: 0;
  }
  .week-board:not(.is-daily) .week-column:not(.unplanned) .scheduled-task {
    grid-area: 1 / 2;
  }
  .week-board:not(.is-daily) .week-column:not(.unplanned) .task-actions {
    grid-area: 2 / 2;
  }
  .week-board:not(.is-daily) .week-column:not(.unplanned) .task-grip {
    grid-area: 2 / 1;
  }
  .unplanned .scheduled-tasks {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 5px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .scheduled-tasks li.just-moved,
  .schedule-move-enter-active,
  .schedule-move-move,
  .month-days,
  .week-column,
  .scheduled-tasks li.done .task-state :deep(path) {
    animation: none;
    transition: none;
  }
}
@media (prefers-color-scheme: dark) {
  .week-planner {
    --bg: #141f34;
    --card: #1d2b44;
    --ink: #eff3ff;
    --sub: #bcc9e1;
    --line: #39486a;
    --primary: #b5c1ff;
    --danger: #ffaab9;
    border-radius: 18px;
    background: var(--bg);
    color: var(--ink);
    color-scheme: dark;
  }
  .schedule-dialog-actions .ub-btn--primary {
    background: #514db5;
    color: #fff;
  }
}
</style>
