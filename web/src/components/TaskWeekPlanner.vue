<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { CalendarClock, ChevronLeft, ChevronRight, GripVertical, Undo2 } from 'lucide-vue-next'
import { useTasksStore } from '../stores/tasks'
import { addDaysKey, mdLabel, mdWeekLabel } from '../utils/date'

const props = defineProps({
  today: { type: String, required: true },
  selectedDate: { type: String, default: '' },
})
const emit = defineEmits(['edit'])
const tasks = useTasksStore()
const selected = ref('')
const activeDay = computed(() => selected.value || props.selectedDate || props.today)
const firstDay = computed(() => {
  const weekday = new Date(`${activeDay.value}T00:00:00Z`).getUTCDay()
  return addDaysKey(activeDay.value, -((weekday + 6) % 7))
})
const week = computed(() =>
  Array.from({ length: 7 }, (_, index) => addDaysKey(firstDay.value, index)).filter((day) =>
    /^\d{4}-/.test(day),
  ),
)
const columns = computed(() => {
  const grouped = new Map([...week.value, ''].map((day) => [day, []]))
  for (const task of tasks.sorted) {
    const day = task.scheduledDay || ''
    if (task.done && !day) continue
    grouped.get(day)?.push(task)
  }
  return [...grouped].map(([day, entries]) => ({ day, entries }))
})
const heading = ref(null)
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

function focusLinkedWeek() {
  if (props.selectedDate) heading.value?.focus()
}
onMounted(focusLinkedWeek)
watch(
  () => props.selectedDate,
  () => {
    selected.value = ''
    focusLinkedWeek()
  },
  { flush: 'post' },
)

function jumpWeek(offset) {
  selected.value = addDaysKey(firstDay.value, offset * 7)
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
      <h2 id="task-week-title" ref="heading" tabindex="-1">周排期</h2>
      <div class="week-navigation" aria-label="切换周排期">
        <button
          type="button"
          aria-label="上周"
          :disabled="firstDay === '0001-01-01'"
          @click="jumpWeek(-1)"
        >
          <ChevronLeft :size="19" />
        </button>
        <span>{{ mdLabel(week[0]) }} – {{ mdLabel(week.at(-1)) }}</span>
        <button
          type="button"
          aria-label="下周"
          :disabled="firstDay >= '9999-12-27'"
          @click="jumpWeek(1)"
        >
          <ChevronRight :size="19" />
        </button>
        <button type="button" class="this-week" @click="selected = today">本周</button>
      </div>
    </header>

    <div class="week-days" role="group" aria-label="选择排期日期">
      <button
        v-for="(day, index) in week"
        :key="day"
        type="button"
        :aria-label="mdWeekLabel(day)"
        :aria-pressed="day === activeDay"
        :aria-current="day === today ? 'date' : undefined"
        :class="{ 'drop-target': dropDay === day }"
        @click="selected = day"
        @dragover="overDay($event, day)"
        @dragleave="leaveDay($event, day)"
        @drop="dropTask($event, day)"
      >
        <span>{{ ['一', '二', '三', '四', '五', '六', '日'][index] }}</span>
        <strong>{{ Number(day.slice(-2)) }}</strong>
        <small>{{ columns[index].entries.length }} 项</small>
      </button>
    </div>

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

    <div class="week-board">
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
        <h3>{{ column.day ? mdWeekLabel(column.day) : '待排任务' }}</h3>
        <p v-if="!column.entries.length" class="week-empty">暂无任务</p>
        <TransitionGroup tag="ul" name="schedule-move" class="scheduled-tasks">
          <li
            v-for="task in column.entries"
            :key="task.id"
            :class="{ 'just-moved': lastMove?.task.id === task.id, done: task.done }"
          >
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
            <button
              v-if="!task.done"
              type="button"
              class="schedule-action"
              :aria-label="`调整排期：${task.title}`"
              :disabled="busy"
              @click="chooseDate(task)"
            >
              <CalendarClock :size="17" />
            </button>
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
          <button type="submit" class="btn btn-primary" :disabled="busy">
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
.week-feedback button,
.schedule-action,
.schedule-dialog-actions button:not(.btn) {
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
.scheduled-tasks li.just-moved {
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
  flex: 0 0 44px;
  border-color: transparent;
  color: var(--primary);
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
  .week-board {
    grid-template-columns: repeat(7, minmax(0, 1fr));
  }
  .week-column:not(.selected, .unplanned) {
    display: block;
  }
  .week-column.unplanned {
    grid-column: 1 / -1;
  }
  .week-column:not(.unplanned) .scheduled-tasks li {
    display: grid;
    grid-template-columns: 18px minmax(0, 1fr);
    align-items: start;
  }
  .week-column:not(.unplanned) .scheduled-task {
    grid-column: 2;
  }
  .week-column:not(.unplanned) .schedule-action {
    grid-column: 2;
    justify-self: end;
  }
  .week-column:not(.unplanned) .task-grip {
    margin-top: 8px;
  }
  .unplanned .scheduled-tasks {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 5px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .scheduled-tasks li.just-moved,
  .schedule-move-move,
  .week-column {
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
  .schedule-dialog-actions .btn-primary {
    background: #514db5;
    color: #fff;
  }
}
</style>
