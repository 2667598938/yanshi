<script setup>
// 付款凭证与工单截图只在当前授权、当前页面可见时暂存。无 IndexedDB、直链或旧图兜底。
import { onBeforeUnmount, ref, watch } from 'vue'
import { attachmentApi } from '../api'
import { fetchBlob } from '../api/http'
import { localAccountScope } from '../db'
import { useAuthStore } from '../stores/auth'
const props = defineProps({ src: String, alt: String })
const auth = useAuthStore()
const owner = auth.user?.id
const scope = localAccountScope()
const image = ref(null)
const url = ref('')
const failed = ref(false)
let generation = 0
let offline = navigator.onLine === false
let away = false
let pending = false

function clear() {
  generation++
  pending = false
  failed.value = false
  // pagehide 时立即移除，不能等到浏览器保存页面快照之后。
  image.value?.removeAttribute('src')
  if (url.value) URL.revokeObjectURL(url.value)
  url.value = ''
}
function canRead() {
  return (
    owner && owner === auth.user?.id && scope.isCurrent() && !offline && !away && !document.hidden
  )
}
async function read() {
  if (!canRead() || pending || url.value) return
  const key = props.src
  if (!key || /^(?:[a-z][a-z\d+.-]*:|\/)/i.test(key.trim())) {
    failed.value = true
    return
  }
  const run = ++generation
  pending = true
  failed.value = false
  try {
    const blob = await fetchBlob(attachmentApi.viewUrl(key), { proof: true })
    if (run === generation && canRead()) url.value = URL.createObjectURL(blob)
  } catch {
    if (run === generation && canRead()) failed.value = true
  } finally {
    if (run === generation) pending = false
  }
}
const events = {
  offline() {
    offline = true
    clear()
  },
  online() {
    offline = false
    read()
  },
  pagehide() {
    away = true
    clear()
  },
  pageshow() {
    away = false
    read()
  },
}
function visibility() {
  if (document.hidden) clear()
  else read()
}
for (const [name, fn] of Object.entries(events)) window.addEventListener(name, fn)
document.addEventListener('visibilitychange', visibility)
watch(
  [() => props.src, () => auth.user?.id],
  () => {
    clear()
    read()
  },
  { immediate: true, flush: 'sync' },
)
onBeforeUnmount(() => {
  for (const [name, fn] of Object.entries(events)) window.removeEventListener(name, fn)
  document.removeEventListener('visibilitychange', visibility)
  clear()
})
</script>

<template>
  <img v-if="url" ref="image" :src="url" :alt="alt" />
  <span v-else-if="failed" role="status"
    >{{ alt || '附件' }}暂不可查看，请确认权限或稍后重试。</span
  >
</template>
