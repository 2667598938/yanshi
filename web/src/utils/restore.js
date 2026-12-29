import { localAccountScope, activeAccountId } from '../db'
import { assertRestoreTargets, writeRecord } from '../sync/engine'
import { restorePreferences } from '../stores/learningSettings'
import { useAuthStore } from '../stores/auth'
import { validateTimedRecord } from './learningRecordValidation'
import { checkProfile } from './profileValidation'
import { parseGoalMinutes } from '../composables/useStudyGoal'

const TABLES = ['subjects', 'sessions', 'tasks', 'mistakes', 'timeNodes']

function restoreProfile(profile) {
  if (!profile || typeof profile !== 'object' || Array.isArray(profile))
    throw new Error('个人资料字段无效')
  const { privacy_mode, ...fields } = profile
  const { value, errors } = checkProfile(fields)
  const problem = Object.values(errors)[0]
  if (problem) throw new Error('备份中的' + problem)
  // 服务端仅允许本人已有的休息日原样回传，不能通过旧备份新设 0 分钟。
  if (value.daily_goal_min === 0) {
    const { user } = useAuthStore()
    if (!user || user.id !== activeAccountId() || parseGoalMinutes(user.daily_goal_min) !== 0)
      throw new Error('当前账号并非休息日，无法恢复备份中的零分钟目标')
  }
  return value
}

export function inspectBackup(backup) {
  if (!backup || backup.app !== 'yanshi' || ![3, 4, 5].includes(backup.version))
    throw new Error('不是支持的研时备份文件')
  if (backup.ownerId && String(backup.ownerId) !== String(activeAccountId()))
    throw new Error('请登录备份所属账号后恢复')
  const ids = new Set()
  const counts = {}
  for (const table of TABLES) {
    const rows = backup[table] ?? (table === 'timeNodes' && backup.version < 5 ? [] : undefined)
    if (!Array.isArray(rows)) throw new Error('备份数据不完整')
    counts[table] = rows.length
    for (const row of rows) {
      if (
        !row ||
        typeof row.id !== 'string' ||
        !row.id ||
        row.id.length > 500 ||
        ids.has(row.id) ||
        ['profile', 'learning-settings'].includes(row.id)
      )
        throw new Error('备份记录标识无效或重复')
      if (
        ['user_id', 'userId', 'password', 'token', 'apiKey', 'owner', 'revision'].some(
          (key) => key in row,
        )
      )
        throw new Error('备份包含不允许恢复的字段')
      ids.add(row.id)
    }
  }
  // Detect collisions before validating individual rows, including settings
  // which share the server's ID namespace with all learning records.
  for (const table of ['tasks', 'timeNodes'])
    for (const row of backup[table] ?? []) validateTimedRecord(table, row)
  if (ids.size > 20000) throw new Error('单次恢复最多20000条记录')
  if (backup.learningSettings != null) restorePreferences(backup.learningSettings)
  if (backup.profile != null) restoreProfile(backup.profile)
  return counts
}

function restoreTargets(backup) {
  const targets = new Map()
  for (const table of TABLES) for (const row of backup[table] ?? []) targets.set(row.id, table)
  if (backup.profile != null) targets.set('profile', 'kv')
  if (backup.learningSettings != null) targets.set('learning-settings', 'kv')
  return targets
}

export async function previewBackup(backup, scope) {
  scope.assertCurrent()
  const counts = inspectBackup(backup)
  const { db } = scope
  await db.transaction('r', [...TABLES, 'outbox', 'syncMeta'], () =>
    assertRestoreTargets(db, restoreTargets(backup)),
  )
  scope.assertCurrent()
  return counts
}

function restoreImage(value) {
  if (typeof value !== 'string' || value.length > 8 * 1024 * 1024)
    throw new Error('备份图片无效或过大')
  if (!value.startsWith('data:')) {
    if (!value || value.length > 2048 || /^javascript:/i.test(value))
      throw new Error('图片引用无效')
    return value
  }
  const match = /^data:(image\/(?:jpeg|png|webp));base64,([A-Za-z0-9+/=\r\n]+)$/.exec(value)
  if (!match) throw new Error('备份图片格式无效')
  let bytes
  try {
    bytes = Uint8Array.from(atob(match[2]), (char) => char.charCodeAt(0))
  } catch {
    throw new Error('备份图片损坏')
  }
  if (!bytes.length || bytes.length > 5 * 1024 * 1024) throw new Error('备份图片为空或过大')
  return new Blob([bytes], { type: match[1] })
}

export async function restoreBackup(
  backup,
  { overwrite = false, scope = localAccountScope() } = {},
) {
  scope.assertCurrent()
  const { db } = scope
  inspectBackup(backup)
  // 在进入事务前完成所有图片解码；任何损坏图片都会阻止整次恢复。
  const prepared = {}
  for (const table of TABLES) {
    prepared[table] = (backup[table] || []).map((source) => {
      const { _rev, type, ...row } = source
      if (table === 'mistakes') {
        for (const field of ['images', 'answerImages']) {
          if (row[field] && (!Array.isArray(row[field]) || row[field].length > 9))
            throw new Error('每组图片最多9张')
          row[field] = (row[field] || []).map(restoreImage)
        }
      }
      return row
    })
  }
  const result = { imported: 0, skipped: 0 }
  await db.transaction(
    'rw',
    ...TABLES.map((table) => db[table]),
    db.kv,
    db.outbox,
    db.syncMeta,
    async () => {
      scope.assertCurrent()
      // 预览后其他窗口仍可能写入。与实际导入共用同一事务重新核对。
      await assertRestoreTargets(db, restoreTargets(backup))
      scope.assertCurrent()
      for (const table of TABLES) {
        for (const row of prepared[table]) {
          const current = await db[table].get(row.id)
          if (current && !overwrite) {
            result.skipped += 1
            continue
          }
          scope.assertCurrent()
          await writeRecord(table, { ...row, _rev: current?._rev || 0 })
          result.imported += 1
        }
      }
      for (let [key, type, value] of [
        ['learning-settings', 'preferences', backup.learningSettings],
        ['profile', 'profile', backup.profile],
      ]) {
        if (value == null) continue
        value = type === 'profile' ? restoreProfile(value) : restorePreferences(value)
        const current = await db.kv.get(key)
        if (current && !overwrite) continue
        scope.assertCurrent()
        await writeRecord('kv', {
          key,
          id: key,
          syncType: type,
          value,
          _rev: current?._rev || 0,
          updatedAt: Date.now(),
        })
      }
      scope.assertCurrent()
    },
  )
  return result
}
