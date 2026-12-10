<script setup>
import { onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { Camera } from 'lucide-vue-next'
import { aiApi, attachmentApi } from '../api'
import { localAccountScope } from '../db'
import { useAuthStore } from '../stores/auth'

defineProps({ replacing: Boolean })
const emit = defineEmits(['apply'])
const available = ref(false)
const file = shallowRef(null)
const busy = ref(false)
const error = ref('')
const extraction = ref(null)
const auth = useAuthStore()
let alive = true

onMounted(async () => {
  if (!auth.isLoggedIn) return
  try {
    const config = await aiApi.enabled()
    if (alive) available.value = config.enabled && config.vision && config.model_vision
  } catch {
    /* offline and unconfigured accounts retain the manual form */
  }
})
onBeforeUnmount(() => {
  alive = false
})

function selectFile(event) {
  const selected = event.target.files?.[0]
  event.target.value = ''
  if (!selected || busy.value) return
  extraction.value = null
  error.value = ''
  file.value = null
  if (
    !['image/jpeg', 'image/png', 'image/webp'].includes(selected.type) ||
    selected.size > 5 * 1024 * 1024
  ) {
    error.value = '请选择 5 MB 以内的 JPG、PNG 或 WebP 图片。'
    return
  }
  file.value = selected
}

async function recognize() {
  if (!file.value || busy.value) return
  const scope = localAccountScope()
  busy.value = true
  extraction.value = null
  error.value = ''
  let key = ''
  try {
    const uploaded = await attachmentApi.uploadImage(file.value, 'ai')
    key = uploaded.key
    if (!alive || !scope.isCurrent()) return
    const result = await aiApi.extractMistake(key)
    if (alive && scope.isCurrent()) extraction.value = result
  } catch (failure) {
    if (alive && scope.isCurrent()) error.value = failure.message || '识别失败，请重试或手动填写。'
  } finally {
    busy.value = false
    if (key && scope.isCurrent()) await attachmentApi.remove(key).catch(() => {})
  }
}

function apply() {
  emit('apply', extraction.value)
  extraction.value = null
  file.value = null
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
        :disabled="busy"
        @change="selectFile"
      />
    </label>
    <p>识别会把截图发送给你配置的模型服务商，返回的题干和错因可先核对再使用。</p>
    <template v-if="file">
      <p class="filename">{{ file.name }}</p>
      <button type="button" class="ub-btn ub-btn--secondary" :disabled="busy" @click="recognize">
        {{ busy ? '识别中…' : '开始识别' }}
      </button>
    </template>
    <p v-if="error" role="alert">{{ error }}</p>
    <div v-if="extraction" class="result" role="status">
      <p>{{ extraction.content }}</p>
      <button class="ub-btn ub-btn--primary" type="button" @click="apply">
        {{ replacing ? '用识别结果替换题干' : '填入错题草稿' }}
      </button>
    </div>
  </section>
</template>

<style scoped>
.capture {
  margin-bottom: 14px;
  padding: 12px;
  border: 1px solid var(--ub-border);
  border-radius: var(--ub-radius-lg);
  background: var(--ub-blue-soft);
}
.capture-label {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
  color: var(--ub-link);
  font-size: 14px;
  font-weight: 700;
}
.capture-label input {
  max-width: 100%;
  font-size: 12px;
}
.capture p {
  margin: 8px 0;
  color: var(--ub-sub);
  font-size: 13px;
  overflow-wrap: anywhere;
}
.result {
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid var(--ub-hairline);
}
.result p {
  max-height: 10rem;
  overflow: auto;
  white-space: pre-wrap;
}
</style>
