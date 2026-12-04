<script setup>
import { useTimerStore } from '../stores/timer'
const timer = useTimerStore()
</script>

<template>
  <div v-if="timer.failedFinish" class="privacy-banner timer-save-issue" role="alert">
    <span>本次计时尚未保存，计时仍保留在本机。{{ timer.failedFinish.message }}</span>
    <button type="button" class="btn btn-outline btn-sm" :disabled="timer.persisting" @click="timer.retryFinish()">{{ timer.persisting ? '正在保存…' : '重试保存' }}</button>
  </div>
</template>

<style scoped>
.timer-save-issue { display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 8px; line-height: 1.5; }
.timer-save-issue span { min-width: 0; overflow-wrap: anywhere; }
.timer-save-issue button { flex-shrink: 0; }
</style>
