<script setup>
import { ref, watch, onMounted, onBeforeUnmount } from 'vue'
import { activeAccountId, localAccountScope } from '../../db'
import { syncNow, waitForSync } from '../../sync/engine'
import { recordSyncState, syncLabels } from './recordSyncState.mjs'
const props = defineProps({ sessionId: { type: String, required: true } })
const status = ref('checking'),
  busy = ref(false)
let live = true,
  generation = 0,
  ticker
async function refresh() {
  const id = props.sessionId,
    scope = localAccountScope(),
    seq = ++generation,
    guest = activeAccountId() === null
  try {
    const [record, queued, conflict] = await Promise.all([
      scope.db.sessions.get(id),
      scope.db.outbox.where('recordId').equals(id).first(),
      scope.db.syncMeta.get(`conflict:${id}`),
    ])
    if (live && scope.isCurrent() && seq === generation && props.sessionId === id)
      status.value = recordSyncState({ record, queued: !!queued, conflict: !!conflict, guest })
  } catch {
    if (live && scope.isCurrent() && seq === generation) status.value = 'unknown'
  }
}
async function retry() {
  if (busy.value || status.value !== 'pending') return
  busy.value = true
  try {
    await syncNow()
    await waitForSync()
  } finally {
    if (live) {
      busy.value = false
      await refresh()
    }
  }
}
watch(
  () => props.sessionId,
  () => {
    status.value = 'checking'
    refresh()
  },
)
onMounted(() => {
  refresh()
  ticker = setInterval(refresh, 2000)
})
onBeforeUnmount(() => {
  live = false
  generation++
  clearInterval(ticker)
})
</script>
<template>
  <div class="focus-sync-status" role="status">
    <span>{{ syncLabels[status] }}</span><button
      v-if="status === 'pending'"
      type="button"
      :disabled="busy"
      @click="retry"
    >
      {{ busy ? '同步中…' : '重试同步' }}
    </button>
  </div>
</template>
<style scoped>
.focus-sync-status {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 12px;
  color: var(--text-secondary, inherit);
  margin: 8px 0;
}
.focus-sync-status button {
  font: inherit;
  min-height: 44px;
  color: var(--primary);
  background: transparent;
  border: 0;
}
</style>
