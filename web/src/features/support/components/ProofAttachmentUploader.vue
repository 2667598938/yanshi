<script setup>
import { ref } from 'vue'
import { ImagePlus, X } from 'lucide-vue-next'
import { attachmentApi } from '../../../api'
import BlobImage from '../../../shared/ui/BlobImage.vue'
import { useToast } from '../../../shared/composables/useToast'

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
  padding: 8px 11px;
  border: 1px dashed var(--line, #d7dbe7);
  border-radius: 9px;
  color: var(--sub, #667085);
  font-size: 13px;
  cursor: pointer;
}
.attach-btn.disabled {
  opacity: 0.58;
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
  border-radius: 10px;
  border: 1px solid var(--line, #d7dbe7);
}
.preview button {
  position: absolute;
  top: -5px;
  right: -5px;
  width: 20px;
  height: 20px;
  border: none;
  border-radius: 50%;
  background: #1f2937;
  color: #fff;
  display: grid;
  place-items: center;
  cursor: pointer;
}
.preview button:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}
</style>
