<script setup>
import { ref, watchPostEffect, onBeforeUnmount } from 'vue'
import { confirmState, confirmOk, confirmCancel } from '../composables/useConfirm'

const dialog = ref(null)
const cancel = ref(null)
let opener = null
let shown = 0

function close() {
  if (!shown) return
  shown = 0
  if (dialog.value?.open) dialog.value.close()
  if (opener?.isConnected) opener.focus({ preventScroll: true })
  opener = null
}

watchPostEffect(() => {
  const el = dialog.value
  if (!el) return
  if (!confirmState.visible) return close()
  if (shown === confirmState.requestId) return
  if (!shown) opener = document.activeElement
  shown = confirmState.requestId
  if (!el.open) el.showModal()
  cancel.value?.focus()
})
onBeforeUnmount(close)
function dismiss(e) {
  if (e.detail > 1 || shown !== confirmState.requestId) return
  confirmCancel()
}
function accept(e) {
  if (e.detail > 1 || shown !== confirmState.requestId) return
  confirmOk()
}
function submitInput(e) {
  if (e.isComposing || e.keyCode === 229) return
  e.preventDefault()
  if (!e.repeat && shown === confirmState.requestId) confirmOk()
}
function backdrop(e) {
  if (e.target !== dialog.value) return
  const box = dialog.value.getBoundingClientRect()
  if (
    e.clientX < box.left ||
    e.clientX > box.right ||
    e.clientY < box.top ||
    e.clientY > box.bottom
  )
    confirmCancel()
}
</script>

<template>
  <dialog
    ref="dialog"
    class="cf-card"
    aria-labelledby="confirm-dialog-title"
    @cancel.prevent="confirmCancel"
    @click="backdrop"
    @keydown.enter="$event.repeat && $event.preventDefault()"
  >
    <div v-if="confirmState.visible" :key="confirmState.requestId">
      <div id="confirm-dialog-title" class="cf-title">{{ confirmState.message }}</div>
      <div v-if="confirmState.kind === 'input'" class="cf-input-wrap">
        <input
          v-model="confirmState.inputValue"
          data-testid="confirm-input"
          class="input"
          :placeholder="confirmState.inputPlaceholder"
          aria-labelledby="confirm-dialog-title"
          :aria-invalid="!!confirmState.error"
          :aria-describedby="confirmState.error ? 'confirm-dialog-error' : undefined"
          @keydown.enter="submitInput"
        />
        <p v-if="confirmState.error" id="confirm-dialog-error" class="cf-error" role="alert">
          {{ confirmState.error }}
        </p>
      </div>
      <div class="cf-actions">
        <button
          ref="cancel"
          type="button"
          class="cf-btn cancel"
          data-testid="confirm-cancel"
          @click="dismiss"
        >
          {{ confirmState.cancelLabel }}
        </button>
        <button
          type="button"
          class="cf-btn ok"
          :class="{ danger: confirmState.danger }"
          data-testid="confirm-ok"
          @click="accept"
        >
          {{ confirmState.confirmLabel }}
        </button>
      </div>
    </div>
  </dialog>
</template>

<style scoped>
.cf-card::backdrop {
  background: rgba(21, 36, 60, 0.42);
  backdrop-filter: blur(2px);
}
.cf-card {
  width: calc(100% - 40px);
  max-width: 420px;
  max-height: calc(100dvh - 40px);
  margin: auto;
  box-sizing: border-box;
  color: var(--ink);
  border: 1px solid var(--line);
  background: var(--card);
  border-radius: var(--radius);
  box-shadow: 0 12px 36px rgba(22, 41, 77, 0.22);
  padding: 20px 18px 18px;
}
.cf-title {
  font-size: 15px;
  font-weight: 700;
  color: var(--night);
  line-height: 1.6;
  margin-bottom: 14px;
}
.cf-input-wrap .input {
  width: 100%;
  box-sizing: border-box;
}
.cf-error {
  margin: 6px 0 0;
  font-size: 13px;
  color: var(--red, #dc2626);
}
.cf-actions {
  display: flex;
  gap: 10px;
  margin-top: 16px;
}
.cf-btn {
  flex: 1;
  padding: 11px 8px;
  border-radius: var(--radius-sm);
  border: none;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
}
.cf-btn.cancel {
  background: #eef2f7;
  color: var(--sub);
}
.cf-btn.ok {
  background: var(--primary);
  color: #fff;
}
.cf-btn.ok.danger {
  background: var(--red, #dc2626);
}
</style>
