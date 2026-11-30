<script setup>
import { onMounted, ref } from 'vue'
import { useToast } from '../composables/useToast'
import { DEFAULT_MAJOR_TRACK, MAJOR_TRACKS } from '../data/subjects'
import { useLearningSettingsStore } from '../stores/learningSettings'

const settings = useLearningSettingsStore()
const { toast } = useToast()
const saving = ref(false)

onMounted(() => settings.load().catch((error) => toast(error.message || '专业方向读取失败')))

async function changeTrack(event) {
  const select = event.target
  saving.value = true
  try {
    await settings.save({ majorTrack: select.value })
  } catch (error) {
    select.value = settings.value.majorTrack || DEFAULT_MAJOR_TRACK
    toast(error.message || '专业方向保存失败，请重试')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <label class="track-select">
    <span>专业方向</span>
    <select class="input" :value="settings.value.majorTrack || DEFAULT_MAJOR_TRACK" :disabled="saving" @change="changeTrack">
      <option v-for="(track, id) in MAJOR_TRACKS" :key="id" :value="id">{{ track.label }}</option>
    </select>
  </label>
</template>

<style scoped>
.track-select { display: grid; gap: 6px; min-width: 0; font-size: 14px; font-weight: 600; }
.track-select select { width: 100%; min-width: 0; }
</style>
