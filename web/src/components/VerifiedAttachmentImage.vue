<script setup>
import { ref, watch } from 'vue'
import { attachmentApi } from '../api'
import { fetchBlob } from '../api/http'
import { ownedMistakeImage } from '../utils/mistakeCopy'
import { useAuthStore } from '../stores/auth'

defineOptions({ inheritAttrs: false })
const props = defineProps({
  imageKey: { type: String, required: true },
  mistake: Boolean,
})
const emit = defineEmits(['decoded', 'unavailable'])
const auth = useAuthStore()
const src = ref('')
const failed = ref(false)

function unavailable() {
  failed.value = true
  emit('unavailable')
}

// Always verify through the authenticated endpoint. A cached thumbnail
// alone cannot establish whether an attachment is still available.
watch(
  [() => props.imageKey, () => auth.sessionGeneration, () => auth.user?.id, () => props.mistake],
  async ([key], _, onCleanup) => {
    let active = true
    let url
    onCleanup(() => {
      active = false
      if (url) URL.revokeObjectURL(url)
    })
    src.value = ''
    failed.value = props.mistake
      ? !ownedMistakeImage(key, auth.user?.id)
      : !/^ops\/\d+\/[a-f0-9]{32}\.jpg$/.test(key)
    if (failed.value) return emit('unavailable')
    try {
      const image = await fetchBlob(attachmentApi.viewUrl(key))
      if (!active) return
      url = URL.createObjectURL(image)
      src.value = url
    } catch {
      if (active) unavailable()
    }
  },
  { immediate: true },
)
</script>

<template>
  <slot v-if="failed" />
  <img
    v-else-if="src"
    v-bind="$attrs"
    :key="src"
    :src="src"
    :alt="mistake ? '错题配图' : ''"
    @load="emit('decoded', imageKey)"
    @error="unavailable"
  />
</template>
