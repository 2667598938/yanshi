<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import { ownerInspirationImage } from '../api/owner'
const props = defineProps({ id: { type: Number, required: true }, token: { type: String, required: true }, revision: { type: String, required: true } })
const emit = defineEmits(['loaded', 'failed', 'session-invalid'])
const url = ref(''), error = ref(''), loading = ref(false)
let sequence = 0, controller
function erase() { if (url.value) URL.revokeObjectURL(url.value); url.value = '' }
async function load() {
  const current = ++sequence
  controller?.abort(); controller = new AbortController(); erase(); error.value = ''; loading.value = true
  try {
    const blob = await ownerInspirationImage(props.id, props.token, controller.signal)
    if (current !== sequence) return
    url.value = URL.createObjectURL(blob)
  } catch (e) {
    if (current !== sequence) return
    error.value = e.message; emit('failed')
    if (e.status === 401) emit('session-invalid')
  } finally { if (current === sequence) loading.value = false }
}
function imageLoaded(event) { if (url.value && event.target.currentSrc === url.value) emit('loaded') }
function imageError(event) { if (event.target.currentSrc !== url.value) return; erase(); error.value = '投稿配图无法显示'; emit('failed') }
watch(() => [props.id, props.token, props.revision], load, { immediate: true })
onBeforeUnmount(() => { sequence += 1; controller?.abort(); erase() })
</script>
<template><div class="owner-content-image"><p v-if="loading" role="status">正在读取投稿配图…</p><img v-if="url" :key="url" :src="url" alt="当前励志投稿配图" @load="imageLoaded" @error="imageError" /><p v-if="error" role="alert">{{ error }} <button type="button" class="btn btn-outline" @click="load">重新读取配图</button></p></div></template>
<style scoped>img{max-width:100%;max-height:360px;object-fit:contain;border-radius:10px}[role=alert]{color:#a12030}</style>
