<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Pause, Play, RotateCcw, Search, SkipBack, SkipForward } from 'lucide-vue-next'
import FocusObject from '../features/study/components/FocusObject.vue'
import { fmtClock } from '../shared/utils/date'
import { focusAssets } from './assets'

const ACTIVE_MS = 7200
const TOTAL_MS = 8000
const FRAME_MS = 1000 / 60
const query = ref('')
const asset = ref(focusAssets[0])
const time = ref(0)
const playing = ref(false)
const loop = ref(false)
const rate = ref(1)
const theme = ref('auto')
const size = ref('100%')
const reduce = ref(false)
const phaseOverride = ref('auto')
const stage = ref(null)
const diagnostics = ref(null)
const assets = computed(() => {
  const term = query.value.trim().toLowerCase()
  return focusAssets.filter(({ name, id, kind }) =>
    [name, id, kind, '专注计时'].some((value) => value.toLowerCase().includes(term)),
  )
})
const motionTime = computed(() => {
  if (phaseOverride.value === 'running') return Math.min(time.value, ACTIVE_MS - 1)
  if (phaseOverride.value === 'ending') return Math.max(time.value, ACTIVE_MS)
  return time.value
})
const progress = computed(() => Math.min(motionTime.value / ACTIVE_MS, 1))
const elapsed = computed(() => progress.value * asset.value.seconds)
const lastPhase = computed(() => (asset.value.kind === 'rest' ? 'restReady' : 'settling'))
const phase = computed(() => {
  if (motionTime.value >= ACTIVE_MS) return lastPhase.value
  return asset.value.kind === 'rest' ? 'resting' : 'focusing'
})
const clock = computed(() => {
  const seconds =
    asset.value.kind === 'stopwatch'
      ? Math.floor(elapsed.value)
      : Math.ceil(asset.value.seconds - elapsed.value)
  return fmtClock(seconds)
})

let frameId
let lastFrame
let frameGaps = []
let longTasks = 0
let longTaskObserver
let stageObserver
let stageInView = true
let motionPreference
let sampling = false

function applyTime() {
  if (reduce.value || !stage.value) return
  for (const animation of stage.value.getAnimations({ subtree: true })) {
    const settling = asset.value.ending.some(
      (name) => animation.animationName === name || animation.animationName?.startsWith(`${name}-`),
    )
    animation.currentTime = settling
      ? Math.max(0, motionTime.value - ACTIVE_MS)
      : Math.min(motionTime.value, ACTIVE_MS)
  }
}

watch([motionTime, asset, phase, reduce], applyTime, { flush: 'post' })

function tick(timestamp) {
  if (!stageInView) {
    frameId = requestAnimationFrame(tick)
    return
  }
  if (lastFrame !== undefined) {
    const gap = timestamp - lastFrame
    if (sampling && frameGaps.length < 600) frameGaps.push(gap)
    const next = time.value + gap * rate.value
    if (next >= TOTAL_MS && !loop.value) {
      time.value = TOTAL_MS
      stop()
      return
    }
    time.value = next % TOTAL_MS
  }
  lastFrame = timestamp
  frameId = requestAnimationFrame(tick)
}

function stop() {
  cancelAnimationFrame(frameId)
  lastFrame = undefined
  playing.value = false
  if (!sampling) return
  const sorted = frameGaps.toSorted((a, b) => a - b)
  diagnostics.value = sorted.length
    ? {
        count: sorted.length,
        fps: 1000 / (sorted.reduce((sum, gap) => sum + gap, 0) / sorted.length),
        p95: sorted[Math.ceil(sorted.length * 0.95) - 1],
        slow: sorted.filter((gap) => gap > 25).length,
        long: longTaskObserver ? longTasks + longTaskObserver.takeRecords().length : null,
        heap: performance.memory ? performance.memory.usedJSHeapSize / 1048576 : null,
      }
    : null
  longTaskObserver?.disconnect()
  longTaskObserver = undefined
  sampling = false
}

function play() {
  if (playing.value) return
  if (time.value >= TOTAL_MS) time.value = 0
  if (!stageInView) stage.value?.scrollIntoView({ block: 'nearest', behavior: 'instant' })
  playing.value = true
  frameId = requestAnimationFrame(tick)
}

function measure() {
  stop()
  loop.value = false
  phaseOverride.value = 'auto'
  time.value = 0
  frameGaps = []
  longTasks = 0
  diagnostics.value = null
  if (globalThis.PerformanceObserver?.supportedEntryTypes?.includes('longtask')) {
    longTaskObserver = new PerformanceObserver((list) => {
      longTasks += list.getEntries().length
    })
    longTaskObserver.observe({ type: 'longtask' })
  }
  sampling = true
  play()
}

function scrub(value) {
  stop()
  phaseOverride.value = 'auto'
  time.value = Math.min(TOTAL_MS, Math.max(0, value))
}

function replay() {
  scrub(0)
  play()
}

function selectAsset(current) {
  scrub(0)
  asset.value = current
}

function changePhase() {
  stop()
  if (phaseOverride.value === 'ending') time.value = ACTIVE_MS
  else if (phaseOverride.value === 'running' && time.value >= ACTIVE_MS) time.value = 0
}

function onVisibility() {
  if (document.hidden) stop()
}

onMounted(() => {
  document.addEventListener('visibilitychange', onVisibility)
  motionPreference = window.matchMedia('(prefers-reduced-motion: reduce)')
  motionPreference.addEventListener('change', applyTime)
  if (window.IntersectionObserver) {
    stageObserver = new IntersectionObserver(([entry]) => {
      stageInView = entry.isIntersecting
      if (!stageInView && playing.value) stop()
    })
    stageObserver.observe(stage.value)
  }
  applyTime()
})

