<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  ChevronLeft,
  ChevronRight,
  MapPin,
  Maximize,
  Minimize,
  Minus,
  Plus,
  Quote,
  X,
} from 'lucide-vue-next'
import BlobImage from './BlobImage.vue'

const props = defineProps({
  school: { type: Object, required: true },
  image: { type: String, default: '' },
  index: { type: Number, required: true },
  // R3 相册入口：'grid' 先看缩略图网格再进详情；默认保持梦校墙的详情直达。
  initialView: { type: String, default: 'detail' },
})
const emit = defineEmits(['close', 'select', 'interaction', 'fullscreen'])
const dialog = ref(null)
const stage = ref(null)
const closeButton = ref(null)
const full = ref(false)
const zoom = ref(1)
const offset = ref({ x: 0, y: 0 })
const count = computed(() => props.school.album?.length || 0)
const status = ref('loading')
const attempt = ref(0)
const imageEvents = computed(() => {
  const source = props.image
  const version = attempt.value
  function update(state) {
    if (props.image === source && attempt.value === version) status.value = state
  }
  return { load: () => update('loaded'), error: () => update('failed') }
})
const dragging = ref(false)
let gesture
let morph
// R3：缩略图网格 <-> 详情两级视图，关闭后焦点回落到打开相册的按钮。
const view = ref(props.initialView === 'grid' ? 'grid' : 'detail')
const albumImages = computed(() => (props.school.album || []).filter(Boolean))
let opener = null

onMounted(() => {
  opener = document.activeElement
  dialog.value?.showModal()
  closeButton.value?.focus()
})

function handleClose() {
  emit('close')
  if (opener?.isConnected) opener.focus({ preventScroll: true })
}

function openDetail(i) {
  pick(i)
  view.value = 'detail'
}

function backToGrid() {
  resetZoom()
  view.value = 'grid'
}

onBeforeUnmount(() => morph?.cancel())

watch(
  () => props.image,
  () => {
    status.value = 'loading'
    attempt.value = 0
    resetZoom()
  },
)

function pick(index) {
  if (count.value > 1) emit('select', (index + count.value) % count.value)
}

function retry() {
  status.value = 'loading'
  attempt.value++
}

function resetZoom() {
  zoom.value = 1
  offset.value = { x: 0, y: 0 }
  gesture = undefined
  dragging.value = false
}

function changeZoom(delta) {
  const next = Math.min(3, Math.max(1, zoom.value + delta))
  zoom.value = next
  offset.value = clamp(offset.value)
}

function clamp({ x, y }) {
  const limitX = (stage.value.clientWidth * (zoom.value - 1)) / 2
  const limitY = (stage.value.clientHeight * (zoom.value - 1)) / 2
  return { x: Math.max(-limitX, Math.min(limitX, x)), y: Math.max(-limitY, Math.min(limitY, y)) }
}

async function toggleFull() {
  if (!stage.value) return
  const previous = stage.value.getBoundingClientRect()
  morph?.cancel()
  full.value = !full.value
  resetZoom()
  emit('fullscreen', full.value)
  await nextTick()
  if (!stage.value) return
  const current = stage.value.getBoundingClientRect()
  if (
    previous.width &&
    current.width &&
    !window.matchMedia('(prefers-reduced-motion: reduce)').matches
  ) {
    morph = stage.value.animate(
      [
        {
          transform: `translate(${previous.left - current.left}px, ${previous.top - current.top}px) scale(${previous.width / current.width}, ${previous.height / current.height})`,
        },
        { transform: 'none' },
      ],
      { duration: 340, easing: 'cubic-bezier(0.16, 1, 0.3, 1)' },
    )
  }
}

function pointerStart(event) {
  if (!event.isPrimary || event.button !== 0) return
  emit('interaction')
  gesture = { id: event.pointerId, left: event.clientX, top: event.clientY, ...offset.value }
  dragging.value = zoom.value > 1
  stage.value.setPointerCapture(event.pointerId)
}

function pointerMove(event) {
  if (gesture?.id !== event.pointerId || zoom.value === 1) return
  offset.value = clamp({
    x: gesture.x + event.clientX - gesture.left,
    y: gesture.y + event.clientY - gesture.top,
  })
}

