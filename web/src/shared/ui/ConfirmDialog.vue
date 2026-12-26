<script setup>
import { onMounted, onBeforeUnmount } from 'vue'
import { confirmState, confirmOk, confirmCancel } from '../composables/useConfirm'

function onKey(e) {
  if (e.key === 'Escape') confirmCancel()
  if (e.key === 'Enter' && confirmState.kind !== 'input') confirmOk()
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <div v-if="confirmState.visible" class="cf-mask" @click.self="confirmCancel">
    <div class="cf-card" role="dialog" aria-modal="true">
      <div class="cf-title">{{ confirmState.message }}</div>
      <div v-if="confirmState.kind === 'input'" class="cf-input-wrap">
        <input
          v-model="confirmState.inputValue"
          data-testid="confirm-input"
          class="input"
          :placeholder="confirmState.inputPlaceholder"
          @keyup.enter="confirmOk"
        />
        <p v-if="confirmState.error" class="cf-error">{{ confirmState.error }}</p>
      </div>
      <div class="cf-actions">
        <button class="cf-btn cancel" data-testid="confirm-cancel" @click="confirmCancel">
          {{ confirmState.cancelLabel }}
        </button>
        <button
          class="cf-btn ok"
          :class="{ danger: confirmState.danger }"
          data-testid="confirm-ok"
          @click="confirmOk"
        >
          {{ confirmState.confirmLabel }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.cf-mask {
  position: fixed;
  inset: 0;
  z-index: 9999;
  background: rgba(21, 36, 60, 0.42);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  backdrop-filter: blur(2px);
}
.cf-card {
  width: 100%;
  max-width: 420px;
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
