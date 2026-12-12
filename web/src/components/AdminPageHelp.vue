<script setup>
import { ref, useId } from 'vue'
defineProps({ title: { type: String, required: true } })
const id = useId(),
  trigger = ref(null),
  panel = ref(null)
function open() {
  if (!panel.value.open) panel.value.showModal()
}
function close() {
  panel.value.close()
}
function restore() {
  if (trigger.value?.isConnected) trigger.value.focus({ preventScroll: true })
}
defineExpose({ focusTrigger: restore })
</script>
<template>
  <button
    ref="trigger"
    type="button"
    class="btn btn-outline btn-sm help-trigger"
    aria-haspopup="dialog"
    :aria-label="title + '帮助'"
    @click="open"
  >
    {{ '查看帮助' }}
  </button>
  <dialog ref="panel" class="admin-page-help" :aria-labelledby="id" @close="restore">
    <h2 :id="id">{{ title }}帮助</h2>
    <div class="help-copy"><slot /></div>
    <button type="button" class="btn btn-primary" autofocus @click="close" @keydown.tab.prevent>
      {{ '关闭帮助' }}
    </button>
  </dialog>
</template>
<style scoped>
.help-trigger {
  min-height: 44px;
}
.admin-page-help {
  box-sizing: border-box;
  margin: auto;
  width: min(28rem, calc(100% - 2rem));
  max-height: calc(100dvh - 2rem);
  overflow: auto;
  padding: 1.25rem;
  border: 1px solid var(--line);
  border-radius: 16px;
  background: var(--card);
  color: var(--text);
}
.admin-page-help::backdrop {
  background: rgb(0 0 0 / 45%);
}
.help-copy {
  margin: 1rem 0;
  line-height: 1.65;
}
.help-copy :deep(p + p) {
  margin-top: 0.65rem;
}
</style>