function pointerEnd(event) {
  if (gesture?.id !== event.pointerId) return
  const delta = event.clientX - gesture.left
  const vertical = event.clientY - gesture.top
  if (
    event.type === 'pointerup' &&
    zoom.value === 1 &&
    Math.abs(delta) > 55 &&
    Math.abs(delta) > Math.abs(vertical) * 1.3
  )
    pick(props.index + (delta > 0 ? -1 : 1))
  gesture = undefined
  dragging.value = false
}

function handleKeys(event) {
  if (event.altKey || event.ctrlKey || event.metaKey) return
  if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
    event.preventDefault()
    pick(props.index + (event.key === 'ArrowLeft' ? -1 : 1))
  }
}

function cancel(event) {
  if (!full.value) return
  event.preventDefault()
  void toggleFull()
}
</script>

<template>
  <Teleport to="body">
    <dialog
      ref="dialog"
      class="campus-album"
      :class="{ 'is-full': full }"
      aria-labelledby="campus-album-title"
      @close="handleClose"
      @cancel="cancel"
      @keydown="handleKeys"
      @click.self="!full && dialog?.close()"
    >
      <article>
        <header>
          <BlobImage v-if="school.logo" class="campus-logo" :src="school.logo" alt="" />
          <div class="campus-title">
            <h2 id="campus-album-title">{{ school.name }}</h2>
            <p v-if="school.city"><MapPin :size="13" aria-hidden="true" />{{ school.city }}</p>
          </div>
          <button
            v-if="image || full"
            type="button"
            :aria-label="full ? '退出全屏' : '全屏查看'"
            :disabled="!full && status !== 'loaded'"
            @click="toggleFull"
          >
            <Minimize v-if="full" :size="19" aria-hidden="true" />
            <Maximize v-else :size="19" aria-hidden="true" />
          </button>
          <button ref="closeButton" type="button" aria-label="关闭相册" @click="dialog?.close()">
            <X :size="21" aria-hidden="true" />
          </button>
        </header>
        <div v-if="view === 'grid'" class="campus-grid" role="group" aria-label="全部照片">
          <button
            v-for="(img, i) in albumImages"
            :key="img"
            type="button"
            class="campus-thumb"
            :style="{ '--i': i }"
            :aria-label="`查看第 ${i + 1} 张照片`"
            @click="openDetail(i)"
          >
            <BlobImage :src="img" alt="" />
            <span>场景 {{ i + 1 }}</span>
          </button>
          <p v-if="!albumImages.length" class="campus-feedback-static">相册暂无照片</p>
        </div>
        <div
          v-else
          ref="stage"
          class="campus-stage"
          :class="{ zoomed: zoom > 1, dragging }"
          @pointerdown="pointerStart"
          @pointermove="pointerMove"
          @pointerup="pointerEnd"
          @pointercancel="pointerEnd"
          @lostpointercapture="pointerEnd"
        >
          <Transition name="campus-crossfade">
            <div v-if="image" :key="image" class="campus-frame">
              <BlobImage
                :key="attempt"
                class="campus-photo"
                :src="image"
                :alt="`${school.name}相册，第 ${index + 1} 张`"
                draggable="false"
                :style="{ transform: `translate(${offset.x}px, ${offset.y}px) scale(${zoom})` }"
                v-on="imageEvents"
              />
            </div>
          </Transition>
          <p v-if="!image" class="campus-feedback">相册暂无照片</p>
          <p v-else-if="status === 'loading'" class="campus-feedback" role="status">
            正在读取照片…
          </p>
        </div>
        <div v-if="status === 'failed' && image" class="campus-failure" role="status">
          照片暂时无法读取
          <button type="button" @click="retry">重试</button>
        </div>
        <footer v-if="image && view === 'detail'">
          <div v-if="count > 1" class="campus-pages">
            <button type="button" aria-label="上一张照片" @click="pick(index - 1)">
              <ChevronLeft :size="20" aria-hidden="true" />
            </button>
            <span aria-live="polite">{{ index + 1 }} / {{ count }}</span>
            <button type="button" aria-label="下一张照片" @click="pick(index + 1)">
              <ChevronRight :size="20" aria-hidden="true" />
            </button>
          </div>
          <button
            v-if="albumImages.length > 1 && !full"
            type="button"
            class="campus-all"
            @click="backToGrid"
          >
            全部照片
          </button>
          <div class="campus-zoom">
            <button
              type="button"
              aria-label="缩小照片"
              :disabled="zoom === 1"
              @click="changeZoom(-1)"
            >
              <Minus :size="18" aria-hidden="true" />
            </button>
            <span>{{ zoom }}×</span>
            <button
              type="button"
              aria-label="放大照片"
              :disabled="zoom === 3"
              @click="changeZoom(1)"
            >
              <Plus :size="18" aria-hidden="true" />
            </button>
          </div>
        </footer>
        <div
          v-if="image && count > 2 && !full && view === 'detail'"
          class="campus-index"
          role="group"
          aria-label="选择照片"
        >
          <button
            v-for="page in count"
            :key="page"
            type="button"
            :aria-label="`查看第 ${page} 张照片`"
            :aria-pressed="page === index + 1"
            @click="pick(page - 1)"
          >
            {{ page }}
          </button>
        </div>
        <template v-if="!full && view === 'detail'">
          <p v-if="school.description" class="campus-description">{{ school.description }}</p>
          <p v-if="school.motto" class="campus-motto">
            <Quote :size="15" aria-hidden="true" />{{ school.motto }}
          </p>
        </template>
      </article>
    </dialog>
  </Teleport>
