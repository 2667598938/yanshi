<script setup>
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { Camera } from 'lucide-vue-next'
import { aiApi, attachmentApi } from '../api'
import { activeAccountId, localAccountScope } from '../db'
import { REASON_MAP } from '../data/subjects'
import { useAuthStore } from '../stores/auth'
import BlobImage from './BlobImage.vue'

const props = defineProps({
  replacing: Boolean,
  disabled: Boolean,
  attach: Function,
  images: Array,
})
const emit = defineEmits(['apply'])
const available = ref(false)
const file = shallowRef(null)
const busy = ref(false)
const error = ref('')
const extraction = ref(null)
const useReason = ref(false)
const attached = shallowRef(null)
const kept = computed(() => !!attached.value && props.images?.includes(attached.value))
const auth = useAuthStore()
const scope = localAccountScope()
const owner = auth.user?.id
const generation = auth.sessionGeneration
let alive = true

function sameAccount() {
  return (
    !!owner &&
    auth.user?.id === owner &&
    activeAccountId() === owner &&
    !auth.activatingAccount &&
    auth.sessionGeneration === generation &&
    scope.isCurrent()
  )
}
function current() {
  return alive && sameAccount()
}
function clear() {
  file.value = null
  error.value = ''
  extraction.value = null
  useReason.value = false
  attached.value = null
}
function invalidate() {
  alive = false
  available.value = false
  clear()
}
watch(
  [() => auth.user?.id, () => auth.sessionGeneration, () => auth.activatingAccount],
  invalidate,
  { flush: 'sync' },
)
onBeforeUnmount(invalidate)

onMounted(async () => {
  if (!auth.isLoggedIn || !current()) return
  try {
    const config = await aiApi.enabled()
    if (current()) available.value = config.enabled && config.vision && config.model_vision
  } catch {
    /* offline and unconfigured accounts retain the manual form */
  }
})

function selectFile(event) {
  const selected = event.target.files?.[0]
  event.target.value = ''
  if (!selected || busy.value || props.disabled || !current() || extraction.value) return
  // An invalid replacement must never leave the previous screenshot ready to send.
  clear()
  if (
    !['image/jpeg', 'image/png', 'image/webp'].includes(selected.type) ||
    !selected.size ||
    selected.size > 5 * 1024 * 1024
  ) {
    error.value = '请选择非空且不超过 5 MB 的 JPG、PNG 或 WebP 图片。'
    return
  }
  file.value = selected
}

async function recognize() {
  if (!file.value || busy.value || extraction.value || props.disabled || !current()) return
  busy.value = true
  error.value = ''
  let key = ''
  try {
    const uploaded = await attachmentApi.uploadImage(file.value, 'ai')
    key = uploaded.key
    if (!current()) return
    const result = await aiApi.extractMistake(key)
    if (!current()) return
    if (
      typeof result?.content !== 'string' ||
      !result.content.trim() ||
      result.content.length > 4000
    )
      throw new Error('没有读到有效题干，请对照原图手动填写。')
    extraction.value = {
      content: result.content,
      reason: Object.hasOwn(REASON_MAP, result.reason) ? result.reason : 'other',
    }
  } catch (failure) {
    if (current()) error.value = failure.message || '识别失败，请重试或手动填写。'
  } finally {
    busy.value = false
    if (key && sameAccount()) await attachmentApi.remove(key).catch(() => {})
  }
}

async function keepImage() {
  if (!file.value || busy.value || props.disabled || kept.value || !current()) return
  busy.value = true
  try {
    const added = await props.attach(file.value)
    if (current()) attached.value = added
  } finally {
    busy.value = false
  }
}

const canApply = computed(
  () => !busy.value && !props.disabled && !!extraction.value?.content?.trim(),
)
function apply() {
  if (!current() || !canApply.value) return
  emit('apply', {
    content: extraction.value.content.trim(),
    reason: useReason.value ? extraction.value.reason : null,
  })
  clear()
}
</script>

<template>
  <section v-if="available" class="capture" aria-label="AI 截图识别">
    <label class="capture-label">
      <Camera :size="17" aria-hidden="true" />
      <span>选择错题截图</span>
      <input
        type="file"
        accept="image/jpeg,image/png,image/webp"
        :disabled="busy || disabled || !!extraction"
        @change="selectFile"
      />
    </label>
    <p>请先遮挡姓名和学号。点击识别会把这张截图发送给模型服务商，每次调用按账号规则计量。</p>
    <template v-if="file">
      <div class="preview"><BlobImage :blob="file" alt="待核对的错题截图" /></div>
      <div class="actions">
        <button
          v-if="!extraction"
          type="button"
          class="btn btn-outline recognize"
          :disabled="busy || disabled"
          @click="recognize"
        >
          {{ busy ? '处理中…' : error ? '重新识别' : '开始识别' }}
        </button>
        <button
          v-if="attach"
          class="btn btn-outline keep-image"
          type="button"
          :disabled="busy || disabled || kept"
          @click="keepImage"
        >
          {{ kept ? '已添加为题目图' : '添加为题目图' }}
        </button>
        <button type="button" class="btn btn-ghost" :disabled="busy || disabled" @click="clear">
          {{ extraction ? '放弃识别稿' : '移除截图' }}
        </button>
      </div>
      <p>添加为题目图不会调用 AI。只填入题干时，截图不会随题目保存。</p>
    </template>
    <p v-if="error" role="alert">{{ error }}</p>
    <div v-if="extraction" class="result">
      <label>
        核对题干
        <textarea
          v-model="extraction.content"
          class="input"
          maxlength="4000"
          rows="5"
          aria-label="核对识别题干"
        ></textarea>
      </label>
      <p>请对照原图检查正负号、上下标和选项，直接在上方修正。</p>
      <label class="option"
        ><input v-model="useReason" type="checkbox" />采用建议错因「{{
          REASON_MAP[extraction.reason].name
        }}」</label
      >
      <button class="btn btn-primary" type="button" :disabled="!canApply" @click="apply">
        {{ replacing ? '替换现有题干' : '填入错题草稿' }}
      </button>
    </div>
  </section>
</template>

<style scoped>
.capture {
  margin-bottom: 14px;
  padding: 12px;
  border: 1px dashed #a5a8fa;
  border-radius: 14px;
  background: rgba(99, 102, 241, 0.07);
}
.capture-label,
.actions,
.option {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
  font-size: 14px;
}
.capture-label {
  color: var(--primary-deep);
  font-weight: 700;
}
.capture-label input {
  max-width: 100%;
  font-size: 12px;
}
.capture p {
  margin: 8px 0;
  color: var(--sub);
  font-size: 13px;
  overflow-wrap: anywhere;
}
.preview {
  max-height: 40vh;
  overflow: auto;
  margin: 12px 0;
  border-radius: 8px;
  background: #fff;
}
.preview img {
  display: block;
  width: 100%;
  object-fit: contain;
}
.result {
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid var(--line);
}
.result textarea {
  width: 100%;
  min-height: 8em;
  margin-top: 6px;
  resize: vertical;
}
.option {
  margin: 12px 0;
}
</style>
