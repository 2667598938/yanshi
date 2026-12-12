<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'

const props = defineProps({ label: { type: String, required: true }, busy: Boolean })
const emit = defineEmits(['dismiss'])
const dialog = ref(null)
const closeButton = ref(null)
let opener
let oldOverflow
function dismiss() {
  if (!props.busy) emit('dismiss')
}
function backdrop(e) {
  if (e.target !== dialog.value) return
  const b = dialog.value.getBoundingClientRect()
  if (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom)
    dismiss()
}
function cycleTab(e) {
  const controls = [
    ...dialog.value.querySelectorAll(
      'button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), a[href]',
    ),
  ].filter((el) => el.getClientRects().length)
  if (!controls.length) {
    e.preventDefault()
    return
  }
  const first = controls[0],
    last = controls.at(-1)
  if (
    (e.shiftKey && document.activeElement === first) ||
    (!e.shiftKey && document.activeElement === last)
  ) {
    e.preventDefault()
    ;(e.shiftKey ? last : first).focus()
  }
}
onMounted(() => {
  opener = document.activeElement
  oldOverflow = document.documentElement.style.overflow
  document.documentElement.style.overflow = 'hidden'
  dialog.value.showModal()
  closeButton.value.focus({ preventScroll: true })
})
onBeforeUnmount(() => {
  dialog.value?.close()
  document.documentElement.style.overflow = oldOverflow
  if (opener?.isConnected) opener.focus({ preventScroll: true })
})
</script>
<template>
  <dialog
    ref="dialog"
    aria-labelledby="room-manage-title"
    @keydown.tab="cycleTab"
    @cancel.prevent="dismiss"
    @click="backdrop"
  >
    <header class="room-manage-head">
      <h2 id="room-manage-title">{{ label }}</h2>
      <button
        ref="closeButton"
        type="button"
        aria-label="关闭房间设置"
        :disabled="busy"
        @click="dismiss"
      >
        关闭
      </button>
    </header>
    <slot />
  </dialog>
</template>
<style scoped>
dialog {
  position: fixed;
  inset: auto 0 0;
  margin: 0 auto;
  border: 1px solid var(--line);
  box-sizing: border-box;
  overscroll-behavior: contain;
  color: var(--ink);
  background: var(--card, #fff);
}
dialog::backdrop {
  background: rgba(30, 27, 75, 0.45);
}
.room-manage-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}
.room-manage-head h2 {
  margin: 0;
  font-size: 20px;
}
.room-manage-head button {
  min-width: 44px;
  min-height: 44px;
  background: var(--card, #fff);
  border: 1px solid var(--line);
  border-radius: 10px;
  color: inherit;
}
.room-manage-head button:focus-visible {
  outline: 2px solid var(--primary);
  outline-offset: 2px;
}
</style>
