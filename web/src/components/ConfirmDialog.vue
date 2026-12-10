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
          class="ub-input"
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
  background: rgba(16, 24, 40, 0.45);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}
.cf-card {
  width: 100%;
  max-width: 420px;
  background: var(--ub-surface);
  color: var(--ub-ink);
  border: 1px solid var(--ub-border);
  border-radius: var(--ub-radius-xl);
  box-shadow: var(--ub-shadow-raised);
  padding: 22px 20px 18px;
  animation: cf-in 220ms var(--ub-ease-control) both;
}
@keyframes cf-in {
  from {
    opacity: 0;
    transform: translateY(8px);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
.cf-title {
  font-size: var(--ub-text-body);
  font-weight: var(--ub-weight-semibold);
  color: var(--ub-ink);
  line-height: var(--ub-leading-normal);
  margin-bottom: 14px;
  overflow-wrap: anywhere;
}
.cf-input-wrap .ub-input {
  width: 100%;
  box-sizing: border-box;
}
.cf-error {
  margin: 6px 0 0;
  font-size: var(--ub-text-sm);
  color: var(--ub-danger);
}
.cf-actions {
  display: flex;
  gap: 10px;
  margin-top: 16px;
}
.cf-btn {
  flex: 1;
  min-height: var(--ub-btn-h);
  padding: 0 12px;
  border-radius: var(--ub-radius-md);
  border: 1px solid transparent;
  font: inherit;
  font-size: var(--ub-text-body);
  font-weight: var(--ub-weight-semibold);
  cursor: pointer;
  transition:
    transform var(--ub-duration-press) var(--ub-ease-press),
    background-color 160ms ease,
    border-color 160ms ease;
}
.cf-btn:active {
  transform: scale(0.98);
}
.cf-btn:focus-visible {
  outline: 2px solid var(--ub-focus);
  outline-offset: 3px;
}
.cf-btn.cancel {
  background: var(--ub-surface);
  border-color: var(--ub-border);
  color: var(--ub-ink);
}
.cf-btn.cancel:hover {
  background: var(--ub-blue-soft);
  border-color: var(--ub-border-strong);
  color: var(--ub-link);
}
.cf-btn.ok {
  background: var(--ub-blue);
  color: #fff;
  box-shadow: var(--ub-shadow-primary);
}
.cf-btn.ok.danger {
  background: #b53333; /* 语义危险色常量，深色白字保对比 */
  box-shadow: none;
}
@media (prefers-color-scheme: dark) {
  .cf-btn.ok:not(.danger) {
    background: var(--ub-blue-deep);
  }
}
@media (prefers-reduced-motion: reduce) {
  .cf-card {
    animation: none;
  }
  .cf-btn {
    transition: none;
  }
}
</style>
