<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { mountFinishMotion } from './finishMotion.mjs'
const props = defineProps({
  mode: { type: String, required: true },
  celebrate: { type: Boolean, default: true },
})
const art = ref(null)
let motion
onMounted(() => {
  motion = mountFinishMotion(art.value, props.mode, { celebrate: props.celebrate })
})
onBeforeUnmount(() => motion?.dispose())
</script>
<template><div ref="art" class="focus-celebration" aria-hidden="true" /></template>
<style scoped>
.focus-celebration {
  width: min(100%, 360px);
  margin: auto;
}
.focus-celebration :deep(svg) {
  display: block;
  width: 100%;
  height: auto;
}
</style>
