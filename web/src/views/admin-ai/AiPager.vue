<script setup>
defineProps({ page: Number, pages: Number, previous: Boolean, next: Boolean, busy: Boolean })
const emit = defineEmits(['move'])
</script>

<template>
  <nav class="ai-pager" aria-label="表格分页">
    <button
      type="button"
      class="ub-btn ub-btn--secondary ub-btn--sm"
      :disabled="busy || !previous"
      @click="emit('move', -1)"
    >
      上一页
    </button>
    <span
      >第 {{ page }} 页<template v-if="pages"> / 共 {{ pages }} 页</template></span
    >
    <button
      type="button"
      class="ub-btn ub-btn--secondary ub-btn--sm"
      :disabled="busy || !next"
      @click="emit('move', 1)"
    >
      下一页
    </button>
  </nav>
</template>
