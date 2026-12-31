// 本地优先同步引擎：分表(subjects/sessions/tasks/mistakes) ↔ 通用 record。
// - 本地写库后 enqueueRecord/enqueueDelete，进入 outbox（同一条记录的多次改动合并为一条）
// - syncNow：先 push outbox（expectedRevision 乐观并发 + operationId 幂等），再 pull 全量按 revision 合并
// - 错题图片 Blob 不进同步体，只同步附件 key（图片上传见 api/attachment）
import { reactive } from 'vue'
import Dexie from 'dexie'
import { RECORD_TABLES, SETTING_KEYS, conflictingIds } from './recordTypes'
import { invalidDates, validateTimedRecord } from '../utils/learningRecordValidation'
import { restorePreferences } from '../utils/preferenceValidation'
import { checkProfile, profileLabels } from '../utils/profileValidation'
import { calibrateClock } from '../utils/clock'
import { activeAccountId, db, localAccountScope, readCurrentRaw, uid } from '../db'
import { syncApi } from '../api'
import { pauseSessions, resumeSessions, syncSession } from './session'
import { flushCommunity } from './community'
import { flushMistakeImages, hasUploads, releaseUploads } from './attachments'
import { useAuthStore } from '../stores/auth'
import { toPlain as plain } from '../utils/plain'
import { reviewableSession } from '../utils/sessionCopy'
import { reviewableMistake, sameOriginals } from '../utils/mistakeCopy'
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
const pendingKey = 'pendingLearningCommand'
const batchLimit = 200
const SYNCABLE_TABLES = [...RECORD_TABLES, 'kv']

// 服务端按账号和 ID 定位记录，不允许同一 ID 改变类型。删除后的待发、
// 在途和冲突记录也占用 ID，不能只检查当前仍有内容的分表。
export async function assertRestoreTargets(db, targets) {
  if (!targets.size) return
  const mismatch = (id, table) => targets.has(id) && targets.get(id) !== table
  const wrongType = ({ recordId, type }) => mismatch(recordId, TABLE_BY_TYPE[type])
  const error = '备份中的记录标识与本机其他类型的记录冲突，请核对备份后重试'
  for (const table of RECORD_TABLES) {
    const ids = await db[table].toCollection().primaryKeys()
    if (ids.some((id) => mismatch(id, table))) throw new Error(error)
  }
  const pending = (await db.syncMeta.get(pendingKey))?.value
  if (pending?.items?.some(wrongType)) throw new Error(error)
  const queued = await db.outbox
    .where('recordId')
    .anyOf([...targets.keys()])
    .filter(wrongType)
    .first()
  if (queued) throw new Error(error)
  const held = await db.syncMeta
    .where('key')
    .startsWith('conflict:')
    .filter(({ key, value }) => {
      const id = key.slice('conflict:'.length)
      return (
        mismatch(id, TABLE_BY_TYPE[value?.type]) ||
        (value?.serverRecord && mismatch(id, TABLE_BY_TYPE[value.serverRecord.type]))
      )
    })
    .first()
  if (held) throw new Error(error)
}

// kv 还包含未发送的草稿和本机缓存。学习记录的 ID 可能恰好与这些键相同。
function deletionTargets(id) {
  return id === SETTING_KEYS.get('preferences') || id === SETTING_KEYS.get('profile')
    ? SYNCABLE_TABLES
    : RECORD_TABLES
}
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

function reflectConflict(id, value) {
  const index = syncState.pendingConflicts.findIndex((entry) => entry.id === id)
  if (!value) {
    if (index >= 0) syncState.pendingConflicts.splice(index, 1)
    return
  }
  if (index >= 0) syncState.pendingConflicts.splice(index, 1, value)
  else syncState.pendingConflicts.push(value)
}

// The dialog is a snapshot for the user's decision, not a lock on shared data.
// Leave an open choice untouched until resolveConflict checks its saved version.
async function refreshConflictList(scope) {
  const rows = await scope.db.syncMeta.where('key').startsWith('conflict:').toArray()
  scope.assertCurrent()
  const pending = new Map(rows.map(({ value }) => [value.id, value]))
  let resolved = false
  for (const { id } of [...syncState.pendingConflicts]) {
    if (pending.delete(id)) continue
    reflectConflict(id, null)
    resolved = true
  }
  for (const [id, value] of pending) reflectConflict(id, value)
  return resolved
}

function addOutboxChange(
  outbox,
  recordId,
  type,
  expectedRevision,
  record,
  version = uid('change-'),
) {
  return outbox.add({
    recordId,
    type,
    expectedRevision,
    record,
    opId: '',
    version,
    createdAt: Date.now(),
  })
}

// JSON.stringify 会把不同 Blob 都写成 {}，还会忽略 undefined 等本机字段。
// 只对可逐字段比较的普通对象和数组作等价判断。
function sameCopy(a, b) {
  if (a === null || typeof a !== 'object') return Object.is(a, b)
  if (b === null || typeof b !== 'object') return false
  if (Array.isArray(a)) {
    if (!Array.isArray(b) || a.length !== b.length) return false
  } else if (
    Object.getPrototypeOf(a) !== Object.prototype ||
    Object.getPrototypeOf(b) !== Object.prototype
  )
    return false
  const keys = Object.keys(a)
  return (
    keys.length === Object.keys(b).length &&
    keys.every((key) => Object.hasOwn(b, key) && sameCopy(a[key], b[key]))
  )
}

function matchesLocalCopy(row, type, previous) {
  if (row.type !== type || previous === undefined) return false
  if (row.expectedRevision !== (previous?._rev ?? 0)) return false
  if (!row.record || !previous) return row.record === null && !previous
  const { type: recordType, ...record } = row.record
  const { type: localType, ...local } = stripLocal(previous, type)
  return recordType === localType && sameCopy(record, local)
}

// A held conflict and an outbox item can be different local versions.
// Invalid sessions are displayed with zero duration until reviewed.
function matchesHeldCopy(held, type, previous) {
  if (held.type !== type) return false
  if (!held.localRecord) return held.localRecord === null && !previous
  const change = { type, record: held.localRecord, expectedRevision: held.expectedRevision }
  if (matchesLocalCopy(change, type, previous)) return true
  if (!held.invalidSession || type !== 'session' || previous?.validation_issue === undefined)
    return false
  change.record = {
    ...held.localRecord,
    validation_issue: held.message,
    conflict_duration_sec: held.localRecord.actualSec,
    actualSec: 0,
  }
  return matchesLocalCopy(change, type, previous)
}

// 多份独立修改可以收敛为相同正文，不能再按行序推断哪一份仍在编辑。
// 标记只存在本机，与分表、待发项和挂起版本同时提交。旧库无法唯一定位时另存。
const copyKey = (type, id) => `editing:${type}:${id}`
async function editingCopy(syncMeta, type, id, matches) {
  if (matches.length <= 1) return matches[0]
  const marker = (await syncMeta.get(copyKey(type, id)))?.value
  if (marker) return matches.find((row) => row.id === marker.id && row.version === marker.version)
}

