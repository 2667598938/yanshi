// 本地优先同步引擎：分表(subjects/sessions/tasks/mistakes) ↔ 通用 record。
// - 本地写库后 enqueueRecord/enqueueDelete，进入 outbox（同一条记录的多次改动合并为一条）
// - syncNow：先 push outbox（expectedRevision 乐观并发 + operationId 幂等），再 pull 全量按 revision 合并
// - 错题图片 Blob 不进同步体，只同步附件 key（图片上传见 api/attachment）
import { reactive } from 'vue'
import Dexie from 'dexie'
import { calibrateClock } from '../utils/clock'
import { db, localAccountScope, uid } from '../db'
import { syncApi } from '../api'
import { flushCommunity } from './community'
import { flushMistakeImages } from './attachments'
import { useAuthStore } from '../stores/auth'
import { toPlain as plain } from '../utils/plain'
import { isProvenMissedLegacyMigration } from '../utils/mistakeMigration'

const TYPE_BY_TABLE = {
  timeNodes: 'timeNode',
  subjects: 'subject',
  sessions: 'session',
  tasks: 'task',
  mistakes: 'mistake',
  kv: 'preferences',
}
const TABLE_BY_TYPE = {
  timeNode: 'timeNodes',
  subject: 'subjects',
  session: 'sessions',
  task: 'tasks',
  mistake: 'mistakes',
  userSchool: null, // 梦校关系存 kv，不进分表
  preferences: 'kv',
  profile: 'kv',
}
const SYNCABLE_TABLES = ['subjects', 'sessions', 'tasks', 'mistakes', 'kv', 'timeNodes']
// 帖子/收藏走各自的服务端接口，不能混入学习数据的通用同步命令
const COMMUNITY_TYPES = new Set(['post', 'postEdit', 'postDelete', 'favorite'])
const TYPE_LABEL = {
  timeNode: '个人时间节点',
  subject: '科目',
  session: '专注记录',
  task: '任务',
  mistake: '错题',
  userSchool: '梦校',
  preferences: '学习偏好',
  profile: '个人资料',
}

// 冲突挂起：等待用户裁决的记录 id（这些记录在裁决前既不重发、也不被 pull 覆盖）
const heldIds = new Set()
// 待裁决冲突列表（由全局 ConflictDialog 组件观察并弹窗）
export const syncState = reactive({ pendingConflicts: [] })

function stripLocal(row, type) {
  const { _rev, ...clean } = row
  if (type === 'mistake') {
    // Blob 无法 JSON 化，只同步已上传的附件 key
    for (const field of ['images', 'answerImages']) {
      if (Array.isArray(clean[field])) {
        clean[field] = clean[field].filter((x) => typeof x === 'string')
      }
    }
  }
  clean.type = type
  return clean
}

async function upsertOutbox(recordId, type, expectedRevision, record) {
  const { outbox, syncMeta } = Dexie.currentTransaction?.db ?? db
  const clean = record ? plain(record) : null
  const held = syncState.pendingConflicts.find((item) => item.id === recordId)
  if (held) {
    await syncMeta.put({
      key: `conflict:${recordId}`,
      value: { ...plain(held), localRecord: clean },
    })
    const update = () => {
      held.localRecord = clean
    }
    if (Dexie.currentTransaction) Dexie.currentTransaction.on('complete', update)
    else update()
    return
  }
  const existing = await outbox.where('recordId').equals(recordId).first()
  const version = uid('change-')
  if (existing) {
    await outbox.update(existing.id, { record: clean, expectedRevision, version })
  } else {
    await outbox.add({
      recordId,
      type,
      expectedRevision,
      record: clean,
      opId: '',
      version,
      createdAt: Date.now(),
    })
  }
}

// 记录新增/修改后调用
export async function enqueueRecord(table, row) {
  const type = table === 'kv' ? row?.syncType : TYPE_BY_TABLE[table]
  if (!type || !row || !row.id) return
  await upsertOutbox(row.id, type, row._rev || 0, stripLocal(row, type))
  scheduleSync()
}

