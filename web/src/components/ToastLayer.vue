<script setup>
import { watch } from 'vue'
import { useAuthStore } from '../stores/auth'
import { toastState } from '../composables/useToast'

// A visible toast can include a newly issued room code.
const auth = useAuthStore()
watch(
  () => auth.sessionGeneration,
  () => {
    toastState.list.length = 0
  },
  { flush: 'sync' },
)
</script>

<template>
  <div class="toast-layer">
    <div v-for="t in toastState.list" :key="t.id" class="toast">{{ t.msg }}</div>
  </div>
</template>