onBeforeUnmount(() => {
  stop()
  stageObserver?.disconnect()
  motionPreference?.removeEventListener('change', applyTime)
  document.removeEventListener('visibilitychange', onVisibility)
})
</script>

<template>
  <div class="studio-shell" :data-theme="theme" :class="{ 'reduce-motion': reduce }">
    <header class="studio-top">
      <div class="studio-brand">
        <img src="/brand/unbound.svg" alt="" width="34" height="34" /> Unbound
      </div>
      <span class="studio-isolation">独立验收 · 隔离演示数据</span>
    </header>
    <main class="studio-layout">
      <aside class="studio-library" aria-labelledby="asset-title">
        <h1 id="asset-title">Motion Studio</h1>
        <label class="studio-search">
          <Search :size="16" aria-hidden="true" />
          <input v-model="query" type="search" placeholder="搜索动画" aria-label="搜索动画" />
        </label>
        <h2>专注计时</h2>
        <ul v-if="assets.length">
          <li v-for="item in assets" :key="item.id">
            <button type="button" :aria-pressed="asset.id === item.id" @click="selectAsset(item)">
              {{ item.name }}<small>{{ item.id }}</small>
            </button>
          </li>
        </ul>
        <p v-else role="status">没有匹配的动画</p>
      </aside>

      <section class="studio-workbench" aria-labelledby="preview-title">
        <header class="workbench-header">
          <div>
            <small>{{ asset.id }}</small>
            <h2 id="preview-title">{{ asset.name }}</h2>
          </div>
          <div class="studio-options">
            <label
              >主题
              <select v-model="theme">
                <option value="auto">跟随系统</option>
                <option value="light">浅色</option>
                <option value="dark">深色</option>
              </select>
            </label>
            <label
              >宽度
              <select v-model="size">
                <option value="100%">适应窗口</option>
                <option value="768px">平板</option>
                <option value="390px">手机</option>
                <option value="360px">窄屏</option>
              </select>
            </label>
            <label class="studio-check"
              ><input v-model="reduce" type="checkbox" /> 减少动态效果</label
            >
          </div>
        </header>

        <div ref="stage" class="studio-stage" :style="{ width: size }">
          <FocusObject
            :key="asset.kind"
            :kind="asset.kind"
            :time="clock"
            :phase="phase"
            :progress="progress"
            :elapsed="elapsed"
            :urgent="asset.kind === 'mock' && asset.seconds - elapsed <= 300"
          />
        </div>

        <div class="studio-timeline">
          <label class="timeline-scrub">
            <span
              >时间轴
              <span class="timeline-time" aria-hidden="true"
                >{{ (time / 1000).toFixed(2) }} / 8.00 秒</span
              ></span
            >
            <input
              aria-label="时间轴"
              type="range"
              :value="time"
              :aria-valuetext="`${(time / 1000).toFixed(2)} 秒，共 8 秒`"
              min="0"
              :max="TOTAL_MS"
              step="any"
              @input="scrub(Number($event.target.value))"
            />
          </label>
          <div v-for="(track, index) in asset.tracks" :key="track" class="studio-track">
            <span>{{ track }}</span>
            <div aria-hidden="true">
              <i :class="{ ending: index === 1 }"></i>
              <b :style="{ left: `${(time / TOTAL_MS) * 100}%` }"></b>
            </div>
          </div>
          <div class="studio-marks">
            <button type="button" @click="scrub(0)">起点 · 0 秒</button>
            <button type="button" @click="scrub(ACTIVE_MS)">结算 · 7.2 秒</button>
            <button type="button" @click="scrub(TOTAL_MS)">终点 · 8 秒</button>
          </div>
          <div class="studio-controls">
            <button class="studio-play" type="button" @click="playing ? stop() : play()">
              <Pause v-if="playing" :size="16" aria-hidden="true" /><Play
                v-else
                :size="16"
                aria-hidden="true"
              />
              {{ playing ? '暂停' : '播放' }}
            </button>
            <button type="button" @click="replay" aria-label="重播">
              <RotateCcw :size="16" aria-hidden="true" />
            </button>
            <button type="button" @click="scrub(time - FRAME_MS)" aria-label="上一帧">
              <SkipBack :size="16" aria-hidden="true" />
            </button>
            <button type="button" @click="scrub(time + FRAME_MS)" aria-label="下一帧">
              <SkipForward :size="16" aria-hidden="true" />
            </button>
            <label
              >速度
              <select v-model.number="rate">
                <option :value="0.25">0.25×</option>
                <option :value="0.5">0.5×</option>
                <option :value="1">1×</option>
                <option :value="2">2×</option>
              </select>
            </label>
            <label
              >状态
              <select v-model="phaseOverride" @change="changePhase">
                <option value="auto">沿时间轴</option>
                <option value="running">进行中</option>
                <option value="ending">结算</option>
              </select>
            </label>
            <label class="studio-check"><input v-model="loop" type="checkbox" /> 循环</label>
          </div>
        </div>
        <div class="studio-diagnostics">
          <button type="button" @click="measure">采样本次播放</button>
          <p v-if="diagnostics" role="status">
            {{ diagnostics.count }} 帧间隔 · 平均 {{ diagnostics.fps.toFixed(1) }} FPS · P95
            {{ diagnostics.p95.toFixed(1) }} ms · 超过 25 ms {{ diagnostics.slow }} 次 · 长任务
            {{ diagnostics.long ?? '不可用' }} · JS 堆
            {{ diagnostics.heap === null ? '不可用' : `${diagnostics.heap.toFixed(1)} MiB` }}
          </p>
        </div>
      </section>
    </main>
  </div>
</template>

<style src="./studio.css"></style>
