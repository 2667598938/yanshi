<script setup>
import { ref, onMounted, onBeforeUnmount, watch } from 'vue'
import { createFluidRenderer } from './approvedFluidRenderer.mjs'
const props = defineProps({ mode: { type: Number, default: 0 }, compact: Boolean })
const canvas = ref(null)
const ready = ref(false)
let engine,
  frame = 0,
  changed = 0,
  last = -Infinity,
  media,
  observer,
  visible = true
function paint(now) {
  if (!engine || document.hidden || !visible) return
  if (media?.matches) {
    try {
      engine.render(0, 5)
      ready.value = true
    } catch {
      ready.value = false
      engine.dispose()
      engine = null
    }
    return
  }
  // Cap the approved 80-strand ribbon at 30 fps; preserve the exact drawing geometry.
  if (now - last >= 1000 / 30) {
    try {
      engine.render(now / 1000, (now - changed) / 1000)
      ready.value = true
      last = now
    } catch {
      ready.value = false
      engine.dispose()
      engine = null
      return
    }
  }
  frame = requestAnimationFrame(paint)
}
function suspend() {
  cancelAnimationFrame(frame)
  frame = 0
}
function resume() {
  suspend()
  if (!engine || document.hidden || !visible) return
  frame = requestAnimationFrame(paint)
}
watch(
  () => props.mode,
  (n) => {
    if (!engine) return
    try {
      engine.setMode(n)
      changed = performance.now()
      last = -Infinity
      resume()
    } catch {
      ready.value = false
      suspend()
      engine.dispose()
      engine = null
    }
  },
)
onMounted(() => {
  try {
    const ctx = canvas.value?.getContext('2d')
    if (!ctx) return
    engine = createFluidRenderer(ctx, canvas.value)
    engine.setMode(props.mode)
    changed = performance.now()
    media = window.matchMedia?.('(prefers-reduced-motion: reduce)')
    media?.addEventListener?.('change', resume)
    document.addEventListener('visibilitychange', resume)
    if ('IntersectionObserver' in window) {
      observer = new IntersectionObserver(([entry]) => {
        visible = entry.isIntersecting
        resume()
      })
      observer.observe(canvas.value)
    }
    resume()
  } catch {
    ready.value = false
    suspend()
  }
})
onBeforeUnmount(() => {
  suspend()
  observer?.disconnect()
  media?.removeEventListener?.('change', resume)
  document.removeEventListener('visibilitychange', resume)
  engine?.dispose()
  engine = null
})
</script>
<template>
  <div class="unbound-fluid-visual" :class="{ compact }" aria-hidden="true">
    <svg v-if="!ready" viewBox="0 0 240 140" class="fallback" fill="none">
      <path
        d="M30 70C30 20 79 20 120 70S210 120 210 70S161 20 120 70S30 120 30 70Z"
        stroke="#8ab8f4"
        stroke-width="18"
        stroke-linecap="round"
        opacity=".8"
      />
    </svg>
    <canvas ref="canvas" width="720" height="480" :style="{ opacity: ready ? 1 : 0 }" />
  </div>
</template>
<style scoped>
.unbound-fluid-visual {
  position: relative;
  width: min(100%, 430px);
  height: clamp(160px, 30vw, 255px);
  margin: 0 auto;
  flex-shrink: 0;
  pointer-events: none;
}
.unbound-fluid-visual canvas,
.fallback {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: contain;
}
.unbound-fluid-visual.compact {
  width: 65px;
  height: 43px;
  margin: 0;
}
</style>
