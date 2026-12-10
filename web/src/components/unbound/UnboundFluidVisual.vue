<script setup>
import { ref, onMounted, onBeforeUnmount, watch, computed } from 'vue'
import { createFluidRenderer } from './approvedFluidRenderer.mjs'
import {
  createParticleField,
  drawGeminiParticles,
  particleProfile,
  particleStateForMode,
  resolveParticleCount,
  stepParticles,
} from './geminiParticles.mjs'

// `particleState` lets callers bind real business states that share a fluid
// mode (e.g. listening vs idle, blocked vs idle); it defaults to the state
// implied by `mode`. `muted` dims the whole visual for unavailable states.
const props = defineProps({
  mode: { type: Number, default: 0 },
  compact: Boolean,
  particleState: { type: String, default: '' },
  dark: { type: Boolean, default: undefined },
  muted: Boolean,
})
const canvas = ref(null)
const ready = ref(false)
const state = computed(() => props.particleState || particleStateForMode(props.mode))
let engine, frame = 0, changed = 0, last = -Infinity, lastStep = 0
let media, darkMedia, observer, visible = true
let particles = [], pointer = null, pointerClient = null, pointerAt = 0

function rebuildParticles() {
  const el = canvas.value
  const rect = el?.getBoundingClientRect?.()
  const count = resolveParticleCount({
    width: rect?.width || (props.compact ? 65 : 430),
    height: rect?.height || (props.compact ? 43 : 255),
    dpr: window.devicePixelRatio || 1,
    compact: props.compact,
    hardwareConcurrency: navigator.hardwareConcurrency || 8,
    deviceMemory: navigator.deviceMemory,
    saveData: !!navigator.connection?.saveData,
    reducedMotion: !!media?.matches,
  })
  if (count !== particles.length) particles = createParticleField(count)
}

function currentPointer(now) {
  if (!pointerClient || now - pointerAt > 1400 || media?.matches) return null
  const rect = canvas.value?.getBoundingClientRect()
  if (!rect?.width) return null
  // Respond only near the visual (slightly expanded), never page-wide.
  const x = (pointerClient.x - rect.left) / rect.width
  const y = (pointerClient.y - rect.top) / rect.height
  if (x < -0.25 || x > 1.25 || y < -0.35 || y > 1.35) return null
  const fade = Math.min(1, (1400 - (now - pointerAt)) / 500)
  pointer = { x, y, strength: fade }
  return pointer
}

function paint(now) {
  if (!engine || document.hidden || !visible) return
  const profile = particleProfile(state.value)
  const dark = props.dark ?? !!darkMedia?.matches
  const ctx = canvas.value?.getContext('2d')
  if (media?.matches) {
    // Reduced motion: one static frame (fluid + still particles), no rAF loop.
    try {
      engine.render(0, 5)
      if (ctx) drawGeminiParticles(ctx, particles, { width: 720, height: 480, time: 2.4, profile, dark })
      ready.value = true
    } catch { ready.value = false; engine.dispose(); engine = null }
    return
  }
  if (now - last >= 1000 / profile.fps) {
    try {
      engine.render(now / 1000, (now - changed) / 1000)
      const dt = lastStep ? (now - lastStep) / 1000 : 1 / profile.fps
      const activePointer = currentPointer(now)
      stepParticles(particles, dt, profile, now / 1000, activePointer)
      if (ctx) {
        drawGeminiParticles(ctx, particles, {
          width: 720, height: 480, time: now / 1000, profile, dark, pointer: activePointer,
        })
      }
      ready.value = true; last = now; lastStep = now
    } catch { ready.value = false; engine.dispose(); engine = null; return }
  }
  frame = requestAnimationFrame(paint)
}
function suspend() { cancelAnimationFrame(frame); frame = 0; lastStep = 0 }
function resume() {
  suspend()
  if (!engine || document.hidden || !visible) return
  frame = requestAnimationFrame(paint)
}
function onPointerMove(event) {
  pointerClient = { x: event.clientX, y: event.clientY }
  pointerAt = performance.now()
}
function onPointerLeave() { pointerClient = null; pointer = null }
function onResize() { rebuildParticles() }
function onMotionChange() { rebuildParticles(); resume() }

watch(() => props.mode, n => {
  if (!engine) return
  try { engine.setMode(n); changed = performance.now(); last = -Infinity; resume() }
  catch { ready.value = false; suspend(); engine.dispose(); engine = null }
})
watch(state, () => { last = -Infinity; resume() })
watch(() => props.dark, () => { last = -Infinity; resume() })

onMounted(() => {
  try {
    const ctx = canvas.value?.getContext('2d')
    if (!ctx) return
    engine = createFluidRenderer(ctx, canvas.value)
    engine.setMode(props.mode)
    changed = performance.now()
    media = window.matchMedia?.('(prefers-reduced-motion: reduce)')
    darkMedia = window.matchMedia?.('(prefers-color-scheme: dark)')
    rebuildParticles()
    media?.addEventListener?.('change', onMotionChange)
    darkMedia?.addEventListener?.('change', resume)
    document.addEventListener('visibilitychange', resume)
    window.addEventListener('pointermove', onPointerMove, { passive: true })
    window.addEventListener('pointerdown', onPointerMove, { passive: true })
    document.documentElement.addEventListener('pointerleave', onPointerLeave)
    window.addEventListener('blur', onPointerLeave)
    window.addEventListener('resize', onResize, { passive: true })
    if ('IntersectionObserver' in window) {
      observer = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; resume() })
      observer.observe(canvas.value)
    }
    resume()
  } catch { ready.value = false; suspend() }
})
onBeforeUnmount(() => {
  suspend(); observer?.disconnect()
  media?.removeEventListener?.('change', onMotionChange)
  darkMedia?.removeEventListener?.('change', resume)
  document.removeEventListener('visibilitychange', resume)
  window.removeEventListener('pointermove', onPointerMove)
  window.removeEventListener('pointerdown', onPointerMove)
  document.documentElement.removeEventListener('pointerleave', onPointerLeave)
  window.removeEventListener('blur', onPointerLeave)
  window.removeEventListener('resize', onResize)
  engine?.dispose(); engine = null; particles = []; pointer = null; pointerClient = null
})
</script>
<template>
  <div class="unbound-fluid-visual" :class="{ compact, muted }" aria-hidden="true">
    <svg v-if="!ready" viewBox="0 0 240 140" class="fallback" fill="none">
      <path d="M30 70C30 20 79 20 120 70S210 120 210 70S161 20 120 70S30 120 30 70Z" stroke="#8ab8f4" stroke-width="18" stroke-linecap="round" opacity=".8" />
    </svg>
    <canvas ref="canvas" width="720" height="480" :style="{ opacity: ready ? (muted ? 0.55 : 1) : 0 }" />
  </div>
</template>
<style scoped>
.unbound-fluid-visual { position: relative; width: min(100%, 430px); height: clamp(160px, 30vw, 255px); margin: 0 auto; flex-shrink: 0; pointer-events: none; }
.unbound-fluid-visual canvas, .fallback { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; }
.unbound-fluid-visual.compact { width: 65px; height: 43px; margin: 0; }
.unbound-fluid-visual.muted canvas, .unbound-fluid-visual.muted .fallback { filter: saturate(.3); } .unbound-fluid-visual.muted .fallback { opacity: .55; }
</style>
