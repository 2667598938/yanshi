<script setup>
import { onMounted, ref } from 'vue'
import { useToast } from '../../../shared/composables/useToast'
import { DEFAULT_MAJOR_TRACK, MAJOR_TRACKS } from '../../study/data/subjects'
import { useLearningSettingsStore } from '../../study/stores/learningSettings'

const settings = useLearningSettingsStore()
const { toast } = useToast()
const saving = ref(false)
defineProps({ pills: Boolean })
const shortLabels = {
  general: '通用考研',
  stem: '理工科',
  econ: '经管396',
  cs408: '计算机408',
  edu_med: '教医法硕',
}

onMounted(() => settings.load().catch((error) => toast(error.message || '专业方向读取失败')))

async function changeTrack(id, select) {
  if (saving.value || id === (settings.value.majorTrack || DEFAULT_MAJOR_TRACK)) return
  saving.value = true
  try {
    await settings.save({ majorTrack: id })
  } catch (error) {
    if (select) select.value = settings.value.majorTrack || DEFAULT_MAJOR_TRACK
    toast(error.message || '专业方向保存失败，请重试')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div v-if="pills" class="track-select" role="group" aria-label="专业方向">
    <button
      v-for="(track, id) in MAJOR_TRACKS"
      :key="id"
      type="button"
      :title="track.label"
      :aria-pressed="id === (settings.value.majorTrack || DEFAULT_MAJOR_TRACK)"
      :disabled="saving"
      @click="changeTrack(id)"
    >
      {{ shortLabels[id] }}
    </button>
  </div>
  <label v-else class="track-select">
    <span>专业方向</span>
    <select
      class="input"
      :value="settings.value.majorTrack || DEFAULT_MAJOR_TRACK"
      :disabled="saving"
      @change="changeTrack($event.target.value, $event.target)"
    >
      <option v-for="(track, id) in MAJOR_TRACKS" :key="id" :value="id">{{ track.label }}</option>
    </select>
  </label>
</template>

<style scoped>
.track-select {
  display: grid;
  gap: 6px;
  min-width: 0;
  font-size: 14px;
  font-weight: 600;
}
.track-select select {
  width: 100%;
  min-width: 0;
}
.track-select[role='group'] {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.track-select button {
  min-height: 36px;
  padding: 4px 12px;
  border: 1px solid var(--line);
  border-radius: 999px;
  color: var(--sub);
  background: var(--glass);
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}
.track-select button[aria-pressed='true'] {
  background: var(--primary-grad);
  color: white;
  border-color: transparent;
}
</style>