// 记录删除后调用（本地立即删；未推送过的记录无需通知服务器）
export async function enqueueDelete(table, id) {
  const type = TYPE_BY_TABLE[table]
  if (!type || !id) return
  await db.transaction('rw', db[table], db.outbox, db.syncMeta, async () => {
    const live = await db[table].get(id)
    const existing = await db.outbox.where('recordId').equals(id).first()
    const expectedRevision = live?._rev || existing?.expectedRevision || 0
    const batch = await db.syncMeta.get('pendingLearningCommand')
    const inFlight = batch?.value?.items.some((item) => item.recordId === id)
    await db[table].delete(id)
    if (expectedRevision === 0 && !inFlight && !heldIds.has(id)) {
      if (existing) await db.outbox.delete(existing.id)
    } else {
      await upsertOutbox(id, type, expectedRevision, null)
    }
  })
  scheduleSync()
}

export async function writeRecord(table, row, { create = false } = {}) {
  const value = plain(row)
  await db.transaction('rw', db[table], db.outbox, db.syncMeta, async () => {
    await db[table][create ? 'add' : 'put'](value)
    await enqueueRecord(table, value)
  })
  return value
}

export async function patchRecord(table, id, patch) {
  let value = null
  await db.transaction('rw', db[table], db.outbox, db.syncMeta, async () => {
    const current = await db[table].get(id)
    if (!current) return
    const changes = typeof patch === 'function' ? patch(current) : patch
    if (!changes) return
    value = { ...current, ...plain(changes) }
    await db[table].put(value)
    await enqueueRecord(table, value)
  })
  return value
}

async function applyRevision(id, revision, record, type) {
  const table = TABLE_BY_TYPE[record?.type || type]
  if (!table) return
  const local = await db[table].get(id)
  if (local) {
    local._rev = revision
    await db[table].put(local)
  }
}

// 把一条 40902 冲突移出 outbox、挂起等待用户裁决；其余记录下一轮继续推送
async function holdConflict(conflict, items) {
  const { id, revision: serverRevision, record: serverRecord } = conflict
  if (heldIds.has(id)) return
  const local =
    (await db.outbox.where('recordId').equals(id).first()) || items.find((x) => x.recordId === id)
  if (!local) return
  heldIds.add(id)
  const entry = {
    id,
    type: local.type,
    invalidSession: !!conflict.invalid_session,
    message: conflict.message || '',
    label: TYPE_LABEL[local.type] || '学习记录',
    localRecord: local.record, // 本地待发内容；null 表示本地删除（墓碑）
    expectedRevision: local.expectedRevision,
    serverRevision, // 服务端当前版本
    serverRecord, // 服务端当前内容；null 表示云端已删除
  }
  await db.transaction('rw', db.outbox, db.syncMeta, async () => {
    if (local.id) await db.outbox.delete(local.id)
    await db.syncMeta.put({ key: `conflict:${id}`, value: plain(entry) })
  })
  syncState.pendingConflicts.push(entry)
}

