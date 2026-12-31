<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ArrowRight, Smartphone, Sparkles, Vibrate, X } from 'lucide-vue-next'
import { useClockStore } from '../../stores/clock'
import { useSubjectsStore } from '../../stores/subjects'
import { useTasksStore } from '../../stores/tasks'
import { useTimerStore } from '../../stores/timer'
import { useVisualMotion } from '../../composables/useVisualMotion'
import FocusDialog from '../FocusDialog.vue'
import { collectAchievements, amount, recentEntries } from './collection'
import { mountPile } from './pile'
import { useTilt } from './useTilt'

const timer = useTimerStore()
const tasks = useTasksStore()
const subjects = useSubjectsStore()
const clock = useClockStore()
const stage = ref(null)
const detailHead = ref(null)
const selectedId = ref('')
const wall = computed(() => collectAchievements(timer, tasks.list, clock.today))
const unlocked = computed(() => wall.value.filter((item) => item.count > 0))
const hero = computed(() => unlocked.value[0]?.tile ?? 0)
const selected = computed(() => wall.value.find((item) => item.id === selectedId.value))
const entries = computed(() => recentEntries(selected.value, (id) => subjects.nameOf(id)))
const motion = useVisualMotion(stage, () => true)
const canMove = computed(() => motion.value && !selectedId.value)
let pile
let swipe
let closing = false
const { supported, active, pending, toggle } = useTilt(canMove, (x) => pile?.setSlope(x))

function setupPile() {
  pile?.destroy()
  pile = mountPile(stage.value, hero.value, canMove.value)
}
onMounted(setupPile)
watch(hero, setupPile, { flush: 'post' })
watch(canMove, (value) => pile?.setPlaying(value))
onBeforeUnmount(() => pile?.destroy())

function sprite(index) {
  return {
    backgroundPosition: ((index % 4) * 100) / 3 + '% ' + (Math.floor(index / 4) * 100) / 3 + '%',
  }
}

function view(item, e) {
  if (pile?.allowClick(e) !== false) selectedId.value = item.id
}

async function dismiss() {
  if (closing) return
  closing = true
  swipe = null
  const panel = detailHead.value?.closest('dialog')
  if (panel?.animate && window.matchMedia?.('(prefers-reduced-motion: no-preference)').matches) {
    const slide = panel.animate(
      [{ translate: panel.style.translate || '0 0' }, { translate: '0 100%' }],
      {
        duration: 175,
        easing: 'ease-in',
        fill: 'forwards',
      },
    )
    await slide.finished.catch(() => {})
  }
  selectedId.value = ''
  closing = false
}

function startSwipe(e) {
  if (!e.isPrimary || e.button !== 0 || closing) return
  swipe = { id: e.pointerId, y: e.clientY, panel: e.currentTarget.closest('dialog') }
  e.currentTarget.setPointerCapture(e.pointerId)
}

function moveSwipe(e) {
  if (swipe?.id !== e.pointerId || !motion.value) return
  swipe.panel.style.translate = '0 ' + Math.max(0, e.clientY - swipe.y) + 'px'
}

function endSwipe(e) {
  if (swipe?.id !== e.pointerId) return
  if (e.type === 'pointerup' && e.clientY - swipe.y > 45) dismiss()
  else swipe.panel.style.translate = ''
  swipe = null
}
</script>

