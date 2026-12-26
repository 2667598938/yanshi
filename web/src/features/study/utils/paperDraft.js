import { localAccountScope } from '../../../platform/db'

// Keep study notes out of URLs, history and persistent storage.
let pending = null
export function preparePaperMistake(row) {
  pending = { scope: localAccountScope(), row }
}

export function takePaperMistake(id) {
  const draft = pending
  pending = null
  if (draft?.scope.isCurrent() && String(draft.row.id) === id) return draft.row
}