// 用户裁决单条冲突：
//   'local' 保留本机：把本地待发改动 rebase 到服务端最新 revision 后重发（覆盖云端）
//   'cloud' 采用云端：丢弃本地待发改动，本地直接采用服务端记录
export async function resolveConflict(id, choice) {
  if (!['local', 'cloud'].includes(choice)) throw new Error('无效的冲突处理方式')
  const idx = syncState.pendingConflicts.findIndex((c) => c.id === id)
  if (idx < 0) return
  const c = plain(syncState.pendingConflicts[idx])
  heldIds.delete(id)
  syncState.pendingConflicts.splice(idx, 1)
  try {
    await db.transaction(
      'rw',
      ...SYNCABLE_TABLES.map((table) => db[table]),
      db.outbox,
      db.syncMeta,
      async () => {
        if (choice === 'local') {
          await applyRevision(c.id, c.serverRevision, c.localRecord, c.type)
          if (c.localRecord) {
            await upsertOutbox(c.id, c.type, c.serverRevision, c.localRecord)
          } else {
            // 本地删除：以服务端最新 revision 重新入队删除墓碑
            await upsertOutbox(c.id, c.type, c.serverRevision, null)
          }
        } else {
          await applyServerRecord(c.id, c.serverRevision, c.serverRecord)
          const old = await db.outbox.where('recordId').equals(id).first()
          if (old) await db.outbox.delete(old.id)
        }
        await db.syncMeta.delete(`conflict:${id}`)
        await db.syncMeta.delete('pullCursor')
      },
    )
  } catch (error) {
    heldIds.add(id)
    syncState.pendingConflicts.push(c)
    throw error
  }
  await reloadStores()
  scheduleSync()
}

// 直接采用服务端记录（record 为 null 表示云端已删除，物理删除本地对应行）
async function applyServerRecord(id, revision, record) {
  if (record) {
    const table = TABLE_BY_TYPE[record.type]
    if (table) {
      const rest = plain(record)
      delete rest.type
      rest._rev = revision
      await db[table].put(rest)
    }
  } else {
    for (const table of SYNCABLE_TABLES) {
      const local = await db[table].get(id)
      if (local) await db[table].delete(id)
    }
  }
}

async function pushOutbox() {
  let batch = (await db.syncMeta.get('pendingLearningCommand'))?.value
  if (!batch) {
    await db.transaction('rw', db.outbox, db.mistakes, db.syncMeta, async () => {
      const all = await db.outbox
        .orderBy('createdAt')
        .filter((item) => !COMMUNITY_TYPES.has(item.type) && !heldIds.has(item.recordId))
        .limit(200)
        .toArray()
      const items = []
      for (const it of all) {
        if (COMMUNITY_TYPES.has(it.type)) continue
        if (heldIds.has(it.recordId)) continue
        if (it.type === 'mistake' && it.record) {
          const local = await db.mistakes.get(it.recordId)
          // 图片未全部补传时保留队列，避免云端不完整记录回拉覆盖本机 Blob。
          if (
            local &&
            ['images', 'answerImages'].some((field) =>
              (local[field] || []).some((image) => typeof image !== 'string'),
            )
          )
            continue
        }
        items.push(it)
      }
      if (!items.length) return
      // 将批次与操作ID持久化；响应丢失或页面重启时重放完全相同的命令。
      batch = { operationId: uid('op-'), items }
      await db.syncMeta.put({ key: 'pendingLearningCommand', value: plain(batch) })
    })
  }
  if (!batch) return
  const changes = batch.items.map((it) => ({
    id: it.recordId,
    expectedRevision: it.expectedRevision,
    record: it.record,
  }))
  try {
    const data = await syncApi.commands(batch.operationId, changes)
    if ((data.changed || []).length !== batch.items.length)
      throw new Error('同步响应不完整，保留待确认批次')
    await db.transaction(
      'rw',
      ...SYNCABLE_TABLES.map((table) => db[table]),
      db.outbox,
      db.syncMeta,
      async () => {
        for (const ch of data.changed) {
          const sent = batch.items.find((item) => item.recordId === ch.id)
          const current = await db.outbox.where('recordId').equals(ch.id).first()
          if (current && current.version === sent.version) {
            await applyServerRecord(ch.id, ch.revision, ch.record)
            await db.outbox.delete(current.id)
          } else if (current) {
            // 请求期间又有本机修改：仅更新基准版本，不覆盖新内容或删除新队列。
            await applyRevision(ch.id, ch.revision, ch.record, sent.type)
            await db.outbox.update(current.id, { expectedRevision: ch.revision })
          }
        }
        await db.syncMeta.delete('pendingLearningCommand')
      },
    )
    return true
  } catch (e) {
    if (e.code === 40902) {
      // 服务端在首个冲突处整批回滚、只回该条冲突；挂起它交用户裁决，其余下一轮再推
      const conflict = e?.data?.conflicts?.[0]
      if (conflict) await holdConflict(conflict, batch.items)
      else console.warn('同步冲突缺少明细，稍后重试')
      await db.syncMeta.delete('pendingLearningCommand')
    } else if (e.code === 42201 && e.data?.record_id) {
      const id = e.data.record_id
      const cloud = await syncApi.records()
      const current = (cloud.records || []).find((row) => row.id === id)
      await holdConflict(
        {
          id,
          revision: current?.revision || 0,
          record: current?.record || null,
          invalid_session: true,
          message: e.message,
        },
        batch.items,
      )
      const local = await db.sessions.get(id)
      if (local)
        await db.sessions.put({
          ...local,
          validation_issue: e.message,
          conflict_duration_sec: local.actualSec,
          actualSec: 0,
        })
      await db.syncMeta.delete('pendingLearningCommand')
      queued = true
      return true
    } else if (e.code === 40903) {
      // 操作 ID 复用：下轮换新 opId 即可（outbox 保留）
      console.warn('操作 ID 复用，下轮换新 opId 重试')
      await db.syncMeta.delete('pendingLearningCommand')
    } else {
      throw e
    }
  }
}

