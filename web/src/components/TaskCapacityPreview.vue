<script setup>
import { computed, nextTick, ref } from 'vue'
import { CalendarRange, ChevronDown, Plus, X } from 'lucide-vue-next'
import { dayCapacity, timeRange } from '../utils/planningCapacity'

const props = defineProps({
  budget: { type: Number, required: true },
  estimated: { type: Number, required: true },
  unestimated: { type: Number, required: true },
})

const open = ref(false)
const trigger = ref(null)
const windowStart = ref(null)
const add = ref(null)
const editor = ref(null)
const learningWindow = ref({ start: '', end: '' })
const fixed = ref([])
const reserve = ref(0)
let intervalId = 0

const selectedWindow = computed(() => timeRange(learningWindow.value))
const fixedRanges = computed(() => fixed.value.map(timeRange))
const result = computed(() => {
  if (!selectedWindow.value || fixedRanges.value.some((range) => !range)) return null
  return dayCapacity(selectedWindow.value, fixedRanges.value, props.budget, reserve.value)
})
const balance = computed(() => (result.value ? result.value.capacity - props.estimated : 0))
const partialWindow = computed(() => learningWindow.value.start || learningWindow.value.end)

function formatTime(minutes) {
  const hour = String(Math.floor(minutes / 60)).padStart(2, '0')
  return `${hour}:${String(minutes % 60).padStart(2, '0')}`
}

function position({ start, end }) {
  const window = selectedWindow.value
  const span = window.end - window.start
  return {
    left: `${((start - window.start) / span) * 100}%`,
    width: `${((end - start) / span) * 100}%`,
  }
}

async function toggle() {
  open.value = !open.value
  if (!open.value) {
    learningWindow.value = { start: '', end: '' }
    fixed.value = []
    reserve.value = 0
  }
  await nextTick()
  if (open.value) windowStart.value?.focus()
  else trigger.value?.focus()
}

async function addInterval() {
  const id = ++intervalId
  fixed.value.push({ id, start: '', end: '' })
  await nextTick()
  editor.value?.querySelector(`[data-fixed-start="${id}"]`)?.focus()
}

async function removeInterval(id) {
  const index = fixed.value.findIndex((item) => item.id === id)
  fixed.value.splice(index, 1)
  await nextTick()
  const neighbor = fixed.value[index] || fixed.value.at(-1)
  if (neighbor) editor.value?.querySelector(`[data-fixed-remove="${neighbor.id}"]`)?.focus()
  else add.value?.focus()
}
</script>