async function upsertOutbox(recordId, type, expectedRevision, record, previous) {
  const scope = localAccountScope()
  const tx = Dexie.currentTransaction
  const { outbox, syncMeta } = tx?.db ?? scope.db
  const clean = record ? plain(record) : null
  const key = `conflict:${recordId}`
  const held = (await syncMeta.get(key))?.value
  const rows = await outbox.where('recordId').equals(recordId).toArray()
  const batch = (await syncMeta.get(pendingKey))?.value
  const sent = batch?.items.filter((item) => item.recordId === recordId) ?? []
  if (redundantSeeds(rows, sent) && matchesLocalCopy(rows[0], type, previous)) {
    await outbox.bulkDelete(rows.splice(1).map((row) => row.id))
  }
  const matches = rows.filter((row) => matchesLocalCopy(row, type, previous ?? null))
  const conflict = { id: null, version: held?.localVersion }
  if (held && matchesHeldCopy(held, type, previous)) matches.push(conflict)
  const existing = await editingCopy(syncMeta, type, recordId, matches)
  const version = uid('change-')
  const remember = async (id) => {
    if (rows.length + Number(!!held) + Number(!existing) > 1)
      await syncMeta.put({ key: copyKey(type, recordId), value: { id, version } })
  }
  if (existing === conflict) {
    const updated = { ...held, localRecord: clean, localVersion: version }
    await remember(null)
    await syncMeta.put({ key, value: updated })
    const update = () => {
      if (scope.isCurrent()) reflectConflict(recordId, updated)
    }
    if (tx) tx.on('complete', update)
    else update()
    return
  }
  if (existing) {
    const changes = { record: clean, expectedRevision, version }
    // 只有从本批原件连续编辑而来的版本才可继承回执，行号复用并非证据。
    const base = sent.find(
      (row) =>
        row.id === existing.id &&
        row.type === type &&
        row.expectedRevision === existing.expectedRevision,
    )
    if (
      base &&
      ((base.version === existing.version && sameCopy(base.record, existing.record)) ||
        existing.basedOnOperation === batch.operationId)
    )
      changes.basedOnOperation = batch.operationId
    else if (existing.basedOnOperation) changes.basedOnOperation = undefined
    // Image rejection belongs to one version only. Recheck edits, uploads and deletions.
    if (existing.imageIssue) {
      changes.imageIssue = undefined
      changes.retryImages = undefined
    }
    if (
      existing.preferencesIssue &&
      JSON.stringify(clean?.value) !== JSON.stringify(existing.record.value)
    )
      changes.preferencesIssue = undefined
    if (existing.dateIssue) {
      const remaining = clean && invalidDates(type, clean)
      changes.dateIssue = remaining?.length ? remaining : undefined
    }
    if (existing.profileIssue) {
      // An unrelated edit or timestamp change is not a correction.
      const remaining = existing.profileIssue.filter(
        (field) =>
          clean &&
          JSON.stringify(clean.value?.[field]) === JSON.stringify(existing.record.value?.[field]),
      )
      changes.profileIssue = remaining.length ? remaining : undefined
    }
    await outbox.update(existing.id, changes)
    await remember(existing.id)
  } else {
    const id = await addOutboxChange(outbox, recordId, type, expectedRevision, clean, version)
    await remember(id)
  }
}

// 记录新增/修改后调用
export async function enqueueRecord(table, row, previous) {
  const type = table === 'kv' ? row?.syncType : TYPE_BY_TABLE[table]
  if (!type || !row || !row.id) return
  await upsertOutbox(row.id, type, row._rev || 0, stripLocal(row, type), previous)
  scheduleSync()
}

// 记录删除后调用（本地立即删；未推送过的记录无需通知服务器）
export async function enqueueDelete(table, id) {
  const type = TYPE_BY_TABLE[table]
  if (!type || !id) return
  await db.transaction('rw', db[table], db.outbox, db.syncMeta, async () => {
    const live = await db[table].get(id)
    const rows = await db.outbox.where('recordId').equals(id).toArray()
    const recordType =
      table === 'kv'
        ? (live?.syncType ?? (SETTING_KEYS.get('profile') === id ? 'profile' : type))
        : type
    if (!live && rows.some((row) => row.type === recordType && row.record === null)) return
    const expectedRevision = live
      ? (live._rev ?? 0)
      : rows.length === 1
        ? (rows[0].expectedRevision ?? 0)
        : 0
    const batch = await db.syncMeta.get(pendingKey)
    const inFlight = batch?.value?.items.some((item) => item.recordId === id)
    await db[table].delete(id)
    if (expectedRevision === 0 && !inFlight && !(await db.syncMeta.get(`conflict:${id}`))) {
      // Deleting just the first row would let another copy recreate the task.
      if (!rows.length) return
      if (
        (rows.length === 1 || redundantSeeds(rows, [])) &&
        matchesLocalCopy(rows[0], recordType, live)
      ) {
        await db.outbox.bulkDelete(rows.map((row) => row.id))
        return
      }
    }
    await upsertOutbox(id, recordType, expectedRevision, null, live)
  })
  scheduleSync()
}

