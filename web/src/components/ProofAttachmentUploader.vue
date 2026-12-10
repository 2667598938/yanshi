<script setup>
import { ref } from 'vue'
import { ImagePlus, X } from 'lucide-vue-next'
import { attachmentApi } from '../api'
import BlobImage from './BlobImage.vue'
import { useToast } from '../composables/useToast'

const props = defineProps({
  modelValue: { type: Array, default: () => [] },
  max: { type: Number, default: 9 },
  disabled: { type: Boolean, default: false },
  label: { type: String, default: '添加截图（最多 9 张）' },
})
const emit = defineEmits(['update:modelValue'])
const { toast } = useToast()
const uploading = ref(false)

async function addFiles(event) {
  const files = Array.from(event.target.files || [])
  event.target.value = ''
  if (!files.length || uploading.value || props.disabled) return
  if (props.modelValue.length + files.length > props.max) {
    toast(`附件最多 ${props.max} 张`)
    return
  }
  uploading.value = true
  try {
    const keys = [...props.modelValue]
    for (const file of files) {
      const uploaded = await attachmentApi.uploadImage(file, 'proof')
      keys.push(uploaded.key)
    }
    emit('update:modelValue', keys)
  } catch (e) {
    toast(e.message)
  } finally {
    uploading.value = false
  }
}

async function remove(key) {
  try {
    await attachmentApi.remove(key)
  } catch {
    // 删除失败也允许从当前表单移除，避免卡住提交
  }
  emit(
    'update:modelValue',
    props.modelValue.filter((item) => item !== key),
  )
}
</script>

<template>
  <div class="uploader">
    <label class="attach-btn" :class="{ disabled: disabled || uploading }">
      <ImagePlus :size="16" />{{ uploading ? '上传中…' : label }}
      <input
        type="file"
        accept="image/*"
        multiple
        :disabled="disabled || uploading"
        @change="addFiles"
      />
    </label>
    <div v-if="modelValue.length" class="previews">
      <span v-for="key in modelValue" :key="key" class="preview">
        <BlobImage :src="key" alt="待提交附件" />
        <button type="button" aria-label="移除附件" :disabled="disabled" @click="remove(key)">
          <X :size="12" />
        </button>
      </span>
    </div>
  </div>
</template>

<style scoped>
.uploader {
  display: grid;
  gap: 8px;
}
.attach-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  width: max-content;
  min-height: var(--ub-touch-min);
  padding: 0 14px;
  border: 1px solid var(--ub-border);
  border-radius: var(--ub-radius-md);
  background: var(--ub-surface);
  color: var(--ub-sub);
  font-size: var(--ub-text-sm);
  font-weight: var(--ub-weight-semibold);
  cursor: pointer;
  transition:
    background-color 160ms ease,
    border-color 160ms ease,
    color 160ms ease;
}
.attach-btn:hover {
  background: var(--ub-blue-soft);
  border-color: var(--ub-border-strong);
  color: var(--ub-link);
}
.attach-btn:focus-within {
  outline: 2px solid var(--ub-focus);
  outline-offset: 3px;
}
.attach-btn.disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.attach-btn input {
  display: none;
}
.previews {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.preview {
  position: relative;
  display: inline-block;
}
.preview :deep(img) {
  width: 78px;
  height: 78px;
  object-fit: cover;
  border-radius: var(--ub-radius-md);
  border: 1px solid var(--ub-border);
  background: var(--ub-surface-soft);
}
.preview button {
  position: absolute;
  top: -6px;
  right: -6px;
  width: 24px;
  height: 24px;
  border: 2px solid var(--ub-surface);
  border-radius: 50%;
  background: var(--ub-ink);
  color: var(--ub-canvas);
  display: grid;
  place-items: center;
  cursor: pointer;
}
.preview button:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}
@media (prefers-reduced-motion: reduce) {
  .attach-btn {
    transition: none;
  }
}
</style>