<template>
  <div class="capacity-preview">
    <button
      ref="trigger"
      class="capacity-trigger"
      type="button"
      :aria-expanded="open"
      aria-controls="planning-capacity"
      @click="toggle"
    >
      <CalendarRange :size="17" aria-hidden="true" />
      <span>预览可排时间</span>
      <ChevronDown class="chevron" :size="16" aria-hidden="true" />
    </button>
    <div
      v-if="open"
      id="planning-capacity"
      ref="editor"
      class="capacity-editor"
      @keydown.esc.stop="toggle"
    >
      <div class="capacity-inputs">
        <p class="scope">北京时间 · 临时预览，关闭或换日后清除</p>
        <fieldset>
          <legend>学习时段</legend>
          <div class="time-inputs">
            <label
              >开始<input ref="windowStart" v-model="learningWindow.start" type="time"
            /></label>
            <label>结束<input v-model="learningWindow.end" type="time" /></label>
          </div>
          <p v-if="partialWindow && !selectedWindow" class="hint">
            填写同一天的起止时间，结束须晚于开始。
          </p>
        </fieldset>
        <fieldset>
          <legend>固定事项</legend>
          <div v-for="(item, index) in fixed" :key="item.id" class="fixed-item">
            <div class="time-inputs">
              <label>
                开始
                <input
                  v-model="item.start"
                  type="time"
                  :aria-label="`事项 ${index + 1} 开始`"
                  :data-fixed-start="item.id"
                />
              </label>
              <label>
                结束
                <input v-model="item.end" type="time" :aria-label="`事项 ${index + 1} 结束`" />
              </label>
              <button
                type="button"
                :aria-label="`移除事项 ${index + 1}`"
                :data-fixed-remove="item.id"
                @click="removeInterval(item.id)"
              >
                <X :size="16" aria-hidden="true" />
              </button>
            </div>
            <p v-if="!fixedRanges[index]" class="hint">填写同一天的起止时间，结束须晚于开始。</p>
          </div>
          <button ref="add" type="button" class="add-interval" @click="addInterval">
            <Plus :size="16" aria-hidden="true" /> 添加固定事项
          </button>
        </fieldset>
        <label class="reserve">
          <span
            >预留缓冲 <strong>{{ reserve }}%</strong></span
          >
          <input v-model.number="reserve" type="range" min="0" max="100" step="5" />
        </label>
      </div>

      <div class="capacity-result" aria-live="polite" aria-atomic="true">
        <h4>当日可排时间</h4>
        <template v-if="result">
          <p class="capacity-number">
            <strong>{{ result.capacity }}</strong> 分钟
          </p>
          <div class="timeline" aria-hidden="true">
            <span
              v-for="(range, index) in result.free"
              :key="`free-${index}`"
              :style="position(range)"
            />
            <span
              v-for="(range, index) in result.blocked"
              :key="`fixed-${index}`"
              class="blocked"
              :style="position(range)"
            />
          </div>
          <div class="time-axis" aria-hidden="true">
            <span>{{ learningWindow.start }}</span><span>{{ learningWindow.end }}</span>
          </div>
          <p v-if="balance < 0" class="over-capacity">已排估时超出可排时间 {{ -balance }} 分钟</p>
          <p v-else>按已估任务计算，还可安排 {{ balance }} 分钟</p>
          <p>可用 {{ result.available }} 分钟 · 缓冲 {{ result.reserved }} 分钟</p>
          <p v-if="unestimated">{{ unestimated }} 项待估时，尚未计入负荷</p>
          <ul v-if="result.free.length" class="available-ranges" aria-label="可用时段">
            <li v-for="range in result.free" :key="range.start">
              {{ formatTime(range.start) }}–{{ formatTime(range.end) }}
            </li>
          </ul>
          <p v-else>固定事项已占满学习时段</p>
        </template>
        <p v-else>填完整个学习时段与固定事项后查看容量。</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.capacity-preview {
  margin-top: 10px;
  border-top: 1px solid var(--line);
  padding-top: 5px;
}
.capacity-preview button {
  min-height: 44px;
  cursor: pointer;
  background: transparent;
  border: 0;
  color: var(--ink);
  border-radius: 8px;
}
.capacity-trigger,
.add-interval {
  display: inline-flex;
  align-items: center;
  gap: 7px;
}
.capacity-trigger > svg:first-child,
.add-interval svg {
  color: var(--primary);
}
.chevron {
  transition: transform 180ms ease;
}
[aria-expanded='true'] .chevron {
  transform: rotate(180deg);
}
.capacity-editor {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 12px;
}
.capacity-inputs,
.capacity-result {
  min-width: 0;
  padding: 12px;
}
.capacity-result {
  border-radius: 10px;
  background: var(--bg);
  border: 1px solid var(--line);
  align-self: start;
}
.capacity-result h4,
.capacity-result p,
.scope,
.hint {
  margin: 0 0 7px;
}
.scope,
.hint,
.capacity-result p:not(.capacity-number),
.time-axis {
  font-size: 13px;
  color: var(--sub);
}
.capacity-preview fieldset {
  margin: 10px 0 0;
  padding: 0;
  border: 0;
  min-width: 0;
}
.capacity-preview legend {
  margin-bottom: 4px;
  font-weight: 600;
}
.time-inputs {
  display: flex;
  flex-wrap: wrap;
  align-items: end;
  gap: 6px;
}
.time-inputs label {
  display: grid;
  gap: 2px;
  font-size: 13px;
}
.time-inputs input {
  box-sizing: border-box;
  width: 108px;
  min-height: 44px;
  font-size: 16px;
  border-radius: 8px;
  border: 1px solid var(--line);
  color: var(--ink);
  background: var(--bg);
}
.time-inputs button {
  display: grid;
  place-items: center;
  width: 44px;
}
.fixed-item + .fixed-item {
  margin-top: 6px;
}
.reserve {
  display: grid;
  max-width: 242px;
  margin-top: 8px;
}
.reserve input {
  width: 100%;
  min-height: 44px;
  margin: 0;
  accent-color: var(--primary);
}
.capacity-number {
  font-variant-numeric: tabular-nums;
}
.capacity-number strong {
  font-size: 30px;
}
.timeline {
  position: relative;
  height: 12px;
  overflow: hidden;
  border-radius: 5px;
  background: var(--line);
}
.timeline span {
  position: absolute;
  height: 100%;
  background: var(--primary);
  transform-origin: left;
  animation: reveal-availability 240ms cubic-bezier(0.18, 0.7, 0.3, 1) both;
  transition:
    left 240ms cubic-bezier(0.18, 0.7, 0.3, 1),
    width 240ms cubic-bezier(0.18, 0.7, 0.3, 1);
}
.timeline .blocked {
  background: repeating-linear-gradient(125deg, var(--sub) 0 2px, transparent 2px 5px);
}
.time-axis {
  display: flex;
  justify-content: space-between;
  margin: 3px 0 10px;
}
.available-ranges {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
  margin: 10px 0 0;
  padding: 0;
  list-style: none;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}
.capacity-result .over-capacity {
  color: var(--danger, #be3452);
  font-weight: 600;
}
@keyframes reveal-availability {
  from {
    transform: scaleX(0);
  }
  to {
    transform: scaleX(1);
  }
}
@media (max-width: 768px) {
  .capacity-editor {
    grid-template-columns: minmax(0, 1fr);
    gap: 4px;
  }
  .capacity-inputs {
    padding: 4px 0;
  }
}
@media (prefers-reduced-motion: reduce) {
  .timeline span,
  .chevron {
    animation: none;
    transition: none;
  }
}
</style>
