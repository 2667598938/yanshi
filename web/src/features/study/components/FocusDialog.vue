<script setup>
import { onMounted, onBeforeUnmount, ref } from 'vue'

const props = defineProps({ busy: Boolean, label: { type: String, required: true } })
const emit = defineEmits(['dismiss'])
const dialog = ref(null)
onMounted(() => dialog.value.showModal())
onBeforeUnmount(() => dialog.value?.close())

function dismiss() {
  if (!props.busy) emit('dismiss')
}
function clickBackdrop(event) {
  const bounds = event.currentTarget.getBoundingClientRect()
  if (
    event.clientX < bounds.left ||
    event.clientX > bounds.right ||
    event.clientY < bounds.top ||
    event.clientY > bounds.bottom
  )
    dismiss()
}
</script>

<template>
  <dialog
    ref="dialog"
    :aria-label="label"
    :aria-busy="busy"
    @cancel.prevent="dismiss"
    @click.self="clickBackdrop"
  >
    <slot />
  </dialog>
</template>

<style scoped>
dialog {
  position: fixed;
  inset: auto 0 0;
  width: min(100%, 520px);
  max-width: none;
  max-height: calc(100dvh - 24px);
  margin: 0 auto;
  overflow: auto;
  padding: 22px 18px calc(22px + env(safe-area-inset-bottom));
  border: 1px solid var(--focus-line);
  border-radius: 22px 22px 0 0;
  background: var(--focus-surface, #fff);
  color: var(--focus-ink, #422530);
  box-shadow: 0 10px 40px #1609114d;
}
dialog::backdrop {
  background: #20111c8f;
}
</style>
