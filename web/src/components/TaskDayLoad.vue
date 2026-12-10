<script setup>
import { computed, nextTick, ref } from 'vue'
import { Clock3 } from 'lucide-vue-next'
import TaskCapacityPreview from './TaskCapacityPreview.vue'
import { useLearningSettingsStore } from '../stores/learningSettings'

const props = defineProps({
  day: { type: String, required: true },
  tasks: { type: Array, required: true },
})
const settings = useLearningSettingsStore()
const budget = computed(() => settings.value.planningBudgetMin || 0)
const load = computed(() => {
  let minutes = 0
  let unestimated = 0
  for (const task of props.tasks) {
    if (task.estimatedMin > 0) minutes += Number(task.estimatedMin)
    else unestimated++
  }
  return { minutes, unestimated }
})
const remaining = computed(() => budget.value - load.value.minutes)
const editing = ref(false)
const saving = ref(false)
const minutes = ref(0)
const message = ref('')
const error = ref('')
const change = ref(null)
const field = ref(null)

async function openBudget() {
  minutes.value = budget.value || ''
  message.value = ''
  error.value = ''
  editing.value = true
  await nextTick()
  field.value?.focus()
}

async function closeBudget() {
  editing.value = false
  await nextTick()
  change.value?.focus()
}

async function saveBudget(value) {
  if (saving.value) return
  error.value = ''
  saving.value = true
  try {
    if (value !== budget.value) await settings.save({ planningBudgetMin: value })
    message.value = value ? '已保存每日时间预算' : '已清除每日时间预算'
    await closeBudget()
  } catch (exception) {
    error.value = exception.message || '时间预算保存失败，请重试'
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <section class="day-load" aria-labelledby="day-load-title">
    <header>
      <h3 id="day-load-title"><Clock3 :size="16" aria-hidden="true" />当日计划负荷</h3>
      <button
        ref="change"
        type="button"
        :aria-expanded="editing"
        :disabled="!settings.loaded || editing"
        @click="openBudget"
      >
        {{ budget ? '调整预算' : '设置预算' }}
      </button>
    </header>
    <div class="load-details" aria-live="polite">
      <p>
        已估用时 <strong>{{ load.minutes }} 分钟</strong>
      </p>
      <p>每日预算 {{ budget ? `${budget} 分钟` : '未设置' }}</p>
      <p v-if="budget" :class="{ overload: remaining < 0 }">
        {{ remaining < 0 ? `超出预算 ${-remaining} 分钟` : `按已估剩余 ${remaining} 分钟` }}
      </p>
      <p v-if="load.unestimated">{{ load.unestimated }} 项待估时</p>
    </div>
    <div v-if="budget" class="budget-track" aria-hidden="true">
      <i
        :class="{ overload: remaining < 0 }"
        :style="{ transform: `scaleX(${Math.min(1, load.minutes / budget)})` }"
      ></i>
    </div>
    <form
      v-if="editing"
      class="budget-editor"
      @submit.prevent="saveBudget(minutes)"
      @keydown.esc.stop="!saving && closeBudget()"
    >
      <label>
        每日时间预算（分钟）
        <input ref="field" v-model.number="minutes" type="number" min="1" max="1440" required />
      </label>
      <button v-if="budget" type="button" :disabled="saving" @click="saveBudget(0)">清除</button>
      <button type="button" :disabled="saving" @click="closeBudget">取消</button>
      <button class="ub-btn ub-btn--primary" type="submit" :disabled="saving">保存预算</button>
      <p v-if="error" class="overload" role="alert">{{ error }}</p>
    </form>
    <p v-if="message" class="budget-status" role="status">{{ message }}</p>
    <TaskCapacityPreview
      v-if="settings.loaded"
      :key="day"
      :budget="budget"
      :estimated="load.minutes"
      :unestimated="load.unestimated"
    />
  </section>
</template>

<style scoped>
.day-load {
  margin-top: 12px;
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 13px;
  background: var(--card, var(--bg));
}
.day-load header,
.day-load h3,
.load-details,
.budget-editor {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 12px;
}
.day-load header {
  justify-content: space-between;
}
.day-load h3 {
  margin: 0;
  font-size: 15px;
}
.day-load h3 svg {
  color: var(--primary);
}
.load-details p,
.budget-editor p,
.budget-status {
  margin: 0;
  color: var(--sub);
  font-size: 13px;
}
.load-details strong {
  color: var(--ink);
}
.budget-track {
  height: 5px;
  margin-top: 10px;
  border-radius: 8px;
  background: var(--line);
  overflow: hidden;
}
.budget-track i {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--primary);
  transform-origin: left;
  transition: transform 280ms cubic-bezier(0.18, 0.7, 0.3, 1);
}
.budget-track .overload {
  background: var(--danger, #be3452);
}
.load-details .overload,
.budget-editor .overload {
  color: var(--danger, #be3452);
}
.budget-editor {
  margin-top: 10px;
}
.budget-editor label {
  display: flex;
  gap: 6px;
  align-items: center;
  font-size: 13px;
}
.budget-editor input {
  width: 76px;
  min-height: 44px;
  border: 1px solid var(--line);
  border-radius: 9px;
  padding: 0 6px;
  font-size: 16px;
  color: var(--ink);
  background: var(--bg);
}
.day-load button:not(.ub-btn) {
  min-height: 44px;
  padding: 0 8px;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: transparent;
  color: var(--ink);
}
.budget-status {
  margin-top: 6px;
}
@media (prefers-reduced-motion: reduce) {
  .budget-track i {
    transition: none;
  }
}
</style>
