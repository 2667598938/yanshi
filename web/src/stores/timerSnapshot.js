// The per-account active snapshot never enters sessions, the outbox or cloud sync.
// A missing row is legacy localStorage. A null value means the round really ended.
const ACTIVE_KEY = 'focus:active:v1'

export async function activeSnapshot(db, fallback) {
  const record = await db.syncMeta.get(ACTIVE_KEY)
  return record ? record.value : fallback()
}

export function sameSnapshot(previous, next) {
  return (
    !!previous &&
    !!next &&
    previous.id === next.id &&
    previous.startedAt === next.startedAt &&
    previous.leaseClaimId === next.leaseClaimId &&
    previous.localRevision === next.localRevision &&
    (!previous.leaseGeneration || previous.leaseGeneration === next.leaseGeneration)
  )
}

export function writeActive(db, value) {
  return db.syncMeta.put({ key: ACTIVE_KEY, value })
}

// Serialize readback and publication with other tabs. A late receipt must never
// publish its own copy after the next round has committed.
export function mirrorActive(scope, key) {
  return scope.db
    .transaction('rw', scope.db.syncMeta, async () => {
      const row = await scope.db.syncMeta.get(ACTIVE_KEY)
      if (!row || !scope.isCurrent()) return
      if (row.value) localStorage.setItem(key, JSON.stringify(row.value))
      else localStorage.removeItem(key)
    })
    .catch(() => {
      // The authoritative IDB transaction already committed; reload repairs the mirror.
    })
}
