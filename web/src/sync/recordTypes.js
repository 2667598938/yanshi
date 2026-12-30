export const RECORD_TABLES = ['subjects', 'sessions', 'tasks', 'mistakes', 'timeNodes']
export const SETTING_KEYS = new Map([
  ['preferences', 'learning-settings'],
  ['profile', 'profile'],
])

// 云端按账号和 ID 定位版本。与写入共用事务，按页查其他表的主键，
// 不读错题正文或图片，也不把 kv 中的本地草稿误当作同步记录。
export async function conflictingIds(db, targets) {
  const conflicts = new Set()
  for (const table of RECORD_TABLES) {
    const ids = []
    for (const [id, target] of targets) if (table !== target) ids.push(id)
    if (!ids.length) continue
    for (const id of await db[table].where('id').anyOf(ids).primaryKeys()) conflicts.add(id)
  }
  for (const key of SETTING_KEYS.values())
    if (targets.has(key) && targets.get(key) !== 'kv') conflicts.add(key)
  return conflicts
}
