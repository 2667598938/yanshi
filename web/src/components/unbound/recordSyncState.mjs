/** Pure status mapping. A cloud revision is required to display cloud confirmation. */
export function recordSyncState({ record, queued, conflict, guest, checking = false }) {
  if (checking) return 'checking'
  if (conflict || record?.conflict_flag || record?.validation_issue) return 'conflict'
  if (!record) return 'unknown'
  if (guest) return 'local'
  if (queued) return 'pending'
  if (Number.isInteger(record._rev) && record._rev > 0) return 'synced'
  return 'pending'
}
export const syncLabels = {
  checking: '核对保存状态',
  unknown: '记录状态待核对',
  conflict: '同步冲突，待处理',
  local: '本机已保存',
  pending: '本机已保存 · 待云端同步',
  synced: '云端已确认',
}
