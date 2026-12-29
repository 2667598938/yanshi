<script setup>
import { onBeforeUnmount, ref } from 'vue'
import { Camera, ImagePlus, ChevronLeft, ChevronRight, X } from 'lucide-vue-next'
import { localAccountScope } from '../db'
import { prepareMistakeImage } from '../utils/mistakeImage'
import BlobImage from './BlobImage.vue'

// Keep the same per-group limit as the offline backup reader.
const limit = 9
const props = defineProps({ label: { type: String, required: true }, disabled: Boolean })
const items = defineModel({ type: Array, required: true })
const emit = defineEmits(['busy'])
const picker = ref(null)
const camera = ref(null)
const pending = ref(false)
const warning = ref('')
const scope = localAccountScope()
let alive = true
onBeforeUnmount(() => {
  alive = false
})
const current = () => alive && scope.isCurrent()

function select(event) {
  const files = Array.from(event.target.files || [])
  event.target.value = ''
  void add(files)
}

function paste(event) {
  const files = Array.from(event.clipboardData?.files || []).filter((file) =>
    file.type.startsWith('image/'),
  )
  if (!files.length) return
  event.preventDefault()
  void add(files)
}
defineExpose({ paste })

async function add(files) {
  if (!current() || pending.value || props.disabled || !files.length) return
  warning.value = ''
  if (files.length + items.value.length > limit) {
    warning.value =
      props.label + '最多 9 张，本次未添加。还可以添加 ' + (limit - items.value.length) + ' 张。'
    return
  }
  pending.value = true
  emit('busy', true)
  try {
    // Decode one file at a time on mobile. A failed image stays out of the
    // record without discarding the other files selected in the same batch.
    const ready = []
    const failures = []
    for (const [index, file] of files.entries()) {
      try {
        ready.push(await prepareMistakeImage(file))
      } catch (error) {
        failures.push('第 ' + (index + 1) + ' 张：' + (error.message || '图片处理失败'))
      }
      if (!current()) return
    }
    if (ready.length) items.value = [...items.value, ...ready]
    warning.value = failures.join('。')
  } finally {
    pending.value = false
    if (alive) emit('busy', false)
  }
}

function change(index, offset) {
  if (props.disabled || pending.value || !current()) return
  const next = [...items.value]
  const [item] = next.splice(index, 1)
  if (offset) next.splice(index + offset, 0, item)
  items.value = next
  warning.value = ''
}
</script>

<template>
  <section class="mistake-images" :aria-label="label" :aria-busy="pending" @paste="paste">
    <div class="image-heading">
      <div>
        <strong>{{ label }}</strong> <span>{{ items.length }} / {{ limit }}</span>
      </div>
      <div class="image-actions">
        <input
          ref="picker"
          type="file"
          hidden
          multiple
          accept="image/jpeg,image/png,image/webp"
          :aria-label="'选择' + label"
          :disabled="disabled"
          @change="select"
        />
        <input
          ref="camera"
          type="file"
          hidden
          capture="environment"
          accept="image/jpeg,image/png,image/webp"
          :aria-label="'拍摄' + label"
          :disabled="disabled"
          @change="select"
        />
        <button type="button" :disabled="disabled || items.length >= limit" @click="picker.click()">
          <ImagePlus :size="17" aria-hidden="true" />选图
        </button>
        <button
          class="camera"
          type="button"
          :disabled="disabled || items.length >= limit"
          @click="camera.click()"
        >
          <Camera :size="17" aria-hidden="true" />拍照
        </button>
      </div>
    </div>
    <p v-if="pending" role="status">正在处理{{ label }}…</p>
    <p v-if="warning" class="warning" role="alert">{{ warning }}</p>
    <div v-if="items.length" class="img-grid">
      <div v-for="(item, i) in items" :key="i" class="img-cell">
        <BlobImage
          :blob="typeof item === 'string' ? null : item"
          :src="typeof item === 'string' ? item : ''"
          :alt="label + ' ' + (i + 1)"
        />
        <div class="order">
          <button
            type="button"
            :aria-label="'前移' + label + ' ' + (i + 1)"
            :disabled="disabled || !i"
            @click="change(i, -1)"
          >
            <ChevronLeft :size="18" aria-hidden="true" />
          </button>
          <span>{{ i + 1 }}</span>
          <button
            type="button"
            :aria-label="'后移' + label + ' ' + (i + 1)"
            :disabled="disabled || i === items.length - 1"
            @click="change(i, 1)"
          >
            <ChevronRight :size="18" aria-hidden="true" />
          </button>
          <button
            class="remove"
            type="button"
            :aria-label="'移除' + label + ' ' + (i + 1)"
            :disabled="disabled"
            @click="change(i)"
          >
            <X :size="17" aria-hidden="true" />
          </button>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.mistake-images {
  margin-top: 10px;
  font-size: 14px;
  color: var(--ink);
}
.image-heading,
.image-actions,
button,
.order {
  display: flex;
  align-items: center;
  gap: 6px;
}
.image-heading {
  justify-content: space-between;
  flex-wrap: wrap;
}
.image-heading span {
  font-size: 13px;
  color: var(--sub);
  margin-left: 4px;
}
button {
  border: 0;
  font: inherit;
  font-weight: 600;
  color: var(--primary);
  background: var(--panel, #f3f5ff);
  padding: 0 12px;
  min-height: 40px;
  border-radius: 10px;
  cursor: pointer;
}
button:disabled {
  opacity: 0.4;
  cursor: default;
}
button:focus-visible {
  outline: 2px solid var(--primary);
  outline-offset: -2px;
}
@media (hover: hover) and (pointer: fine) {
  .camera {
    display: none;
  }
}
.img-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(130px, 100%), 1fr));
  gap: 10px;
  margin-top: 10px;
}
.img-cell {
  background: var(--bg, #f6f7fc);
  border-radius: 12px;
  border: 1px solid var(--line);
  overflow: hidden;
  min-width: 0;
}
.img-cell img {
  width: 100%;
  height: 115px;
  display: block;
  object-fit: contain;
  background: white;
}
.order {
  gap: 0;
  justify-content: space-between;
}
.order button {
  padding: 0;
  flex: 1;
  justify-content: center;
  background: transparent;
}
.order span {
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}
.order .remove,
.warning {
  color: var(--tomato, #b32b2b);
}
p {
  margin: 6px 0;
  line-height: 1.5;
}
</style>
