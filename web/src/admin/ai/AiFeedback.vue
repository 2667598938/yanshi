<script setup>
defineProps({ busy: Boolean, error: String, success: String })
</script>

<template>
  <p v-if="busy" class="ai-feedback" role="status">正在处理…</p>
  <p v-if="error" class="ai-error" role="alert">{{ error }}</p>
  <p v-if="success" class="ai-success" role="status">{{ success }}</p>
</template>