<template>
  <section class="collection" aria-label="学习成就收藏墙">
    <div
      ref="stage"
      class="pile"
      :class="{ playable: canMove }"
      @pointermove="pile?.move($event)"
      @pointerup="pile?.end($event)"
      @pointercancel="pile?.end($event)"
      @lostpointercapture="pile?.end($event)"
    >
      <button
        v-for="item in wall"
        :key="item.id"
        type="button"
        class="sticker"
        :class="{ featured: item.tile === hero, preview: !item.count }"
        :data-sticker="item.id"
        :aria-label="
          item.title + '，' + (item.count ? item.metric + ' ' + amount(item) : '待点亮，查看条件')
        "
        aria-haspopup="dialog"
        @pointerdown="pile?.start($event, item.tile)"
        @click="view(item, $event)"
      >
        <span class="art" :style="sprite(item.tile)" aria-hidden="true"></span>
        <b
          v-if="item.tile === hero && item.count && item.id !== 'cat'"
          aria-hidden="true"
          class="multiple"
        >
          ×{{ item.count > 999 ? '999+' : item.count }}
        </b>
      </button>
      <span v-for="n in 6" :key="n" data-confetti aria-hidden="true"></span>
    </div>
    <div class="collection-strip">
      <div>
        <h2><Sparkles :size="16" aria-hidden="true" />学习成就收藏墙</h2>
        <p aria-live="polite">已点亮 {{ unlocked.length }} / {{ wall.length }} · 轻点看详情</p>
      </div>
      <div v-show="motion" class="motion-controls">
        <button
          v-if="supported"
          type="button"
          class="tilt"
          :aria-pressed="active"
          :disabled="pending"
          aria-label="倾斜手机控制重力"
          title="倾斜手机控制重力"
          @click="toggle"
        >
          <Smartphone :size="17" aria-hidden="true" />
        </button>
        <button type="button" class="shake" aria-label="晃一晃" @click="pile?.toss()">
          <Vibrate :size="17" aria-hidden="true" /><span>晃一晃</span>
        </button>
      </div>
    </div>

    <FocusDialog
      v-if="selected"
      class="achievement-detail"
      :label="selected.title"
      @dismiss="dismiss"
    >
      <button
        class="close-detail"
        type="button"
        aria-label="关闭成就详情"
        autofocus
        @click="dismiss"
      >
        <X :size="19" />
      </button>
      <div
        ref="detailHead"
        class="detail-head"
        @pointerdown="startSwipe"
        @pointermove="moveSwipe"
        @pointerup="endSwipe"
        @pointercancel="endSwipe"
        @lostpointercapture="endSwipe"
      >
        <div class="portrait" aria-hidden="true">
          <span class="art" :style="sprite(selected.tile)"></span>
          <b v-if="selected.count && selected.id !== 'cat'" class="multiple"
            >×{{ selected.count }}</b
          >
        </div>
        <h2>{{ selected.title }}</h2>
        <p v-if="selected.count">{{ selected.metric }} {{ amount(selected) }}</p>
        <p v-else>待点亮 · {{ selected.metric }}</p>
      </div>
      <ul v-if="selected.count" class="entries" aria-label="相关学习记录">
        <li v-for="entry in entries" :key="entry.id">
          <span class="entry-art art" :style="sprite(selected.tile)" aria-hidden="true"></span>
          <div>
            <strong>{{ entry.title }}</strong><small v-if="entry.date">{{ entry.date }}</small>
          </div>
          <span class="result">{{ entry.result }}</span>
        </li>
      </ul>
      <p v-else class="condition">{{ selected.hint }}</p>
      <router-link
        class="more"
        :to="selected.id === 'books' ? '/tasks' : selected.count ? '/stats' : '/focus'"
        @click="dismiss"
      >
        {{ selected.id === 'books' ? '查看任务清单' : selected.count ? '查看完整统计' : '去专注' }}
        <ArrowRight :size="16" aria-hidden="true" />
      </router-link>
    </FocusDialog>
  </section>
</template>

