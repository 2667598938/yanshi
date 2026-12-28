<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { fmtMinutes } from '../../../shared/utils/date'
import { useVisualMotion } from '../../../shared/composables/useVisualMotion'

const props = defineProps({ weeks: { type: Array, required: true } })
const plot = ref(null)
const animate = useVisualMotion(plot, () => true)
const selected = ref(null)
const series = computed(() => {
  const max = Math.max(60, ...props.weeks.map((week) => week.min))
  return props.weeks.map((week) => 102 - (week.min / max) * 86)
})
const displayed = ref(series.value)
const index = computed(() =>
  Math.min(props.weeks.length - 1, selected.value ?? props.weeks.length - 1),
)
const chosen = computed(() => props.weeks[index.value])
const valueText = computed(() =>
  chosen.value ? `${chosen.value.label} 起 · ${fmtMinutes(chosen.value.min)}` : '',
)
const x = (position) => 10 + (380 * position) / Math.max(1, props.weeks.length - 1)
const line = computed(() => displayed.value.map((y, i) => `${i ? 'L' : 'M'}${x(i)},${y}`).join(' '))
const surface = computed(
  () => line.value && `${line.value} L${x(displayed.value.length - 1)},102 L10,102 Z`,
)
let frame = null

function cancelFrame() {
  if (frame !== null) cancelAnimationFrame(frame)
  frame = null
}
watch([series, animate], ([target, animated]) => {
  cancelFrame()
  if (!animated || displayed.value.length !== target.length) {
    displayed.value = target
    return
  }
  const previous = displayed.value
  let started
  function step(now) {
    started ??= now
    const fraction = Math.min(1, (now - started) / 360)
    const eased = 1 - (1 - fraction) ** 3
    displayed.value = target.map((y, i) => previous[i] + (y - previous[i]) * eased)
    frame = fraction < 1 ? requestAnimationFrame(step) : null
  }
  frame = requestAnimationFrame(step)
})
onBeforeUnmount(cancelFrame)
</script>

<template>
  <div
    v-if="weeks.length"
    ref="plot"
    class="trend-chart"
    :data-motion="animate ? 'visible' : 'idle'"
  >
    <svg viewBox="0 0 400 112" aria-hidden="true" class="trend-plot">
      <path class="gridlines" d="M10 17H390 M10 45H390 M10 74H390 M10 102H390" />
      <path class="trend-area" :d="surface" />
      <path class="trend-line" :d="line" />
      <path class="guide" :d="`M${x(index)} 14V102`" />
      <circle class="guide-dot" :cx="x(index)" :cy="displayed[index]" r="4.5" />
    </svg>
    <div class="trend-scrub">
      <input
        type="range"
        aria-label="查看周投入"
        :aria-valuetext="valueText"
        min="0"
        :max="Math.max(0, weeks.length - 1)"
        :value="index"
        @input="selected = Number($event.target.value)"
      />
      <span class="trend-date">{{ weeks[0]?.label }}</span>
      <output class="trend-readout">{{ valueText }}</output>
      <span class="trend-date">{{ weeks.at(-1)?.label }}</span>
    </div>
  </div>
</template>

<style scoped>
.trend-chart {
  min-width: 0;
}
.trend-plot {
  display: block;
  width: 100%;
  overflow: visible;
}
.gridlines {
  stroke: var(--line);
  stroke-dasharray: 3 4;
  fill: none;
}
.trend-area {
  fill: var(--primary);
  fill-opacity: 0.1;
}
.trend-line {
  stroke: var(--primary);
  stroke-width: 2.5;
  stroke-linecap: round;
  stroke-linejoin: round;
  fill: none;
}
.guide {
  stroke: var(--primary);
  stroke-opacity: 0.55;
  stroke-dasharray: 3 3;
}
.guide-dot {
  fill: var(--primary);
  stroke: var(--card);
  stroke-width: 2;
}
.trend-scrub {
  display: grid;
  grid-template-columns: auto 1fr auto;
  align-items: center;
  gap: 3px 8px;
}
.trend-scrub input {
  grid-column: 1 / -1;
  width: 100%;
  min-height: 44px;
  margin: 0;
  accent-color: var(--primary);
}
.trend-date {
  color: var(--sub);
  font-size: 12px;
}
.trend-readout {
  color: var(--ink);
  text-align: center;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
</style>