export async function writeRecord(table, row, { create = false } = {}) {
  const value = plain(row)
  await db.transaction('rw', db[table], db.outbox, db.syncMeta, async () => {
    const previous = create ? undefined : await db[table].get(value.id)
    await db[table][create ? 'add' : 'put'](value)
    await enqueueRecord(table, value, previous)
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
    await enqueueRecord(table, value, current)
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
async function holdConflict(db, conflict, local) {
  const { id, revision: serverRevision, record: serverRecord } = conflict
  const { outbox, syncMeta } = db
  const key = `conflict:${id}`
  const value = {
    id,
    type: local.type,
    invalidSession: !!conflict.invalid_session,
    message: conflict.message || '',
    label: TYPE_LABEL[local.type] || '学习记录',
    localRecord: local.record,
    expectedRevision: local.expectedRevision,
    serverRevision,
    serverRecord,
  }
  await outbox.delete(local.id)
  await syncMeta.put({ key, value: plain(value) })
  return value
}

// 用户裁决单条冲突：
//   'local' 保留本机：把本地待发改动 rebase 到服务端最新 revision 后重发（覆盖云端）
//   'cloud' 采用云端：丢弃本地待发改动，本地直接采用服务端记录
export async function resolveConflict(id, choice) {
  if (!['local', 'cloud'].includes(choice)) throw new Error('无效的冲突处理方式')
  const idx = syncState.pendingConflicts.findIndex((c) => c.id === id)
  if (idx < 0) return
  const c = plain(syncState.pendingConflicts[idx])
  const { scope, current } = storeRefreshScope()
  const assertReady = () => {
    if (!current() || !syncSession().isCurrent()) throw new Error('账号数据尚未就绪，请稍后重试')
  }
  const { outbox, syncMeta } = scope.db
  const key = `conflict:${id}`
  const updated = await scope.db.transaction(
    'rw',
    ...SYNCABLE_TABLES.map((table) => scope.db[table]),
    outbox,
    syncMeta,
    async () => {
      assertReady()
      const saved = (await syncMeta.get(key))?.value
      // 另一窗口已处理或编辑了冲突，不能把旧弹窗中的选择应用到新版本。
      if (!saved || JSON.stringify(saved) !== JSON.stringify(c)) return saved
      // A held change lives in syncMeta, never in the outbox. A new queue
      // item is a third version that this dialog did not offer to the user.
      if (await outbox.where('recordId').equals(id).count()) return 'copies'
      // A server revision belongs to its original record type. Neither
      // choice may turn an unrelated subject into a task (or vice versa).
      if (c.ambiguousTypes || (c.serverRecord !== null && c.serverRecord?.type !== c.type))
        return 'copies'
      const table = TABLE_BY_TYPE[c.type]
      if (await occupiedByOtherType(scope.db, id, table)) return 'copies'
      const live = table && (await scope.db[table].get(id))
      if (table && !matchesHeldCopy(c, c.type, live)) return 'copies'
      // Editing a held mistake can add a local original. It is deliberately
      // absent from the wire snapshot, so accepting the cloud copy would
      // discard an unseen image. Keeping local retains it for normal upload.
      if (
        choice === 'cloud' &&
        c.type === 'mistake' &&
        ['images', 'answerImages'].some(
          (field) =>
            Array.isArray(live?.[field]) && live[field].some((image) => typeof image !== 'string'),
        )
      )
        return 'originals'
      await syncMeta.delete(key)
      if (choice === 'local') {
        await applyRevision(c.id, c.serverRevision, c.localRecord, c.type)
        await upsertOutbox(c.id, c.type, c.serverRevision, c.localRecord)
      } else {
        await applyServerRecord(c.id, c.serverRevision, c.serverRecord)
      }
      await syncMeta.delete('pullCursor')
      assertReady()
    },
  )
  if (!current()) return
  if (updated === 'copies' || updated === 'originals') return updated
  reflectConflict(id, updated)
  if (updated) return 'changed'
  if (await reloadStores({ scope, current })) scheduleSync()
}

// 只有明确的 null 才是墓碑。冲突时版本 0 表示云端从未保存过该记录。
function checkServerEntry(entry, { conflict = false } = {}) {
  const { id, revision, record } = entry ?? {}
  if (
    typeof id !== 'string' ||
    !id ||
    !Number.isSafeInteger(revision) ||
    revision < (conflict && record === null ? 0 : 1) ||
    (record !== null &&
      (record?.id !== id ||
        typeof record.type !== 'string' ||
        !record.type ||
        (SETTING_KEYS.has(record.type) &&
          (SETTING_KEYS.get(record.type) !== id || record.key !== id))))
  )
    throw new Error('云端学习记录不完整，保留本机内容')
}

function checkRecordPage(data, since) {
  const { records, cursor, hasMore } = data ?? {}
  // 无游标的旧版完整快照亦可读取。服务端还原备份时会返回游标较小的完整快照。
  if (
    !Array.isArray(records) ||
    (cursor !== undefined && (!Number.isSafeInteger(cursor) || cursor < 0)) ||
    (hasMore !== undefined && typeof hasMore !== 'boolean') ||
    (hasMore && (since === undefined || cursor === undefined || cursor <= since))
  )
    throw new Error('同步分页信息无效，保留原游标')
  const ids = new Set()
  for (const entry of records) {
    checkServerEntry(entry)
    if (ids.has(entry.id)) throw new Error('云端记录编号重复，保留原游标')
    ids.add(entry.id)
  }
}

// 直接采用服务端记录（record 为 null 表示云端已删除，物理删除本地对应行）
async function applyServerRecord(id, revision, record) {
  checkServerEntry({ id, revision, record }, { conflict: true })
  if (record !== null) {
    const table = TABLE_BY_TYPE[record.type]
    if (table) {
      const rest = plain(record)
      delete rest.type
      rest._rev = revision
      await db[table].put(rest)
    }
  } else {
    for (const table of deletionTargets(id)) {
      const local = await db[table].get(id)
      if (local) await db[table].delete(id)
    }
  }
}

// Multiple tabs can replay one command. Only the first matching receipt can
// update local records and release the command, including on server rejection.
async function finishBatch(scope, batch, apply) {
  const { db } = scope
  const tables = [...SYNCABLE_TABLES.map((table) => db[table]), db.outbox, db.syncMeta]
  return db.transaction('rw', tables, async () => {
    scope.assertCurrent()
    const pending = (await db.syncMeta.get(pendingKey))?.value
    if (pending?.operationId !== batch.operationId) return false
    await apply()
    await db.syncMeta.delete(pendingKey)
    scope.assertCurrent()
    return true
  })
}

// 与 server/app/services/sync.py 的 PROTECTED_KEYS 一致，只检查记录顶层。
// 保留异常原文，不允许把它当作可提交的副本覆盖正常记录。
const protectedKeys = ['user_id', 'userId', 'owner', 'apiKey', 'password', 'token', 'revision']
function hasProtectedField(record) {
  return record != null && protectedKeys.some((key) => Object.hasOwn(record, key))
}

// Old queues may contain records with no surviving row to compare against.
// The wire format omits the queue's type, so a mismatch can otherwise commit
// successfully and leave an entire command with an unrecognizable receipt.
function consistentChange({ recordId, type, record, expectedRevision }) {
  if (
    typeof recordId !== 'string' ||
    !recordId ||
    [...recordId].length > 500 ||
    typeof type !== 'string' ||
    !Object.hasOwn(TABLE_BY_TYPE, type) ||
    hasProtectedField(record) ||
    !Number.isSafeInteger(expectedRevision) ||
    expectedRevision < 0
  )
    return false
  for (const [setting, key] of SETTING_KEYS)
    if ((type === setting) !== (recordId === key)) return false
  return (
    record === null ||
    (record?.id === recordId &&
      record.type === type &&
      (!SETTING_KEYS.has(type) || record.key === recordId))
  )
}

async function occupiedByOtherType(db, id, table) {
  for (const other of RECORD_TABLES)
    if (other !== table && (await db[other].where('id').equals(id).count())) return true
  return false
}

async function queuedTarget(db, item) {
  if (!consistentChange(item)) return
  const table = TABLE_BY_TYPE[item.type]
  const live = table && (await db[table].get(item.recordId))
  if (live && !matchesLocalCopy(item, item.type, live)) return
  // Both the queue and the server identify a revision by ID alone. A
  // matching live row does not rule out a second, unrelated local copy.
  if (await occupiedByOtherType(db, item.recordId, table)) return
  return { live }
}

// The server limit applies to ready changes, not the first 200 outbox rows.
// This scan and the saved command share a write transaction, so offsets are stable.
async function readyChanges(db, blocked) {
  const items = []
  const held = new Set(await db.syncMeta.where('key').startsWith('conflict:').primaryKeys())
  for (let offset = 0; ; offset += batchLimit) {
    const page = await db.outbox.orderBy('createdAt').offset(offset).limit(batchLimit).toArray()
    for (const item of page) {
      if (
        blocked.has(item.recordId) ||
        COMMUNITY_TYPES.has(item.type) ||
        held.has(`conflict:${item.recordId}`)
      )
        continue
      if (
        item.dateIssue ||
        (item.type === 'mistake' && item.imageIssue) ||
        (item.type === 'profile' && item.profileIssue) ||
        (item.type === 'preferences' && item.preferencesIssue)
      ) {
        blocked.add(item.recordId)
        continue
      }
      const target = await queuedTarget(db, item)
      if (!target) {
        blocked.add(item.recordId)
        continue
      }
      if (item.type === 'mistake' && item.record) {
        if (
          ['images', 'answerImages'].some(
            (field) =>
              Array.isArray(target.live?.[field]) &&
              target.live[field].some((image) => typeof image !== 'string'),
          )
        )
          continue
      }
      items.push(item)
      if (items.length === batchLimit) return items
    }
    if (page.length < batchLimit) return items
  }
}

function matchesReceipt(change, sent) {
  if (!sent || !Number.isSafeInteger(change.revision) || change.revision <= sent.expectedRevision)
    return false
  if (sent.record === null) return change.record === null
  return change.record?.id === change.id && change.record.type === sent.type
}

// Older concurrent first logins could enqueue identical, unversioned rows.
// The server rejects duplicate IDs before recording an operation. A command
// containing only one copy can already have succeeded and must keep its ID.
function legacySeed(item) {
  return (
    item.version === undefined &&
    item.opId === '' &&
    item.expectedRevision === 0 &&
    item.record !== null &&
    consistentChange(item)
  )
}

function redundantSeeds([first, ...copies], sent) {
  const seed = copies[0]
  if (!seed || !legacySeed(seed)) return false
  const same = (row) => legacySeed(row) && sameCopy(row.record, seed.record)
  // An edit or a tombstone can replace the first row. Only the saved command
  // can prove that its original value was identical to all the other copies.
  return (
    copies.every(same) &&
    sent.every(same) &&
    (same(first) ||
      (first.version && first.type === seed.type && sent.some((item) => item.id === first.id)))
  )
}

async function copyGroup(db, batch, id) {
  const rows = await db.outbox.where('recordId').equals(id).toArray()
  if (rows.length < 2 || rows.every((row) => COMMUNITY_TYPES.has(row.type))) return
  const sent = batch?.items.filter((item) => item.recordId === id) ?? []
  return { id, rows, sent, redundant: redundantSeeds(rows, sent) }
}

// Scan the ID index, not just the first batch. Even the 201st row can make
// the first row ambiguous. Read full records only for repeated keys.
async function outboxCopies(db, batch) {
  const keys = await db.outbox.orderBy('recordId').keys()
  const groups = []
  for (let i = 1; i < keys.length; i++) {
    if (keys[i] !== keys[i - 1] || keys[i] === keys[i - 2]) continue
    const group = await copyGroup(db, batch, keys[i])
    if (group) groups.push(group)
  }
  return groups
}

const reviewTables = [...SYNCABLE_TABLES, 'outbox', 'syncMeta']
const subjectFields = [
  'id',
  'type',
  'name',
  'color',
  'icon',
  'tags',
  'order',
  'archived',
  'builtin',
  'createdAt',
  'source',
]

// Profile updates are patches, so a partial version must not silently inherit
// fields from a discarded local version. Reject implicit repair or coercion.
const settingFields = new Set(['key', 'id', 'type', 'syncType', 'updatedAt', 'value'])
function reviewableSettings(type, rows) {
  let shape
  for (const row of rows) {
    const { record } = row
    if (
      row.preferencesIssue ||
      row.profileIssue ||
      !record ||
      record.syncType !== type ||
      Object.keys(record).some((key) => !settingFields.has(key)) ||
      (record.updatedAt !== undefined &&
        (!Number.isSafeInteger(record.updatedAt) ||
          record.updatedAt <= 0 ||
          record.updatedAt > 8640000000000000))
    )
      return false
    const value = record.value
    if (!value || typeof value !== 'object' || Array.isArray(value) || !Object.keys(value).length)
      return false
    const keys = JSON.stringify(Object.keys(value).sort())
    if (shape && keys !== shape) return false
    shape = keys
    let clean
    if (type === 'profile') {
      const checked = checkProfile(value)
      if (Object.keys(checked.errors).length || checked.value.daily_goal_min === 0) return false
      clean = checked.value
    } else {
      try {
        clean = restorePreferences(value)
      } catch {
        return false
      }
    }
    if (!Object.entries(value).every(([key, raw]) => raw != null && raw === clean[key]))
      return false
  }
  return true
}

// Only offer choices whose contents the review UI can display. Subjects are
// archived in place so that historical study records keep their references.
function reviewableRecord(type, id, record) {
  if (record === null) return type !== 'subject'
  if (record?.type !== type || record.id !== id || Object.hasOwn(record, '_rev')) return false
  if (type === 'session') return reviewableSession(record)
  if (type === 'mistake') return reviewableMistake(record, activeAccountId())
  if (type === 'subject')
    return (
      typeof record.name === 'string' &&
      !!record.name.trim() &&
      Object.keys(record).every((key) => subjectFields.includes(key)) &&
      ['archived', 'builtin'].every((key) =>
        [undefined, true, false, 0, 1].includes(record[key]),
      ) &&
      ['color', 'icon', 'source'].every(
        (key) => record[key] === undefined || typeof record[key] === 'string',
      ) &&
      ['order', 'createdAt'].every(
        (key) => record[key] === undefined || Number.isFinite(record[key]),
      ) &&
      (record.tags === undefined ||
        (Array.isArray(record.tags) && record.tags.every((tag) => typeof tag === 'string')))
    )
  if (
    type === 'timeNode' &&
    Object.keys(record).some((key) => !['id', 'type', 'value'].includes(key))
  )
    return false
  // 选择后会删除其余副本，先按导入规则核对每个候选，写事务中再核对一次。
  try {
    validateTimedRecord(TABLE_BY_TYPE[type], record)
    return true
  } catch {
    return false
  }
}

// Recheck under the write transaction too. A replay, server conflict, ID
// collision or unrepresented local edit needs its own reconciliation.
async function reviewCopies(db, group) {
  if (!group || group.redundant || group.sent.length) return
  const { id, rows } = group
  const { type, expectedRevision } = rows[0]
  if (
    (!SETTING_KEYS.has(type) &&
      !['task', 'subject', 'timeNode', 'mistake', 'session'].includes(type)) ||
    !rows.every(
      (row) =>
        row.type === type && row.expectedRevision === expectedRevision && consistentChange(row),
    )
  )
    return
  if (await db.syncMeta.get('conflict:' + id)) return
  if (type === 'session') {
    // A completed row can share an ID with a still-persisted timer after a
    // crash. Let timer recovery settle it before offering a destructive choice.
    try {
      const raw = readCurrentRaw()
      if (raw !== null && JSON.parse(raw)?.id === id) return
    } catch {
      return
    }
  }
  const table = TABLE_BY_TYPE[type]
  if (await occupiedByOtherType(db, id, table)) return
  const local = await db[table].get(id)
  // All edits must share the same base. A deletion has no live row with a
  // revision, so only a single explicit tombstone can represent it.
  const matches = local
    ? rows.filter((row) => matchesLocalCopy(row, type, local))
    : rows.filter((row) => row.record === null)
  if (!local && matches.length !== 1) return
  const current = await editingCopy(db.syncMeta, type, id, matches)
  if (!current) return
  // The queue stores only uploaded keys. Only a unique matching live version
  // can supply the missing originals (including a photo-only question).
  let originals = false
  if (type === 'mistake' && local) {
    const { _rev, ...live } = local
    if (Object.hasOwn(live, 'type') || !reviewableMistake(live, activeAccountId(), true)) return
    originals = [...(live.images || []), ...(live.answerImages || [])].some(
      (item) => item instanceof Blob,
    )
    if (originals) {
      if (matches.length !== 1) return
      current.record = { ...live, type }
    }
  }
  if (SETTING_KEYS.has(type)) {
    if (!reviewableSettings(type, rows)) return
  } else if (
    !rows.every((row) => (originals && row === current) || reviewableRecord(type, id, row.record))
  )
    return
  const review = { id, type, label: TYPE_LABEL[type], rows, current: current.id }
  if (type === 'mistake') {
    const keys = rows.flatMap(({ record }) => [
      ...(record?.images || []),
      ...(record?.answerImages || []),
    ])
    if (keys.length) review.imageKeys = keys
  }
  return review
}

export function inspectLocalCopies(db) {
  return db.transaction('r', reviewTables, async () => {
    const batch = (await db.syncMeta.get(pendingKey))?.value
    const result = []
    for (const group of await outboxCopies(db, batch)) {
      if (group.redundant) continue
      const review = await reviewCopies(db, group)
      result.push(review || { id: group.id, label: TYPE_LABEL[group.rows[0].type] || '学习记录' })
    }
    return result
  })
}

export async function resolveLocalCopy(scope, snapshot, rowId, viewedImages = []) {
  const { db } = scope
  const saved = await db.transaction('rw', reviewTables, async () => {
    scope.assertCurrent()
    const batch = (await db.syncMeta.get(pendingKey))?.value
    const group = await copyGroup(db, batch, snapshot.id)
    const current = await reviewCopies(db, group)
    if (!current || JSON.stringify(current) !== JSON.stringify(snapshot)) return false
    if (current.imageKeys) {
      if (
        !Array.isArray(viewedImages) ||
        viewedImages.length !== current.imageKeys.length ||
        !snapshot.imageKeys.every((image, i) => image === viewedImages[i])
      )
        return false
      if (!(await Dexie.waitFor(sameOriginals(current.imageKeys, viewedImages)))) return false
      scope.assertCurrent()
    }
    const selected = current.rows.find((row) => row.id === rowId)
    if (!selected) return false
    const table = db[TABLE_BY_TYPE[current.type]]
    if (selected.record) {
      const { type, ...record } = selected.record
      if (selected.expectedRevision) record._rev = selected.expectedRevision
      await table.put(record)
    } else {
      await table.delete(current.id)
    }
    await db.outbox.bulkDelete(current.rows.map((row) => row.id))
    await db.syncMeta.delete(copyKey(current.type, current.id))
    const queued =
      current.type === 'mistake' && selected.record
        ? stripLocal(selected.record, current.type)
        : selected.record
    await addOutboxChange(db.outbox, current.id, current.type, selected.expectedRevision, queued)
    scope.assertCurrent()
    return true
  })
  if (saved && scope.isCurrent()) scheduleSync(0)
  return saved
}

// A repair form addresses a particular rejected copy, never whichever account
// or revision happens to be open when the user presses Save.
async function currentRejectedSetting(db, type) {
  const id = SETTING_KEYS.get(type)
  const rows = await db.outbox.where('recordId').equals(id).limit(2).toArray()
  if (rows.length !== 1 || rows[0].type !== type || !rows[0][type + 'Issue']) return
  if (
    (await db.syncMeta.get('conflict:' + id)) ||
    (await db.syncMeta.get(pendingKey))?.value?.items.some((item) => item.recordId === id)
  )
    return
  if (matchesLocalCopy(rows[0], type, await db.kv.get(id))) return rows[0]
}

function inspectRejectedSetting(db, type) {
  return db.transaction('r', db.kv, db.syncMeta, db.outbox, () => currentRejectedSetting(db, type))
}

export const inspectRejectedProfile = (db) => inspectRejectedSetting(db, 'profile')
export const inspectRejectedPreferences = (db) => inspectRejectedSetting(db, 'preferences')

async function repairRejectedSetting(scope, snapshot, type, replace) {
  const { db } = scope
  scope.assertCurrent()
  await db.transaction('rw', db.kv, db.syncMeta, db.outbox, async () => {
    const row = await currentRejectedSetting(db, type)
    if (!row || JSON.stringify(row) !== JSON.stringify(snapshot))
      throw new Error('本机资料已变化，请重新核对')
    const live = await db.kv.get(row.recordId)
    const value = replace(row)
    scope.assertCurrent()
    await writeRecord('kv', { ...live, value, updatedAt: Date.now() })
    scope.assertCurrent()
  })
  if (scope.isCurrent()) scheduleSync(0)
}

export async function repairRejectedPreferences(scope, snapshot) {
  const { preferenceRepairPlan } = await import('../stores/learningSettings')
  return repairRejectedSetting(scope, snapshot, 'preferences', (row) => {
    const { value, changes } = preferenceRepairPlan(row.record.value)
    if (!changes.length) throw new Error('无法自动修正，请在学习设置中核对')
    return value
  })
}

export function repairRejectedProfile(scope, snapshot, patch) {
  return repairRejectedSetting(scope, snapshot, 'profile', (row) => {
    if (
      Object.keys(patch).length !== row.profileIssue.length ||
      row.profileIssue.some((key) => !Object.hasOwn(patch, key) || patch[key] == null)
    )
      throw new Error('请逐项修正个人资料')
    const { value, errors } = checkProfile(patch)
    if (Object.keys(errors).length) throw new Error(Object.values(errors)[0])
    if (value.daily_goal_min === 0) throw new Error('每日专注目标应为1–1440分钟')
    return { ...row.record.value, ...value }
  })
}

async function editableDateCopy(db, item) {
  if (!item?.dateIssue?.length || !['task', 'timeNode'].includes(item.type)) return false
  const id = item.recordId
  if (await db.syncMeta.get('conflict:' + id)) return false
  if ((await db.outbox.where('recordId').equals(id).count()) !== 1) return false
  return matchesLocalCopy(item, item.type, await db[TABLE_BY_TYPE[item.type]].get(id))
}

export function inspectRejectedDates(db) {
  return db.transaction('r', db.tasks, db.timeNodes, db.syncMeta, db.outbox, async () => {
    const rows = await db.outbox
      .where('type')
      .anyOf('task', 'timeNode')
      .filter((r) => !!r.dateIssue)
      .toArray()
    if (!rows.length) return []
    const pending = (await db.syncMeta.get(pendingKey))?.value
    const sent = new Set(pending?.items.map((it) => it.recordId))
    const result = []
    for (const item of rows) {
      if (!sent.has(item.recordId) && (await editableDateCopy(db, item))) result.push(item)
    }
    return result
  })
}

export async function repairRejectedDates(scope, snapshot, patch) {
  const { db } = scope
  scope.assertCurrent()
  await db.transaction('rw', db.tasks, db.timeNodes, db.syncMeta, db.outbox, async () => {
    const item = await db.outbox.get(snapshot.id)
    const pending = (await db.syncMeta.get(pendingKey))?.value
    if (
      !item ||
      JSON.stringify(snapshot) !== JSON.stringify(item) ||
      !(await editableDateCopy(db, item)) ||
      pending?.items.some((it) => it.recordId === item.recordId)
    )
      throw new Error('本机记录已变化，请重新核对')
    const keys = invalidDates(item.type, item.record)
    if (
      !keys.length ||
      Object.keys(patch).length !== keys.length ||
      keys.some((key) => !Object.hasOwn(patch, key) || typeof patch[key] !== 'string')
    )
      throw new Error('请逐项修正日期')
    const table = TABLE_BY_TYPE[item.type]
    const live = await db[table].get(item.recordId)
    const row =
      item.type === 'task' ? { ...live, ...patch } : { ...live, value: { ...live.value, ...patch } }
    if (invalidDates(item.type, row).length) throw new Error('请填写有效日期')
    scope.assertCurrent()
    await writeRecord(table, row)
    scope.assertCurrent()
  })
  if (scope.isCurrent()) scheduleSync(0)
}

function rejectedChanges(error, sentById, operationId) {
  if (error.status !== 400) return
  const detail = error.data
  if (detail?.reason === 'invalid_mistake_images') {
    // A generic 400 or a response for another operation cannot release a durable command.
    const ids = detail.record_ids
    if (
      ![40001, 40004].includes(error.code) ||
      !operationId ||
      detail.operation_id !== operationId ||
      !Array.isArray(ids) ||
      !ids.length ||
      new Set(ids).size !== ids.length
    )
      return
    for (const id of ids) {
      const sent = sentById.get(id)
      const record = sent?.record
      if (
        sent?.type !== 'mistake' ||
        record?.type !== 'mistake' ||
        record.id !== id ||
        !['images', 'answerImages'].some(
          (field) =>
            Object.hasOwn(record, field) &&
            (!Array.isArray(record[field]) || record[field].length > 0),
        )
      )
        return
    }
    return ids.map((id) => ({ id, marker: { imageIssue: true } }))
  }
  if (error.code !== 40004) return
  // 旧命令必须先按原操作号重放。只有明确拒绝且原命令确有该字段，才释放
  // 这次命令。后续扫描按正文隔离异常项，无需修改原件或增加持久化标记。
  if (error.data == null && error.message === '记录包含受保护字段') {
    const row = [...sentById.values()].find((item) => hasProtectedField(item.record))
    if (row) return [{ id: row.recordId, marker: null }]
  }
  if (detail?.record_type === 'task' || detail?.record_type === 'timeNode') {
    const row = sentById.get(detail.record_id)
    if (
      row?.type !== detail.record_type ||
      row.record?.type !== row.type ||
      row.record.id !== detail.record_id ||
      !Array.isArray(detail.fields)
    )
      return
    const dates = invalidDates(row.type, row.record)
    if (
      !dates.length ||
      detail.fields.length !== dates.length ||
      !dates.every((key) => detail.fields.includes(key))
    )
      return
    return [{ id: row.recordId, marker: { dateIssue: dates } }]
  }
  const fields = rejectedProfileFields(error, sentById.get('profile'))
  if (fields) return [{ id: 'profile', marker: { profileIssue: fields } }]
  const id = SETTING_KEYS.get('preferences')
  const sent = sentById.get(id)
  if (
    error.data?.record_id !== id ||
    error.data.record_type !== 'preferences' ||
    !Array.isArray(error.data.fields) ||
    sent?.type !== 'preferences' ||
    sent.record?.type !== 'preferences' ||
    sent.record.id !== id ||
    sent.record.key !== id
  )
    return
  return [{ id, marker: { preferencesIssue: true } }]
}

function rejectedProfileFields(error, sent) {
  if (
    sent?.type !== 'profile' ||
    sent.record?.type !== 'profile' ||
    sent.record.key !== 'profile' ||
    sent.record.id !== 'profile'
  )
    return
  const { errors } = checkProfile(sent.record.value)
  const local = Object.keys(errors).filter((field) => Object.hasOwn(profileLabels, field))
  // Old servers did not identify the record. Never split an ambiguous failed command.
  if (error.data == null) {
    if (error.message === '个人设置内容无效' && local.length) return local
    return
  }
  const { record_id, record_type, fields } = error.data
  if (
    record_id !== 'profile' ||
    record_type !== 'profile' ||
    !Array.isArray(fields) ||
    !fields.length ||
    !fields.every(
      (key) =>
        typeof key === 'string' &&
        Object.hasOwn(profileLabels, key) &&
        Object.hasOwn(sent.record.value ?? {}, key),
    )
  )
    return
  return [...new Set(fields)]
}

async function pushOutbox(scope, blocked, retries = 3) {
  const { db } = scope
  let batch
  let replaying = false
  let followUp = false
  const tables = [...SYNCABLE_TABLES.map((name) => db[name]), db.outbox, db.syncMeta]
  await db.transaction('rw', tables, async () => {
    scope.assertCurrent()
    batch = (await db.syncMeta.get(pendingKey))?.value
    for (const group of await outboxCopies(db, batch)) {
      if (group.redundant) await db.outbox.bulkDelete(group.rows.slice(1).map((row) => row.id))
      else blocked.add(group.id)
    }
    scope.assertCurrent()
    // A valid command may already have committed. Only a repeated ID *in the
    // command* proves the server could not have applied any of its changes.
    if (batch && new Set(batch.items.map((item) => item.recordId)).size === batch.items.length) {
      replaying = true
      return
    }
    const items = await readyChanges(db, blocked)
    if (!items.length) {
      if (batch) await db.syncMeta.delete(pendingKey)
      batch = undefined
      scope.assertCurrent()
      return
    }
    // 将批次与操作ID持久化；响应丢失或页面重启时重放完全相同的命令。
    batch = { operationId: uid('op-'), items }
    await db.syncMeta.put({ key: pendingKey, value: plain(batch) })
    scope.assertCurrent()
  })
  if (!batch) return
  const changes = batch.items.map((it) => ({
    id: it.recordId,
    expectedRevision: it.expectedRevision,
    record: it.record,
  }))
  const sentById = new Map(batch.items.map((item) => [item.recordId, item]))
  // A replay or a late response must not decide between divergent copies.
  async function receiptTarget(id) {
    const rows = await db.outbox.where('recordId').equals(id).limit(2).toArray()
    const current = rows[0]
    const sent = sentById.get(id)
    // 只有同一基础修订上的新编辑才能继承回执。版本标记相同（含旧队列均无标记）
    // 时还要核对正文，避免旧回执覆盖另一份离线副本。
    if (
      rows.length > 1 ||
      (current && !(await queuedTarget(db, current))) ||
      (await db.syncMeta.get('conflict:' + id)) ||
      (current &&
        (current.id !== sent.id ||
          current.type !== sent.type ||
          current.expectedRevision !== sent.expectedRevision ||
          (current.version === sent.version
            ? !sameCopy(current.record, sent.record)
            : !current.version || current.basedOnOperation !== batch.operationId)))
    )
      blocked.add(id)
    if (!blocked.has(id)) return current
  }

  let data
  try {
    scope.assertCurrent()
    data = await syncApi.commands(batch.operationId, changes)
  } catch (error) {
    scope.assertCurrent()
    const rejected = rejectedChanges(error, sentById, batch.operationId)
    if (rejected) {
      let retryImages = false
      const applied = await finishBatch(scope, batch, async () => {
        for (const { id, marker } of rejected) {
          const sent = sentById.get(id)
          const current = await receiptTarget(id)
          if (!current) continue
          if (
            current.version !== sent.version ||
            current.expectedRevision !== sent.expectedRevision ||
            JSON.stringify(current.record) !== JSON.stringify(sent.record)
          ) {
            // A repaired image may already be waiting behind the rejected command.
            // Let the next scan include that version immediately.
            if (marker?.imageIssue) continue
            queued = true
          } else if (marker) {
            if (marker.imageIssue && (await hasUploads(db, id, current.record))) {
              marker.retryImages = true
              retryImages = true
            }
            await db.outbox.update(current.id, marker)
          }
          blocked.add(id)
        }
      })
      if (applied && retryImages && scope.isCurrent()) scheduleSync()
      // Bound immediate retries for long invalid backlogs. A timeout never
      // reaches this path and still replays the exact saved operation.
      if (applied && retries > 0) await pushOutbox(scope, blocked, retries - 1)
      return true
    }
    let conflict
    if (error.code === 40902) {
      conflict = error.data?.conflicts?.[0]
      if (!conflict || !sentById.has(conflict.id)) throw error
      checkServerEntry(conflict, { conflict: true })
    } else if (error.code === 42201 && error.data?.record_id) {
      const id = error.data.record_id
      const sent = sentById.get(id)
      if (sent?.type !== 'session' || !sent.record) throw error
      const cloud = await syncApi.records()
      scope.assertCurrent()
      checkRecordPage(cloud)
      const current = cloud.records.find((row) => row.id === id)
      conflict = {
        id,
        revision: current?.revision ?? 0,
        record: current?.record ?? null,
        invalid_session: true,
        message: error.message,
      }
    } else if (error.code !== 40903) {
      throw error
    }

    let entry
    const applied = await finishBatch(scope, batch, async () => {
      if (!conflict) return
      const current = await receiptTarget(conflict.id)
      if (!current) {
        entry = (await db.syncMeta.get(`conflict:${conflict.id}`))?.value
        return
      }
      // 版本冲突需要用户裁决最新修改。计时校验只针对送检的那份正文，
      // 补查云端期间的新编辑或删除留在队列，下一轮单独校验。
      if (conflict.invalid_session) {
        const sent = sentById.get(conflict.id)
        if (
          current.id !== sent.id ||
          current.version !== sent.version ||
          JSON.stringify(current.record) !== JSON.stringify(sent.record)
        )
          return
      }
      entry = await holdConflict(db, conflict, current)
      if (conflict.invalid_session) {
        const local = await db.sessions.get(conflict.id)
        if (local)
          await db.sessions.put({
            ...local,
            validation_issue: error.message,
            conflict_duration_sec: local.actualSec,
            actualSec: 0,
          })
      }
    })
    scope.assertCurrent()
    if (!applied) return true
    if (conflict) reflectConflict(conflict.id, entry)
    else console.warn('操作 ID 复用，下轮换新 opId 重试')
    if (conflict?.invalid_session) {
      queued = true
      return true
    }
    return
  }

  // A same-length list with duplicate or unrelated IDs is not a receipt.
  if (
    (data.operationId != null && data.operationId !== batch.operationId) ||
    !Array.isArray(data.changed) ||
    data.changed.length !== batch.items.length ||
    new Set(data.changed.map((change) => change.id)).size !== batch.items.length ||
    data.changed.some((change) => !matchesReceipt(change, sentById.get(change.id)))
  )
    throw new Error('同步响应不匹配，保留待确认批次')

  await finishBatch(scope, batch, async () => {
    for (const ch of data.changed) {
      const sent = sentById.get(ch.id)
      const current = await receiptTarget(ch.id)
      if (sent.type === 'mistake' && ch.record) await releaseUploads(db, ch.id, ch.record)
      if (current && current.version === sent.version) {
        await applyServerRecord(ch.id, ch.revision, ch.record)
        await db.outbox.delete(current.id)
      } else if (current) {
        // Only rebase a newer local edit. Never replace it with the sent body.
        await applyRevision(ch.id, ch.revision, ch.record, sent.type)
        await db.outbox.update(current.id, {
          expectedRevision: ch.revision,
          basedOnOperation: undefined,
        })
        if (replaying) followUp = true
      }
    }
  })
  if (followUp) queued = true
  return true
}

const LEGACY_MISTAKE_RECOVERY = 'legacy:mistake-recovery:v1'

async function repairMissedMistake(scope, { id, record, revision }) {
  if (record?.type !== 'mistake' || typeof record.nextReviewAt !== 'string' || !revision)
    return false
  const { mistakes, outbox, syncMeta } = scope.db
  return scope.db.transaction('rw', mistakes, outbox, syncMeta, async () => {
    scope.assertCurrent()
    if (await syncMeta.get(`conflict:${id}`)) return false
    if (await outbox.where('recordId').equals(id).first()) return false
    const batch = await syncMeta.get(pendingKey)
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
async function reconcileLegacyMistakes(scope) {
  const { mistakes, syncMeta } = scope.db
  if (await syncMeta.get(LEGACY_MISTAKE_RECOVERY)) return
  const candidates = await mistakes
    .filter(
      (row) => row._rev > 0 && (row.nextReviewAt == null || typeof row.nextReviewAt === 'number'),
    )
    .count()
  if (candidates) {
    scope.assertCurrent()
    const data = await syncApi.records()
    scope.assertCurrent()
    checkRecordPage(data)
    for (const entry of data.records) await repairMissedMistake(scope, entry)
  }
  scope.assertCurrent()
  await syncMeta.put({ key: LEGACY_MISTAKE_RECOVERY, value: 1 })
}

async function holdTypeConflict(syncMeta, { id, record, revision }) {
  await syncMeta.put({
    key: `conflict:${id}`,
    value: {
      id,
      label: '学习记录',
      ambiguousTypes: true,
      serverRevision: revision,
      serverRecord: record,
    },
  })
}

async function pullAll(scope) {
  const localDb = scope.db
  const { outbox, syncMeta } = localDb
  const cursor = (await syncMeta.get('pullCursor'))?.value
  scope.assertCurrent()
  const data = await syncApi.records(cursor === undefined ? undefined : { since: cursor })
  scope.assertCurrent()
  let changed = false
  // 等待网络期间其他标签页可能已完成一次同步。读待发队列、合并和推进游标必须一起提交。
  const applied = await localDb.transaction(
    'rw',
    ...SYNCABLE_TABLES.map((name) => localDb[name]),
    outbox,
    syncMeta,
    async () => {
      scope.assertCurrent()
      if ((await syncMeta.get('pullCursor'))?.value !== cursor) return false
      checkRecordPage(data, cursor)
      const targets = new Map()
      for (const { id, record } of data.records) {
        const table = record && TABLE_BY_TYPE[record.type]
        if (table) targets.set(id, table)
      }
      const collisions = await conflictingIds(localDb, targets)
      for (const entry of data.records) {
        const { id, record, revision } = entry
        if (await syncMeta.get(`conflict:${id}`)) continue
        if (await outbox.where('recordId').equals(id).first()) continue
        if (record === null) {
          // The server sends no type with a deletion. Never guess which
          // local record it referred to, even when only one revision is older.
          const matches = []
          for (const name of deletionTargets(id)) {
            const row = await localDb[name].get(id)
            if (row) matches.push({ name, revision: row._rev || 0 })
          }
          if (!matches.some((row) => row.revision < revision)) continue
          if (matches.length > 1) {
            await holdTypeConflict(syncMeta, entry)
            continue
          }
          await localDb[matches[0].name].delete(id)
          changed = true
          continue
        }
        const name = targets.get(id)
        if (!name) continue
        if (collisions.has(id)) {
          await holdTypeConflict(syncMeta, entry)
          continue
        }
        const row = await localDb[name].get(id)
        if (!row || (row._rev || 0) < revision) {
          const { type: _t, ...value } = record
          await localDb[name].put({ ...value, _rev: revision })
          changed = true
        } else if (name === 'mistakes' && row._rev === revision) {
          if (await repairMissedMistake(scope, entry)) queued = true
        }
      }
      if (cursor === undefined) await syncMeta.put({ key: LEGACY_MISTAKE_RECOVERY, value: 1 })
      await syncMeta.put({ key: 'lastPullAt', value: Date.now() })
      if (data.cursor !== undefined) await syncMeta.put({ key: 'pullCursor', value: data.cursor })
      scope.assertCurrent()
      return true
    },
  )
  scope.assertCurrent()
  // 另一窗口已推进游标或用户刚完成冲突裁决，重新加载其提交的本地视图。
  if (!applied) return true
  if (data.hasMore) queued = true
  if (Number.isFinite(data.serverTime)) {
    syncState.serverOffsetMs = data.serverTime - Date.now()
    calibrateClock(data.serverTime)
  }
  return changed
}

// Resolving a conflict can refresh the UI outside the serialized sync batch.
// A second login to the same account may reuse the very same database.
function storeRefreshScope() {
  const scope = localAccountScope()
  const auth = useAuthStore()
  const owner = auth.user?.id
  const generation = auth.sessionGeneration
  const current = () =>
    scope.isCurrent() && auth.user?.id === owner && auth.sessionGeneration === generation
  return { scope, current }
}

// Publish the three lists together, only after checking the original session.
async function reloadStores({ scope, current } = storeRefreshScope()) {
  const [s, t, k, m, settings, profile, nodes] = await Promise.all([
    import('../stores/subjects'),
    import('../stores/timer'),
    import('../stores/tasks'),
    import('../stores/mistakes'),
    import('../stores/learningSettings'),
    import('../stores/profile'),
    import('../stores/timeNodes'),
  ])
  if (!current()) return false
  const { subjects, sessions, tasks } = scope.db
  const [subjectRows, sessionRows, taskRows] = await Promise.all([
    subjects.toArray(),
    sessions.toArray(),
    tasks.toArray(),
  ])
  if (!current()) return false
  const ss = s.useSubjectsStore()
  ss.list = subjectRows
  ss.loaded = true
  const tm = t.useTimerStore()
  tm.sessions = sessionRows
  tm.loaded = true
  const tk = k.useTasksStore()
  tk.list = taskRows
  tk.loaded = true
  await m.useMistakesStore().load(true)
  if (!current()) return false
  await settings.useLearningSettingsStore().load(true)
  if (!current()) return false
  await profile.useProfileStore().load(true)
  if (!current()) return false
  await nodes.useTimeNodesStore().load(true)
  return current()
}

// 首次登录：把本地所有未同步记录入队（换设备也能恢复）
async function bootstrapLocal(scope) {
  const { db } = scope
  const tables = [...SYNCABLE_TABLES.map((name) => db[name]), db.outbox, db.syncMeta]
  await db.transaction('rw', tables, async () => {
    scope.assertCurrent()
    // Another tab may have completed the same first pull while this tab was offline.
    if (await db.syncMeta.get('bootstrapDone')) return
    const pending = new Set(await db.outbox.orderBy('recordId').keys())
    const held = new Set(await db.syncMeta.where('key').startsWith('conflict:').primaryKeys())
    for (const table of SYNCABLE_TABLES) {
      const rows = await db[table].toArray()
      for (const row of rows) {
        if (row._rev || !row.id) continue
        const type = table === 'kv' ? row.syncType : TYPE_BY_TABLE[table]
        if (table === 'kv' && (SETTING_KEYS.get(type) !== row.id || row.key !== row.id)) continue
        if (held.has(`conflict:${row.id}`) || pending.has(row.id)) continue
        await addOutboxChange(db.outbox, row.id, type, 0, stripLocal(row, type))
        pending.add(row.id)
      }
    }
    await db.syncMeta.put({ key: 'bootstrapDone', value: 1 })
    scope.assertCurrent()
  })
}

let syncing = false
let queued = false
let timer = null
let periodicStarted = false
let syncCompletion = Promise.resolve()

// 首次同步先把云端记录落到本地，再决定哪些本机记录需要入队。
// 新设备会本地预置 8 个固定 ID 的默认科目；若先推送，它们的
// expectedRevision=0 会与云端已有 revision 冲突，产生一串假冲突。
async function ensureBootstrapped(scope) {
  if (await scope.db.syncMeta.get('bootstrapDone')) return { ready: true, pulled: false }
  let pulled = false
  try {
    pulled = await pullAll(scope)
  } catch (e) {
    // 离线首登不抢先入队；下次同步继续重试预拉取，避免制造假冲突。
    console.warn('首次同步预拉取失败，稍后重试', e?.message || e)
    return { ready: false, pulled: false }
  }
  await bootstrapLocal(scope)
  return { ready: true, pulled }
}

// 换号前等待当前批次结束，期间禁止新批次；旧请求始终在旧账号/旧库下收尾。
export async function pauseSyncForAccountSwitch() {
  pauseSessions()
  clearTimeout(timer)
  queued = false
  await syncCompletion
  const timerModule = await import('../stores/timer')
  if (timerModule.waitForTimerPersistence) await timerModule.waitForTimerPersistence()
}

export function resumeSyncAfterAccountSwitch() {
  if (resumeSessions()) scheduleSync(0)
}

export async function waitForSync() {
  await syncCompletion
}

export async function syncNow() {
  const scope = syncSession()
  if (!scope.ready()) return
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
    // 离线启动时可能只有缓存资料。先验证 Cookie 归属，再允许任何业务请求。
    if (!scope.auth.accessToken && !(await scope.auth.tryRefresh())) return false
    scope.assertCurrent()
    const refresh = { scope, current: scope.isCurrent }
    if (await refreshConflictList(scope)) await reloadStores(refresh)
    const bootstrap = await ensureBootstrapped(scope)
    if (!bootstrap.ready) return false
    await reconcileLegacyMistakes(scope)
    scope.assertCurrent()
    // 先把离线拍的错题图补传为附件 key，再推送记录
    const uploaded = await flushMistakeImages(enqueueRecord, scope, matchesLocalCopy)
    await flushCommunity(scope)
    const blocked = new Set()
    const pushed = await pushOutbox(scope, blocked)
    const changed = await pullAll(scope)
    // 首登预拉取后刷新一次：云端默认科目进入 UI，旧数据迁移在 push 之后入队，等下一轮发送。
    const resolvedElsewhere = await refreshConflictList(scope)
    if (changed || pushed || uploaded.length || bootstrap.pulled || resolvedElsewhere)
      await reloadStores(refresh)
    scope.assertCurrent()
    if (blocked.size) return false
    await scope.db.syncMeta.put({ key: 'lastSyncAt', value: Date.now() })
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
  const scope = syncSession()
  if (!scope.ready()) return
  clearTimeout(timer)
  timer = setTimeout(() => {
    if (scope.ready()) syncNow()
  }, delay)
}

// 登录后调用：首登全量 + 定时 + 回到前台时同步
export async function initSyncForUser() {
  const auth = useAuthStore()
  if (!auth.isLoggedIn || auth.isSuperAdmin) return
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
