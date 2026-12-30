<script setup>
import { computed, ref, useId, onMounted, onBeforeUnmount } from 'vue'
const props = defineProps({ name: { type: String, default: 'Unbound' }, compact: Boolean })
const id = useId()
const scene = ref(null)
const visible = ref(true)
const foreground = ref(true)
let observer
const mark =
  'M160 90C132 114 119 134 92 134C65 134 48 115 48 90C48 65 65 46 92 46C119 46 136 67 160 90C184 113 201 134 228 134C255 134 272 115 272 90C272 65 255 46 228 46C201 46 184 67 160 90Z'
const active = computed(() => visible.value && foreground.value)
const syncVisibility = () => {
  foreground.value = !document.hidden
}
onMounted(() => {
  syncVisibility()
  document.addEventListener('visibilitychange', syncVisibility)
  if ('IntersectionObserver' in window) {
    observer = new IntersectionObserver(([entry]) => {
      visible.value = entry.isIntersecting
    })
    observer.observe(scene.value)
  }
})
onBeforeUnmount(() => {
  observer?.disconnect()
  document.removeEventListener('visibilitychange', syncVisibility)
})
</script>
<template>
  <div ref="scene" class="login-scene" :class="{ 'scene-live': active, 'scene-compact': compact }">
    <div class="scene-shadow" aria-hidden="true"></div>
    <div class="scene-content">
      <svg class="scene-mark" viewBox="0 0 320 180" fill="none" aria-hidden="true">
        <defs>
          <linearGradient
            :id="`${id}-ribbon`"
            x1="48"
            y1="46"
            x2="270"
            y2="134"
            gradientUnits="userSpaceOnUse"
          >
            <stop stop-color="#aeeaff" />
            <stop offset=".34" stop-color="#75bfff" />
            <stop offset=".72" stop-color="#3677cd" />
            <stop offset="1" stop-color="#a8dbff" />
          </linearGradient>
        </defs>
        <path
          :d="mark"
          stroke="#8ab8ec"
          stroke-opacity=".11"
          stroke-width="31"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
        <path
          :d="mark"
          stroke="#427abf"
          stroke-width="19"
          stroke-linecap="round"
          stroke-linejoin="round"
          transform="translate(0 4)"
        />
        <path
          :d="mark"
          :stroke="`url(#${id}-ribbon)`"
          stroke-width="19"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
        <path
          :d="mark"
          stroke="#ffffff"
          stroke-opacity=".64"
          stroke-width="2"
          transform="translate(0 -7)"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
        <path
          class="scene-halo"
          :d="mark"
          pathLength="100"
          stroke="#79cbff"
          stroke-width="12"
          stroke-linecap="round"
          stroke-dasharray="12 88"
        />
        <path
          class="scene-current"
          :d="mark"
          pathLength="100"
          stroke="#e6faff"
          stroke-width="3.5"
          stroke-linecap="round"
          stroke-dasharray="9 91"
        />
      </svg>
      <p class="scene-name">{{ props.name }}</p>
    </div>
  </div>
</template>
<style scoped>
.login-scene {
  position: relative;
  width: 100%;
  height: 100%;
  min-height: 420px;
  display: grid;
  place-items: center;
  isolation: isolate;
  background: transparent;
}
.scene-content {
  position: relative;
  z-index: 1;
  text-align: center;
  width: min(88%, 420px);
  padding: 18px;
}
.scene-mark {
  width: 100%;
  max-width: 330px;
  display: block;
  margin: auto;
  overflow: visible;
  filter: drop-shadow(0 10px 10px #3569af21);
  animation: sculpture-sway 6s ease-in-out infinite;
}
.scene-name {
  font-size: clamp(34px, 4.2vw, 58px);
  line-height: 1.1;
  font-weight: 650;
  color: inherit;
  letter-spacing: -0.065em;
  margin: 18px 0 0;
  overflow-wrap: anywhere;
  animation: wordmark-entry 900ms cubic-bezier(0.16, 1, 0.3, 1) both;
}
.scene-shadow {
  position: absolute;
  width: 55%;
  height: 22px;
  top: 60%;
  border-radius: 50%;
  background: radial-gradient(ellipse, #274b8521, transparent 72%);
  filter: blur(7px);
  animation: shadow-pulse 6s ease-in-out infinite;
  pointer-events: none;
}
.scene-mark path {
  animation: sculpture-morph 7s ease-in-out infinite;
}
.scene-mark .scene-current,
.scene-mark .scene-halo {
  animation:
    sculpture-morph 7s ease-in-out infinite,
    login-current 3.3s linear infinite;
}
.scene-halo {
  filter: blur(3px);
  opacity: 0.6;
}
.login-scene:not(.scene-live) :is(.scene-mark, .scene-mark path, .scene-name, .scene-shadow) {
  animation-play-state: paused;
}
.scene-compact {
  min-height: 0;
  height: auto;
  display: block;
  width: 100%;
}
.scene-compact .scene-shadow {
  display: none;
}
.scene-compact .scene-content {
  padding: 0;
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 12px;
  width: 100%;
}
.scene-compact .scene-mark {
  width: 62px;
  max-width: 62px;
  margin: 0;
  filter: none;
}
.scene-compact .scene-name {
  font-size: 25px;
  margin: 0;
  color: inherit;
  letter-spacing: -0.05em;
}
@keyframes login-current {
  to {
    stroke-dashoffset: -100;
  }
}
@keyframes sculpture-sway {
  0%,
  100% {
    transform: translateY(0) rotate(-5deg);
  }
  50% {
    transform: translateY(-12px) rotate(4deg);
  }
}
@keyframes sculpture-morph {
  0%,
  100% {
    d: path(
      'M160 90C132 114 119 134 92 134C65 134 48 115 48 90C48 65 65 46 92 46C119 46 136 67 160 90C184 113 201 134 228 134C255 134 272 115 272 90C272 65 255 46 228 46C201 46 184 67 160 90Z'
    );
  }
  50% {
    d: path(
      'M160 90C130 117 113 145 85 139C59 133 45 111 51 86C57 59 78 42 101 49C126 56 136 72 160 90C190 112 212 126 235 117C260 107 275 84 266 63C257 40 237 36 212 49C190 61 180 77 160 90Z'
    );
  }
}
@keyframes shadow-pulse {
  50% {
    transform: scaleX(0.8);
    opacity: 0.5;
  }
}
@keyframes wordmark-entry {
  from {
    opacity: 0;
    transform: translateY(12px);
    letter-spacing: 0.02em;
  }
  to {
    opacity: 1;
    transform: none;
    letter-spacing: -0.065em;
  }
}
@media (prefers-reduced-motion: reduce) {
  .scene-mark,
  .scene-mark path,
  .scene-name,
  .scene-shadow {
    animation: none !important;
  }
}
</style>