<style scoped>
.collection {
  container-type: inline-size;
  position: relative;
  isolation: isolate;
}
.collection::before {
  content: '';
  position: absolute;
  z-index: -1;
  inset: -64px 0 0;
  background: radial-gradient(circle, #fff9 1.2px, transparent 1.6px) 0 0 / 12px 12px;
  mask-image: linear-gradient(165deg, transparent 14%, #0008 30%, transparent 54%);
  pointer-events: none;
}
.pile {
  position: relative;
  height: clamp(176px, 51cqi, 234px);
  margin: 4px 6px 3px;
  touch-action: pan-y;
  user-select: none;
  -webkit-user-select: none;
  -webkit-touch-callout: none;
}
.sticker,
[data-confetti] {
  display: block;
  position: absolute;
  left: 0;
  top: 0;
  width: var(--diameter, 0);
  height: var(--diameter, 0);
}
[data-confetti] {
  pointer-events: none;
  background: #ffd857;
  clip-path: polygon(50% 0, 65% 35%, 100% 50%, 65% 65%, 50% 100%, 35% 65%, 0 50%, 35% 35%);
}
[data-confetti]:nth-of-type(3n + 2) {
  background: #a9ec61;
  clip-path: circle(37%);
}
[data-confetti]:nth-of-type(3n) {
  background: #ff9ed5;
  clip-path: inset(15% round 2px);
}
.sticker {
  padding: 0;
  border-radius: 50%;
  border: 0;
  background: none;
  transition: none;
  cursor: pointer;
}
.playable .sticker {
  touch-action: none;
  cursor: grab;
}
.sticker.featured {
  z-index: 1;
}
.sticker.held {
  z-index: 2;
  cursor: grabbing;
}
.art {
  display: block;
  width: 100%;
  height: 100%;
  background: url('../../assets/study-stickers.webp') no-repeat;
  background-size: 400% 400%;
  pointer-events: none;
  filter: drop-shadow(0 1px 1px #48234324);
}
.preview:not(.featured) .art {
  opacity: 0.72;
  filter: saturate(0.65);
}
.held .art {
  filter: drop-shadow(0 5px 4px #48234338);
  scale: 1.06;
}
.multiple {
  position: absolute;
  bottom: 0;
  right: 5%;
  font: 900 22px/1 var(--font-number);
  color: #16121d;
  letter-spacing: -1px;
  -webkit-text-stroke: 4px white;
  paint-order: stroke fill;
  pointer-events: none;
}
.collection-strip {
  position: relative;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 4px;
  padding: 13px var(--gutter);
  border-radius: 19px 19px 0 0;
  border-bottom: 1px solid var(--line);
  background: var(--card);
  color: var(--ink);
}
.collection-strip h2,
.shake,
.more {
  display: flex;
  align-items: center;
  gap: 5px;
}
.collection-strip h2 {
  margin: 0;
  font-size: 15px;
  line-height: 22px;
}
.collection-strip h2 svg {
  color: var(--tomato);
}
.collection-strip p {
  margin: 3px 0 0;
  font-size: 12px;
  line-height: 18px;
  color: var(--sub);
}
.motion-controls {
  display: flex;
  align-items: center;
  gap: 4px;
}
.tilt,
.shake {
  display: flex;
  align-items: center;
  justify-content: center;
  min-width: 44px;
  min-height: 44px;
  flex: none;
  padding: 0 11px;
  border: 0;
  border-radius: 22px;
  background: color-mix(in srgb, var(--primary) 7%, var(--card));
  color: var(--primary);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
}
.tilt svg {
  rotate: -22deg;
}
.tilt[aria-pressed='true'] {
  color: white;
  background: var(--primary);
}
@container (max-width: 315px) {
  .tilt + .shake span {
    display: none;
  }
}
:global(html:has(.achievement-detail[open])) {
  overflow: hidden;
}
dialog.achievement-detail {
  --focus-line: transparent;
  --focus-surface: var(--bg);
  --focus-ink: var(--ink);
  width: min(100%, 540px);
  max-height: min(66dvh, 700px);
  padding: 0 12px calc(12px + env(safe-area-inset-bottom));
  overscroll-behavior: contain;
  animation: sheet-up 290ms var(--ease-out);
}
.achievement-detail::backdrop {
  background: #100d1e8c;
  animation: dim 180ms ease-out;
}
.close-detail {
  display: grid;
  place-items: center;
  position: absolute;
  right: 4px;
  top: 4px;
  width: 44px;
  height: 44px;
  background: none;
  border: none;
  border-radius: 50%;
  color: var(--ink);
  cursor: pointer;
  z-index: 1;
}
.detail-head {
  padding: 28px 4px 20px;
  text-align: center;
  touch-action: pan-y;
  user-select: none;
}
.detail-head::before {
  content: '';
  position: absolute;
  top: 8px;
  left: calc(50% - 18px);
  width: 36px;
  height: 4px;
  background: var(--line);
  border-radius: 3px;
}
.portrait {
  position: relative;
  width: 116px;
  height: 116px;
  margin: 0 auto 10px;
  animation: sticker-pop 330ms var(--ease-spring) 70ms backwards;
}
.portrait .multiple {
  font-size: 25px;
}
.detail-head h2 {
  margin: 0;
  font-size: 23px;
  line-height: 32px;
}
.detail-head p {
  margin: 6px 0 0;
  font-size: 14px;
  color: var(--sub);
}
.entries {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 9px;
}
.entries li,
.condition {
  display: flex;
  align-items: center;
  gap: 11px;
  border-radius: 16px;
  background: var(--card);
  padding: 14px;
  font-size: 14px;
  line-height: 21px;
}
.entry-art {
  width: 42px;
  height: 42px;
  flex: none;
}
.entries div {
  min-width: 0;
}
.entries strong {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  overflow-wrap: anywhere;
}
.entries small {
  display: block;
  margin-top: 4px;
  color: var(--sub);
  font-size: 12px;
}
.result {
  flex: none;
  margin-left: auto;
  font-size: 13px;
  font-weight: 600;
  color: var(--primary);
}
.condition {
  justify-content: center;
  margin: 0;
}
.more {
  margin-top: 10px;
  justify-content: center;
  min-height: 44px;
  color: var(--primary);
  font-weight: 600;
  font-size: 14px;
  text-decoration: none;
}
@media (pointer: coarse) {
  .detail-head {
    touch-action: none;
  }
}
@keyframes sheet-up {
  from {
    transform: translateY(100%);
  }
}
@keyframes dim {
  from {
    opacity: 0;
  }
}
@keyframes sticker-pop {
  from {
    transform: scale(0.52);
    opacity: 0;
  }
}
</style>