</template>

<style scoped>
.campus-album {
  --album-panel: #fbfcff;
  --album-stage: #eaf0fb;
  margin: auto;
  width: min(740px, calc(100% - 28px));
  max-width: none;
  max-height: calc(100dvh - 24px);
  padding: 0;
  border: 1px solid var(--line);
  border-radius: 17px;
  color: var(--ink);
  background: var(--album-panel);
  overflow: auto;
  box-shadow: 0 18px 65px #0b142e62;
}
.campus-album::backdrop {
  background: #0e1835ad;
}
.campus-album article {
  border-radius: inherit;
  width: 100%;
  min-width: 0;
}
.campus-album header,
.campus-album footer,
.campus-title p,
.campus-pages,
.campus-zoom,
.campus-motto {
  display: flex;
  align-items: center;
  gap: 8px;
}
.campus-album header {
  padding: 10px;
}
.campus-logo {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  object-fit: contain;
  flex: none;
}
.campus-title {
  flex: 1;
  min-width: 0;
}
.campus-title h2 {
  margin: 0;
  font-size: 18px;
  overflow-wrap: anywhere;
}
.campus-title p {
  color: var(--sub);
  font-size: 13px;
  margin: 0;
}
.campus-album footer {
  justify-content: center;
  flex-wrap: wrap;
  gap: 18px;
  padding: 7px;
  color: var(--sub);
}
.campus-index {
  display: flex;
  gap: 6px;
  max-width: max-content;
  margin: 0 auto;
  overflow-x: auto;
  padding: 3px 10px 4px;
}
.campus-index button[aria-pressed='true'] {
  border-color: var(--primary);
  background: color-mix(in srgb, var(--primary) 12%, var(--album-panel));
}
.campus-album button {
  display: inline-grid;
  place-items: center;
  border: 1px solid var(--line);
  border-radius: 8px;
  min-width: 44px;
  min-height: 44px;
  background: transparent;
  color: var(--ink);
  cursor: pointer;
  flex: none;
}
.campus-album button:disabled {
  opacity: 0.5;
}
.campus-stage {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  aspect-ratio: 16 / 10;
  max-height: min(48dvh, 490px);
  background: var(--album-stage);
  touch-action: pan-y;
  transform-origin: top left;
}
.campus-stage.zoomed {
  cursor: grab;
  touch-action: none;
}
.campus-stage.dragging {
  cursor: grabbing;
}
.campus-frame,
.campus-photo {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
}
.campus-photo {
  display: block;
  object-fit: cover;
  transition: transform 220ms var(--ease-out);
}
.dragging .campus-photo {
  transition: none;
}
.campus-feedback {
  position: absolute;
  inset: 50% auto auto 50%;
  transform: translate(-50%, -50%);
  margin: 0;
  color: var(--sub);
}
.campus-failure {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 8px;
}
.campus-description,
.campus-motto {
  margin: 8px 16px 14px;
  overflow-wrap: anywhere;
}
.campus-crossfade-enter-active,
.campus-crossfade-leave-active {
  transition:
    opacity 240ms var(--ease-out),
    scale 320ms var(--ease-out);
}
.campus-crossfade-enter-from {
  opacity: 0;
  scale: 1.025;
}
.campus-crossfade-leave-to {
  opacity: 0;
  scale: 0.985;
}
.campus-album.is-full {
  --ink: #f1f4ff;
  --sub: #bbc9e2;
  --line: #435274;
  --album-panel: #11192d;
  --album-stage: #0c1325;
  width: 100%;
  height: 100dvh;
  max-height: none;
  border: 0;
  border-radius: 0;
}
.is-full article {
  height: 100%;
  display: flex;
  flex-direction: column;
}
.is-full .campus-stage {
  flex: 1 1 auto;
  aspect-ratio: auto;
  min-height: 0;
  max-height: none;
}
.is-full .campus-photo {
  object-fit: contain;
}
@media (prefers-color-scheme: dark) {
  .campus-album {
    --ink: #eff3ff;
    --sub: #bcc9e1;
    --line: #39486a;
    --album-panel: #18233b;
    --album-stage: #101a2d;
    color-scheme: dark;
  }
}
/* R3：弹窗入场、缩略图错峰、详情缩放过渡、移动端底部抽屉 */
.campus-album[open] {
  animation: campus-sheet-in 0.38s cubic-bezier(0.16, 1, 0.3, 1) both;
}
.campus-album::backdrop {
  animation: campus-veil-in 0.24s ease both;
}
@keyframes campus-sheet-in {
  from {
    opacity: 0;
    transform: translateY(18px) scale(0.96);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
@keyframes campus-veil-in {
  from {
    opacity: 0;
  }
  to {
    opacity: 1;
  }
}
.campus-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: 10px;
  padding: 12px;
}
.campus-thumb {
  position: relative;
  display: block;
  padding: 0;
  overflow: hidden;
  border-radius: 12px;
  aspect-ratio: 4 / 3;
  animation: campus-tile-in 0.32s cubic-bezier(0.16, 1, 0.3, 1) both;
  animation-delay: calc(var(--i, 0) * 42ms);
}
.campus-thumb :deep(img) {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
  transition: transform 0.32s cubic-bezier(0.16, 1, 0.3, 1);
}
.campus-thumb:hover :deep(img),
.campus-thumb:focus-visible :deep(img) {
  transform: scale(1.05);
}
.campus-thumb span {
  position: absolute;
  left: 8px;
  bottom: 8px;
  padding: 2px 8px;
  border-radius: 999px;
  background: rgba(10, 18, 38, 0.62);
  color: #fff;
  font-size: 11px;
}
@keyframes campus-tile-in {
  from {
    opacity: 0;
    transform: translateY(7px) scale(0.98);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
.campus-feedback-static {
  color: var(--sub);
  margin: 8px 4px;
}
.campus-all {
  padding-inline: 14px;
  font: inherit;
  font-size: 13px;
}
@media (max-width: 780px) {
  .campus-album:not(.is-full) {
    width: 100%;
    max-height: 88dvh;
    margin: auto 0 0;
    border-radius: 22px 22px 0 0;
    padding-bottom: env(safe-area-inset-bottom, 0px);
  }
  .campus-album[open]:not(.is-full) {
    animation-name: campus-mobile-sheet;
  }
  .campus-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 7px;
  }
  .campus-thumb span {
    font-size: 11px;
  }
}
@keyframes campus-mobile-sheet {
  from {
    transform: translateY(100%);
  }
  to {
    transform: none;
  }
}
@media (prefers-reduced-motion: reduce) {
  .campus-album[open],
  .campus-album::backdrop,
  .campus-thumb {
    animation: none;
  }
  .campus-thumb :deep(img) {
    transition: none;
  }
  .campus-photo,
  .campus-crossfade-enter-active,
  .campus-crossfade-leave-active {
    transition: none;
  }
}
</style>