const LEGACY_MISTAKE_RECOVERY = 'legacy:mistake-recovery:v1'

async function repairMissedMistake(scope, { id, record, revision }) {
  if (record?.type !== 'mistake' || typeof record.nextReviewAt !== 'string' || !revision)
    return false
  const { mistakes, outbox, syncMeta } = scope.db
  return scope.db.transaction('rw', mistakes, outbox, syncMeta, async () => {
    scope.assertCurrent()
    if (heldIds.has(id) || (await syncMeta.get(`conflict:${id}`))) return false
    if (await outbox.where('recordId').equals(id).first()) return false
    const batch = await syncMeta.get('pendingLearningCommand')
    if (batch?.value?.items.some((item) => item.recordId === id)) return false
    const local = await mistakes.get(id)
    if (!local || local._rev !== revision) return false
    const clean = stripLocal(local, 'mistake')
    if (!isProvenMissedLegacyMigration(clean, record)) return false
    scope.assertCurrent()
    await upsertOutbox(id, 'mistake', revision, clean)
    scope.assertCurrent()
    return true
  })
}

// An already-bootstrapped device may have a cursor past the old revision.
// Inspect one full snapshot without changing the actual incremental cursor.
async function reconcileLegacyMistakes() {
  const scope = localAccountScope()
  const { mistakes, syncMeta } = scope.db
  if (await syncMeta.get(LEGACY_MISTAKE_RECOVERY)) return
  const candidates = await mistakes
    .filter(
      (row) => row._rev > 0 && (row.nextReviewAt == null || typeof row.nextReviewAt === 'number'),
    )
    .count()
  if (candidates) {
    const data = await syncApi.records()
    scope.assertCurrent()
    if (!Array.isArray(data.records) || data.hasMore) return
    for (const entry of data.records) await repairMissedMistake(scope, entry)
  }
  scope.assertCurrent()
  await syncMeta.put({ key: LEGACY_MISTAKE_RECOVERY, value: 1 })
}

