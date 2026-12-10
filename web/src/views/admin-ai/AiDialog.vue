<script setup>
import { onMounted, ref } from 'vue'
import { X } from 'lucide-vue-next'

defineProps({ title: String, busy: Boolean, error: String })
const emit = defineEmits(['dismiss'])
const dialog = ref(null)
onMounted(() => dialog.value.showModal())
</script>

<template>
  <dialog
    ref="dialog"
    class="ai-dialog"
    aria-labelledby="ai-dialog-title"
    @cancel.prevent="!busy && emit('dismiss')"
  >
    <div class="ai-dialog-head">
      <h2 id="ai-dialog-title">{{ title }}</h2>
      <button
        type="button"
        class="ub-btn ub-btn--secondary ub-btn--sm ai-icon-button"
        aria-label="关闭"
        :disabled="busy"
        @click="emit('dismiss')"
      >
        <X :size="18" />
      </button>
    </div>
    <p v-if="error" class="ai-error" role="alert">{{ error }}</p>
    <slot />
  </dialog>
</template>
