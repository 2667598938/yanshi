<script setup>
import { ref, watch } from 'vue'
import { attachmentApi } from '../api'
import { fetchBlob } from '../api/http'
import { useAuthStore } from '../stores/auth'

defineOptions({ inheritAttrs: false })
const props = defineProps({ imageKey: { type: String, required: true } })
const auth = useAuthStore()
const src = ref('')
const failed = ref(false)

// Keep campaign artwork on the authenticated attachment endpoint, including
// when a cached legacy response contains a personal key or an external URL.
watch(
  [() => props.imageKey, () => auth.sessionGeneration, () => auth.user?.id],
  async ([key], _, onCleanup) => {
    let active = true
    let url
    onCleanup(() => {
      active = false
      if (url) URL.revokeObjectURL(url)
    })
    src.value = ''
    failed.value = !/^ops\/\d+\/[a-f0-9]{32}\.jpg$/.test(key)
    if (failed.value) return
    try {
      const image = await fetchBlob(attachmentApi.viewUrl(key))
      if (!active) return
      url = URL.createObjectURL(image)
      src.value = url
    } catch {
      if (active) failed.value = true
    }
  },
  { immediate: true },
)
</script>

<template>
  <slot v-if="failed" />
  <img v-else-if="src" v-bind="$attrs" :key="src" :src="src" alt="" @error="failed = true" />
</template>
