// Only the signed-in account's local database holds these records. No syncType or outbox.
export const draftPrefix = 'mistake:draft:v1:'

export class MistakeDraftConflict extends Error {
  constructor() {
    super('草稿已在其他页面变更或收录。请先复制需要的内容，再重新打开。')
  }
}

// Check and consume inside the caller's write transaction. Two windows may have
// restored the same draft. Neither may silently replace or submit a stale copy.
export async function checkDraft(table, handle) {
  const { key, owner } = handle
  const row = await table.get(key)
  // A preceding flush in this window can commit while this transaction waits.
  const revision = handle.revision
  if (
    !key.startsWith(draftPrefix) ||
    !owner ||
    (revision === 0 ? !!row : row?.revision !== revision || row.owner !== owner)
  )
    throw new MistakeDraftConflict()
}
