<script setup>
import { ref, watch, nextTick } from 'vue'

const props = defineProps({ modelValue: { type: String, default: null } })
const emit = defineEmits(['update:modelValue'])
const field = ref(null)
let previousFocus = null
function selectAll() {
  field.value?.focus({ preventScroll: true })
  field.value?.select()
  field.value?.setSelectionRange(0, props.modelValue?.length || 0)
}
function close() {
  emit('update:modelValue', null)
  previousFocus?.focus?.({ preventScroll: true })
}
watch(
  () => props.modelValue,
  async (value) => {
    if (value === null) return
    previousFocus = document.activeElement
    await nextTick()
    selectAll()
  },
  { immediate: true },
)
</script>

<template>
  <div v-if="modelValue !== null" class="copy-mask" @click.self="close" @keydown.esc="close">
    <section role="dialog" aria-modal="true" aria-label="手动复制" class="copy-dialog">
      <h2>手动复制</h2>
      <p>请长按下面的内容选择“复制”，电脑可按 Ctrl+C 或 ⌘C。</p>
      <textarea ref="field" :value="modelValue" readonly rows="3" aria-label="待复制内容" />
      <div class="copy-actions">
        <button type="button" class="ub-btn ub-btn--secondary" @click="selectAll">全选</button>
        <button type="button" class="ub-btn ub-btn--primary" @click="close">关闭</button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.copy-mask {
  position: fixed;
  inset: 0;
  z-index: 2000;
  background: rgba(16, 24, 40, 0.45);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}
.copy-dialog {
  width: 100%;
  max-width: 420px;
  padding: 22px 20px 18px;
  border-radius: var(--ub-radius-xl);
  border: 1px solid var(--ub-border);
  background: var(--ub-surface);
  color: var(--ub-ink);
  box-shadow: var(--ub-shadow-raised);
  animation: copy-in 220ms var(--ub-ease-control) both;
}
@keyframes copy-in {
  from {
    opacity: 0;
    transform: translateY(8px);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
.copy-dialog h2 {
  margin: 0 0 10px;
  font-size: var(--ub-text-md);
  font-weight: var(--ub-weight-heading);
  letter-spacing: var(--ub-tracking-tight);
}
.copy-dialog p {
  margin: 0 0 14px;
  font-size: var(--ub-text-sm);
  line-height: var(--ub-leading-normal);
  color: var(--ub-sub);
}
.copy-dialog textarea {
  width: 100%;
  box-sizing: border-box;
  padding: 12px;
  border: 1px solid var(--ub-border);
  border-radius: var(--ub-radius-md);
  background: var(--ub-field);
  color: var(--ub-ink);
  resize: vertical;
  font: inherit;
  font-size: var(--ub-text-md);
  user-select: text;
  -webkit-user-select: text;
}
.copy-dialog textarea:focus {
  border-color: var(--ub-focus);
  box-shadow: var(--ub-focus-ring);
  outline: none;
}
.copy-actions {
  display: flex;
  gap: 10px;
  justify-content: flex-end;
  margin-top: 14px;
}
@media (prefers-reduced-motion: reduce) {
  .copy-dialog {
    animation: none;
  }
}
</style>