async function pullAll() {
  const scope = localAccountScope()
  const cursor = (await db.syncMeta.get('pullCursor'))?.value
  const data = await syncApi.records(cursor === undefined ? undefined : { since: cursor })
  scope.assertCurrent()
  const records = data.records || []
  let changed = false
  for (const { id, record, revision } of records) {
    if (!record) continue
    if (heldIds.has(id)) continue // 冲突待裁决，裁决前不覆盖本地改动
    const table = TABLE_BY_TYPE[record.type]
    if (!table) continue
    const pending = await db.outbox.where('recordId').equals(id).first()
    if (pending) continue // 本地有未推送改动，先不覆盖
    const local = await db[table].get(id)
    if (!local || (local._rev || 0) < revision) {
      const { type: _t, ...rest } = record
      rest._rev = revision
      await db[table].put(rest)
      changed = true
    } else if (table === 'mistakes' && local._rev === revision) {
      if (await repairMissedMistake(scope, { id, record, revision })) queued = true
    }
  }
  // 软删（record 为 null）
  for (const { id, record } of records) {
    if (record) continue
    if (heldIds.has(id)) continue // 冲突待裁决，裁决前不物理删除
    for (const table of SYNCABLE_TABLES) {
      const local = await db[table].get(id)
      if (!local) continue
      const pending = await db.outbox.where('recordId').equals(id).first()
      if (pending) continue
      await db[table].delete(id)
      changed = true
    }
  }
  if (cursor === undefined && !data.hasMore && Array.isArray(data.records))
    await db.syncMeta.put({ key: LEGACY_MISTAKE_RECOVERY, value: 1 })
  await db.syncMeta.put({ key: 'lastPullAt', value: Date.now() })
  if (data.cursor !== undefined) await db.syncMeta.put({ key: 'pullCursor', value: data.cursor })
  if (data.hasMore) queued = true
  if (Number.isFinite(data.serverTime)) {
    syncState.serverOffsetMs = data.serverTime - Date.now()
    calibrateClock(data.serverTime)
  }
  return changed
}

// 拉取合并后刷新 Pinia 内存（动态 import，避免与 store 顶层循环依赖）
async function reloadStores() {
  const [s, t, k, m] = await Promise.all([
    import('../stores/subjects'),
    import('../stores/timer'),
    import('../stores/tasks'),
    import('../stores/mistakes'),
  ])
  const ss = s.useSubjectsStore()
  ss.list = await db.subjects.toArray()
  ss.loaded = true
  const tm = t.useTimerStore()
  tm.sessions = await db.sessions.toArray()
  tm.loaded = true
  const tk = k.useTasksStore()
  tk.list = await db.tasks.toArray()
  tk.loaded = true
  const ms = m.useMistakesStore()
  await ms.load(true)
  const { useLearningSettingsStore } = await import('../stores/learningSettings')
  await useLearningSettingsStore().load(true)
  const { useProfileStore } = await import('../stores/profile')
  await useProfileStore().load(true)
  const { useTimeNodesStore } = await import('../stores/timeNodes')
  await useTimeNodesStore().load(true)
}

// 首次登录：把本地所有未同步记录入队（换设备也能恢复）
async function bootstrapLocal() {
  for (const table of SYNCABLE_TABLES) {
    const rows = await db[table].toArray()
    for (const row of rows) {
      if (row._rev) continue
      if (heldIds.has(row.id)) continue
      if (table === 'kv' && !['profile', 'preferences'].includes(row.syncType)) continue
      const existing = await db.outbox.where('recordId').equals(row.id).first()
      if (!existing) {
        await db.outbox.add({
          recordId: row.id,
          type: table === 'kv' ? row.syncType : TYPE_BY_TABLE[table],
          expectedRevision: 0,
          record: stripLocal(row, table === 'kv' ? row.syncType : TYPE_BY_TABLE[table]),
          opId: '',
          createdAt: Date.now(),
        })
      }
    }
  }
}

let syncing = false
let queued = false
let timer = null
let periodicStarted = false
let accountSwitches = 0
let syncCompletion = Promise.resolve()

// 首次同步先把云端记录落到本地，再决定哪些本机记录需要入队。
// 新设备会本地预置 8 个固定 ID 的默认科目；若先推送，它们的
// expectedRevision=0 会与云端已有 revision 冲突，产生一串假冲突。
async function ensureBootstrapped() {
  if (await db.syncMeta.get('bootstrapDone')) return { ready: true, pulled: false }
  let pulled = false
  try {
    pulled = await pullAll()
  } catch (e) {
    // 离线首登不抢先入队；下次同步继续重试预拉取，避免制造假冲突。
    console.warn('首次同步预拉取失败，稍后重试', e?.message || e)
    return { ready: false, pulled: false }
  }
  await bootstrapLocal()
  await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
  return { ready: true, pulled }
}

