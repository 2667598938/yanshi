<script setup>
import { computed, ref, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { BRAND, brandColorVars } from '../config/brand'
import InfinityMark from '../../shared/ui/InfinityMark.vue'

const props = defineProps({
  brand: { type: Object, default: () => BRAND },
  siteName: { type: String, default: '' },
})
const emit = defineEmits(['done'])
const visible = ref(true),
  leaving = ref(false),
  skipButton = ref(null)
const media = window.matchMedia?.('(prefers-reduced-motion: reduce)')
const reduced = ref(media?.matches ?? false)
const settings = props.brand.opening
const totalMs = Math.max(500, settings.durationMs)
const regularFadeMs = Math.min(totalMs, settings.fadeOutMs)
const ratio = totalMs / 1500
const exitMs = ref(reduced.value ? settings.reducedFadeMs : regularFadeMs)
// 动画开始前冻结完整名称；所有字符从一开始占位，不改变行的居中位置。
const name = ref(props.siteName.trim() || props.brand.name || props.brand.fallbackName)
let nameLocked = false,
  nameTimer
watch(
  () => props.siteName,
  (value) => {
    if (!nameLocked && value.trim()) name.value = value.trim()
  },
)
const characters = computed(() => Array.from(name.value))
const characterStep = computed(() =>
  Math.min(settings.characterStepMs, 450 / Math.max(1, characters.value.length - 1)),
)
const colors = computed(() => ({
  ...brandColorVars({ colors: settings.colors || props.brand.colors }),
  '--opening-exit-ms': `${exitMs.value}ms`,
  '--mark-reveal': `${650 * ratio}ms`,
  '--mark-delay': `${350 * ratio}ms`,
  '--mark-flow': `${850 * ratio}ms`,
}))
let fadeTimer,
  finishTimer,
  completed = false,
  restored = false
let previousOverflow, previousFocus, pageRoot, previousHidden, previousInert

function restorePage() {
  if (restored) return
  restored = true
  document.documentElement.classList.remove('brand-opening-active', 'brand-opening-leaving')
  document.documentElement.style.removeProperty('--brand-crossfade-ms')
  document.body.style.overflow = previousOverflow ?? ''
  if (pageRoot) {
    if (previousHidden === null) pageRoot.removeAttribute('aria-hidden')
    else pageRoot.setAttribute('aria-hidden', previousHidden)
    if (!previousInert) pageRoot.removeAttribute('inert')
  }
}
function complete() {
  if (completed) return
  completed = true
  clearTimeout(fadeTimer)
  clearTimeout(finishTimer)
  clearTimeout(nameTimer)
  restorePage()
  visible.value = false
  if (previousFocus?.isConnected && previousFocus !== document.body)
    previousFocus.focus?.({ preventScroll: true })
  else document.getElementById('main-content')?.focus({ preventScroll: true })
  emit('done')
}
function fade(duration = regularFadeMs) {
  if (completed) return
  if (leaving.value && exitMs.value <= duration) return
  clearTimeout(fadeTimer)
  clearTimeout(finishTimer)
  exitMs.value = duration
  leaving.value = true
  document.documentElement.style.setProperty('--brand-crossfade-ms', `${duration}ms`)
  document.documentElement.classList.add('brand-opening-leaving')
  finishTimer = setTimeout(complete, duration)
}
function skip() {
  fade(settings.skipFadeMs)
}
function schedule() {
  clearTimeout(fadeTimer)
  clearTimeout(finishTimer)
  const duration = reduced.value ? settings.reducedDurationMs : totalMs
  const fadeDuration = reduced.value ? settings.reducedFadeMs : regularFadeMs
  exitMs.value = fadeDuration
  fadeTimer = setTimeout(() => fade(fadeDuration), Math.max(0, duration - fadeDuration))
}
function motionChanged(event) {
  if (event.matches) reduced.value = true
  if (reduced.value && !completed) {
    if (leaving.value) fade(settings.reducedFadeMs)
    else schedule()
  }
}
function onKey(event) {
  if (completed) return
  if (event.key === 'Escape') {
    event.preventDefault()
    skip()
  }
  if (event.key === 'Tab') {
    event.preventDefault()
    skipButton.value?.focus({ preventScroll: true })
  }
}
function onVisibility() {
  if (document.visibilityState === 'hidden') complete()
}
onMounted(async () => {
  previousOverflow = document.body.style.overflow
  previousFocus = document.activeElement
  pageRoot = document.getElementById('app')
  previousHidden = pageRoot?.getAttribute('aria-hidden') ?? null
  previousInert = pageRoot?.hasAttribute('inert') ?? false
  pageRoot?.setAttribute('inert', '')
  pageRoot?.setAttribute('aria-hidden', 'true')
  document.body.style.overflow = 'hidden'
  document.documentElement.style.setProperty('--brand-crossfade-ms', `${exitMs.value}ms`)
  document.documentElement.classList.add('brand-opening-active')
  media?.addEventListener('change', motionChanged)
  document.addEventListener('keydown', onKey)
  document.addEventListener('visibilitychange', onVisibility)
  schedule()
  nameTimer = setTimeout(() => {
    nameLocked = true
  }, 600 * ratio)
  await nextTick()
  if (!completed) skipButton.value?.focus({ preventScroll: true })
})
onBeforeUnmount(() => {
  clearTimeout(fadeTimer)
  clearTimeout(finishTimer)
  clearTimeout(nameTimer)
  media?.removeEventListener('change', motionChanged)
  document.removeEventListener('keydown', onKey)
  document.removeEventListener('visibilitychange', onVisibility)
  restorePage()
})
</script>

<template>
  <Teleport to="body">
    <section
      v-if="visible"
      class="brand-opening"
      :class="{ 'is-leaving': leaving, 'is-reduced': reduced }"
      :style="colors"
      role="dialog"
      aria-modal="true"
      aria-labelledby="opening-name"
    >
      <button ref="skipButton" class="opening-skip" type="button" @click="skip">跳过动画</button>
      <div class="opening-content">
        <div class="opening-logo">
          <InfinityMark opening :reduced="reduced" :particles="settings.particleCount" />
        </div>
        <h1 id="opening-name" class="opening-name" :aria-label="name">
          <span
            v-for="(character, index) in characters"
            :key="index"
            aria-hidden="true"
            :style="{ animationDelay: `${(600 + index * characterStep) * ratio}ms` }"
            >{{ character }}</span
          >
        </h1>
        <p class="opening-tagline">{{ brand.tagline }}</p>
      </div>
    </section>
  </Teleport>
</template>

<style scoped>
.brand-opening {
  position: fixed;
  inset: 0;
  z-index: 10000;
  display: grid;
  place-items: center;
  width: 100%;
  height: 100%;
  min-height: 100dvh;
  padding: max(64px, env(safe-area-inset-top)) max(24px, env(safe-area-inset-right))
    max(24px, env(safe-area-inset-bottom)) max(24px, env(safe-area-inset-left));
  overflow: hidden;
  background: radial-gradient(ellipse at 50% 42%, var(--brand-wash), var(--brand-background) 70%);
  color: var(--brand-title);
  transition: opacity var(--opening-exit-ms) var(--ease-smooth, ease-out);
}
.brand-opening.is-leaving {
  opacity: 0;
}
.opening-skip {
  position: absolute;
  top: max(16px, env(safe-area-inset-top));
  right: max(20px, env(safe-area-inset-right));
  min-height: 44px;
  padding-inline: 16px;
  border: 1px solid #8097cf77;
  border-radius: 24px;
  background: var(--brand-background);
  color: var(--brand-title);
  cursor: pointer;
}
.opening-skip:focus-visible {
  outline: 2px solid var(--brand-accent);
  outline-offset: 4px;
}
.opening-content {
  width: min(100%, 620px);
  min-width: 0;
  text-align: center;
}
.opening-logo {
  position: relative;
  width: clamp(100px, 24vw, 172px);
  margin: 0 auto 12px;
}
.opening-name {
  margin: 0;
  font-size: clamp(30px, 6vw, 54px);
  font-weight: 650;
  line-height: 1.16;
  letter-spacing: -0.045em;
  overflow-wrap: anywhere;
}
.opening-name span {
  display: inline-block;
  white-space: pre-wrap;
}
.opening-tagline {
  margin: 14px 0 0;
  color: var(--brand-secondary);
  font-size: clamp(13px, 2vw, 16px);
}
@media (prefers-reduced-motion: no-preference) {
  .opening-name span,
  .opening-tagline {
    animation: name-inscribe 240ms var(--ease-out, ease-out) both;
  }
  .opening-tagline {
    animation-delay: 800ms;
  }
  .is-reduced :is(.opening-name span, .opening-tagline) {
    animation: none;
  }
}
.is-reduced :deep(.opening-particles) {
  display: none;
}
@keyframes name-inscribe {
  from {
    opacity: 0;
    transform: translateY(6px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}
@media (max-height: 350px) {
  .opening-logo {
    width: 86px;
  }
}
</style>
