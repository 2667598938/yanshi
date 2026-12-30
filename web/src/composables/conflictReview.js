import { computed, reactive } from 'vue'
import { syncState } from '../sync/engine'

// Use the exact snapshot, never a reusable record ID. Replaced or signed-out
// snapshots can be collected without keeping a second copy of their contents.
const deferred = reactive(new WeakSet())
export const visibleConflicts = computed(() =>
  syncState.pendingConflicts.filter((entry) => !deferred.has(entry)),
)
export const deferredCount = computed(
  () => syncState.pendingConflicts.length - visibleConflicts.value.length,
)

export function deferConflict(entry) {
  deferred.add(entry)
}

export function reopenConflicts() {
  for (const entry of syncState.pendingConflicts) deferred.delete(entry)
}
