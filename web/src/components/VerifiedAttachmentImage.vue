<script setup>
import { ref, watch } from 'vue'
import { attachmentApi } from '../api'
import { fetchBlob } from '../api/http'
import { localMistakeImage, ownedMistakeImage } from '../utils/mistakeCopy'
import { useAuthStore } from '../stores/auth'

defineOptions({ inheritAttrs: false })
const props = defineProps({
  imageKey: { type: [String, Blob], required: true },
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

// Remote keys require a fresh authenticated read. Local originals stay on
// this device until their version has been selected for synchronization.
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
    const local = props.mistake && auth.user?.id && localMistakeImage(key)
    failed.value = props.mistake
      ? !local && !ownedMistakeImage(key, auth.user?.id)
      : !/^ops\/\d+\/[a-f0-9]{32}\.jpg$/.test(key)
    if (failed.value) return emit('unavailable')
    try {
      const image = local ? key : await fetchBlob(attachmentApi.viewUrl(key))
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