// 换号前等待当前批次结束，期间禁止新批次；旧请求始终在旧账号/旧库下收尾。
export async function pauseSyncForAccountSwitch() {
  accountSwitches += 1
  clearTimeout(timer)
  queued = false
  await syncCompletion
  const timerModule = await import('../stores/timer')
  if (timerModule.waitForTimerPersistence) await timerModule.waitForTimerPersistence()
}

export function resumeSyncAfterAccountSwitch() {
  accountSwitches = Math.max(0, accountSwitches - 1)
  if (!accountSwitches) scheduleSync(0)
}

export async function waitForSync() {
  await syncCompletion
}

export async function syncNow() {
  const auth = useAuthStore()
  if (!auth.isLoggedIn || auth.isSuperAdmin || accountSwitches) return
  if (syncing) {
    queued = true
    return
  }
  syncing = true
  let completeSync
  syncCompletion = new Promise((resolve) => {
    completeSync = resolve
  })
  try {
    const bootstrap = await ensureBootstrapped()
    if (!bootstrap.ready) return false
    await reconcileLegacyMistakes()
    // 先把离线拍的错题图补传为附件 key，再推送记录
    const uploaded = await flushMistakeImages()
    for (const row of uploaded) await enqueueRecord('mistakes', row)
    await flushCommunity()
    const pushed = await pushOutbox()
    const changed = await pullAll()
    // 首登预拉取后刷新一次：云端默认科目进入 UI，旧数据迁移在 push 之后入队，等下一轮发送。
    if (changed || pushed || uploaded.length || bootstrap.pulled) await reloadStores()
    await db.syncMeta.put({ key: 'lastSyncAt', value: Date.now() })
    return true
  } catch (e) {
    console.warn('同步失败，下次再试', e?.message || e)
    return false
  } finally {
    syncing = false
    completeSync()
    if (queued) {
      queued = false
      syncNow()
    }
  }
}

export function scheduleSync(delay = 1500) {
  const auth = useAuthStore()
  if (!auth.isLoggedIn || auth.isSuperAdmin || accountSwitches) return
  clearTimeout(timer)
  timer = setTimeout(() => syncNow(), delay)
}

// 登录后调用：首登全量 + 定时 + 回到前台时同步
export async function initSyncForUser() {
  const auth = useAuthStore()
  if (!auth.isLoggedIn || auth.isSuperAdmin) return
  const persisted = await db.syncMeta.toArray()
  for (const row of persisted) {
    if (!row.key.startsWith('conflict:') || heldIds.has(row.value.id)) continue
    heldIds.add(row.value.id)
    syncState.pendingConflicts.push(row.value)
  }
  // 首登顺序由 syncNow 内的 ensureBootstrapped 保证：先拉云端，再入队本机。
  await syncNow()
  if (!periodicStarted) {
    periodicStarted = true
    setInterval(() => syncNow(), 30000)
    if (typeof document !== 'undefined') {
      document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') syncNow()
      })
    }
  }
}

// 账号切换时清空内存中的冲突裁决状态（数据本身按账号分库保留）
export function resetSyncRuntime() {
  clearTimeout(timer)
  heldIds.clear()
  syncState.pendingConflicts.splice(0, syncState.pendingConflicts.length)
  queued = false
}

// 登出/换号时清理当前库的待发队列（仅在明确「清空本地记录」时使用）
export async function resetSyncState() {
  await db.outbox.clear()
  await db.syncMeta.clear()
  await db.localPosts.clear()
  await db.localFavs.clear()
  resetSyncRuntime()
}
