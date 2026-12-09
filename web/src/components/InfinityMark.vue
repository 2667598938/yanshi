<script setup>
import { onMounted, ref, useId } from 'vue'

const props = defineProps({
  opening: Boolean,
  reduced: Boolean,
  particles: { type: Number, default: 28 },
})
const ribbon =
  'M60 40C46 53 42 60 29 60C17 60 10 51 10 40C10 29 18 20 29 20C42 20 49 29 60 40C71 51 78 60 91 60C102 60 110 51 110 40C110 29 102 20 91 20C78 20 74 27 60 40Z'
const id = useId()
const path = ref(null)
const sparks = ref([])

onMounted(() => {
  if (!props.opening || !path.value?.getTotalLength) return
  const length = path.value.getTotalLength()
  const count = window.matchMedia?.('(max-width: 600px)')?.matches
    ? Math.min(18, props.particles)
    : props.particles
  sparks.value = Array.from({ length: count }, (_, index) => {
    const point = path.value.getPointAtLength((length * index) / count)
    const angle = index * 2.39996
    const radius = 23 + ((index * 13) % 52)
    const x = Math.cos(angle) * radius
    const y = Math.sin(angle) * radius * 0.67
    return {
      cx: point.x,
      cy: point.y,
      r: 0.45 + (index % 4) * 0.22,
      style: {
        '--spark-x': `${x}px`,
        '--spark-y': `${y}px`,
        '--spark-arc-x': `${x * 0.58 - y * 0.45}px`,
        '--spark-arc-y': `${y * 0.58 + x * 0.25}px`,
        '--spark-delay': `${(index % 7) * 13}ms`,
      },
    }
  })
})
</script>

<template>
  <svg
    class="infinity-mark"
    :class="{ 'mark-opening': opening, 'mark-reduced': reduced }"
    viewBox="0 0 120 80"
    aria-hidden="true"
    fill="none"
  >
    <defs>
      <linearGradient :id="id" x1="12" y1="18" x2="105" y2="63" gradientUnits="userSpaceOnUse">
        <stop stop-color="#67defa" />
        <stop offset=".44" stop-color="#5683f9" />
        <stop offset="1" stop-color="#ad75ef" />
      </linearGradient>
    </defs>
    <path class="ribbon-depth" :d="ribbon" />
    <path ref="path" class="ribbon-core" :d="ribbon" :stroke="`url(#${id})`" />
    <path
      class="ribbon-edge"
      d="M13 35C17 23 28 21 37 26C45 30 51 35 60 44C71 55 80 61 90 58M70 32C80 21 94 17 103 28"
    />
    <path v-if="opening" class="ribbon-current" :d="ribbon" pathLength="100" />
    <g v-if="opening" class="opening-particles">
      <circle v-for="(spark, index) in sparks" :key="index" v-bind="spark" />
    </g>
  </svg>
</template>

<style scoped>
.infinity-mark {
  display: block;
  width: 100%;
  height: auto;
  overflow: visible;
}
path {
  stroke-linecap: round;
  stroke-linejoin: round;
}
.ribbon-core {
  stroke-width: 12;
}
.ribbon-depth {
  transform: translateY(2px);
  stroke: #2d468d;
  stroke-width: 12;
}
.ribbon-edge {
  stroke: #f2fbff;
  stroke-width: 1.8;
  stroke-opacity: 0.62;
}
.ribbon-current,
.opening-particles {
  display: none;
}
@media (prefers-reduced-motion: no-preference) {
  .mark-opening .ribbon-current,
  .mark-opening .opening-particles {
    display: initial;
  }
  .mark-opening :is(.ribbon-core, .ribbon-depth, .ribbon-edge) {
    animation: ribbon-form var(--mark-reveal, 650ms) var(--ease-out, ease-out) both;
  }
  .ribbon-current {
    stroke: #effcff;
    stroke-width: 2.5;
    stroke-dasharray: 11 89;
    animation: ribbon-flow var(--mark-flow, 850ms) var(--mark-delay, 350ms) ease-in-out both;
  }
  .opening-particles circle {
    fill: #a9d9ff;
    animation: spark-align var(--mark-reveal, 650ms) var(--spark-delay) ease-out both;
  }
  .mark-reduced :is(.ribbon-current, .opening-particles) {
    display: none;
  }
  .mark-reduced :is(.ribbon-core, .ribbon-depth, .ribbon-edge) {
    animation: none;
  }
}
@keyframes ribbon-form {
  0%,
  36% {
    opacity: 0;
  }
  100% {
    opacity: 1;
  }
}
@keyframes ribbon-flow {
  from {
    stroke-dashoffset: 0;
    opacity: 0;
  }
  24%,
  65% {
    opacity: 0.82;
  }
  to {
    stroke-dashoffset: -100;
    opacity: 0;
  }
}
@keyframes spark-align {
  0% {
    transform: translate(var(--spark-x), var(--spark-y));
    opacity: 0;
  }
  22% {
    opacity: 0.95;
  }
  58% {
    transform: translate(var(--spark-arc-x), var(--spark-arc-y));
    opacity: 0.82;
  }
  88% {
    transform: translate(0, 0);
    opacity: 0.6;
  }
  100% {
    opacity: 0;
  }
}
</style>
