// 本地主库：IndexedDB（Dexie）。学习数据全部先落地本地，可离线使用；
// 后端上线后再通过 /sync 增量同步。设置与"当前这颗番茄"仍存 localStorage。
import Dexie from 'dexie'
import { DEFAULT_SUBJECTS } from '../data/subjects'

export const LEGACY_SESS_KEY = 'yanshi:sessions'
export const CUR_KEY = 'yanshi:current'
const GUEST_ACTIVE_AUTHORITY = `${CUR_KEY}:guest-v2`
export const MIGRATE_FLAG = 'yanshi:db_migrated_v1'

export function uid(prefix = '') {
  return prefix + Date.now().toString(36) + Math.random().toString(36).slice(2, 8)
}

export const db = new Proxy(
  {},
  {
    get(_, prop) {
      const value = currentDb[prop]
      return typeof value === 'function' ? value.bind(currentDb) : value
    },
    set(_, prop, value) {
      currentDb[prop] = value
      return true
    },
    has(_, prop) {
      return prop in currentDb
    },
  },
)

// 每个账号独立 IndexedDB，避免换号后把上一个账号的未同步记录重新入队
let currentDb = createDb('yanshi_db')
let accountId = null
let switching = null

function createDb(name) {
  const instance = new Dexie(name)

  instance.version(1).stores({
    // 科目：id 主键，order 排序，archived 归档
    subjects: 'id, archived, order',
    // 番茄记录：date 用于按天聚合，subjectId / activityType 用于筛选
    sessions: 'id, date, subjectId, startedAt, activityType',
    // 任务：done / dueDate / createdAt / subjectId
    tasks: 'id, done, dueDate, createdAt, subjectId',
    // 错题：nextReviewAt 复习到期，*tags 多标签索引
    mistakes: 'id, subjectId, nextReviewAt, createdAt, *tags',
    // 键值（头像等）
    kv: 'key',
  })

  // v0.3 同步：outbox 待发变更、syncMeta 同步状态（增量声明，不影响已有表）
  instance.version(2).stores({
    outbox: '++id, recordId, type, createdAt',
    syncMeta: 'key',
  })

  // v0.4 离线社区：本地待上传动态、待同步收藏状态
  instance.version(3).stores({
    localPosts: 'id, createdAt',
    localFavs: 'resourceId, updatedAt',
  })

  instance.version(4).stores({ timeNodes: 'id' })
  instance.version(5).stores({ imageCache: 'key, lastAccessedAt, size' })
  return instance
}

// 当前账号的「进行中的番茄」存储键（未登录时用公用键）
export function currentKey() {
  return accountId ? `${CUR_KEY}:u${accountId}` : CUR_KEY
}

// Old bundles can still overwrite the v1 localStorage key while a tab is open.
// Keep the guest authority separate; null is a durable ended-round tombstone.
// The original key is only a compatibility mirror after the first v2 write.
export function readCurrentRaw(key = currentKey()) {
  if (key === CUR_KEY) {
    const authority = localStorage.getItem(GUEST_ACTIVE_AUTHORITY)
    if (authority !== null) return JSON.parse(authority).raw
  }
  return localStorage.getItem(key)
}

export function writeCurrentRaw(key, raw) {
  if (key === CUR_KEY) {
    localStorage.setItem(GUEST_ACTIVE_AUTHORITY, JSON.stringify({ raw }))
    // The guest update is committed. A full or temporarily unavailable v1
    // mirror must not turn a started timer or a saved finish into a failure.
    tryRepairGuestMirror()
    return
  }
  if (raw === null) localStorage.removeItem(key)
  else localStorage.setItem(key, raw)
}

function tryRepairGuestMirror() {
  try {
    repairGuestCurrentMirror()
  } catch {
    // Another storage event or resumeOnLoad can retry from the v2 snapshot.
  }
}

// Repair the non-authoritative v1 mirror when a pre-upgrade tab writes it.
// Reload also repairs it, even if both tabs closed before this event was handled.
export function repairGuestCurrentMirror() {
  if (localStorage.getItem(GUEST_ACTIVE_AUTHORITY) === null) return
  const raw = readCurrentRaw(CUR_KEY)
  if (localStorage.getItem(CUR_KEY) === raw) return
  if (raw === null) localStorage.removeItem(CUR_KEY)
  else localStorage.setItem(CUR_KEY, raw)
}
if (typeof window !== 'undefined') {
  window.addEventListener('storage', (event) => {
    if (event.key === CUR_KEY || event.key === GUEST_ACTIVE_AUTHORITY) {
      tryRepairGuestMirror()
    }
  })
}

async function migrateGuestData(guest, target) {
  const tables = [
    'subjects',
    'sessions',
    'tasks',
    'mistakes',
    'outbox',
    'localPosts',
    'localFavs',
    'kv',
    'timeNodes',
  ]
  const snapshots = await guest.transaction('r', tables, async () =>
    Promise.all(tables.map((table) => guest[table].toArray())),
  )
  const migrated = await target.transaction('rw', tables, async () => {
    for (const table of tables) {
      if (await target[table].count()) return false
    }
    for (const [index, table] of tables.entries()) {
      if (snapshots[index].length) await target[table].bulkPut(snapshots[index])
    }
    return true
  })
  // 跨库无法共用事务：先完整提交目标库，再清理游客库，失败时保留源数据。
  if (migrated) {
    await guest.transaction('rw', tables, async () => {
      for (const table of tables) await guest[table].clear()
    })
  }
  return migrated
}

// 服务端用 mistake/<上传者 ID>/<文件> 存储错题图，旧房间共享可能在其他成员端留下缓存。
export function isForeignMistakeImage(key, owner = accountId) {
  const uploader = /^mistake\/(\d+)\//.exec(key)?.[1]
  return uploader !== undefined && uploader !== String(owner)
}

async function evictSharedMistakeImages(target, owner) {
  const keys = await target.imageCache.where('key').startsWith('mistake/').primaryKeys()
  const shared = keys.filter((key) => isForeignMistakeImage(key, owner))
  if (shared.length) await target.imageCache.bulkDelete(shared)
}

// 登录、登出和启动时切换账号数据源。复制游客数据需要显式传入选项。
export async function activateAccount(userId, { migrateGuest = false } = {}) {
  const nextId = userId ? Number(userId) : null
  if (nextId === accountId && !switching && currentDb.isOpen()) return

  // Opening IndexedDB can take arbitrarily long. Only the newest switch may
  // publish a handle or close the previous one, even when returning to A.
  const attempt = Symbol()
  const assertLatest = () => {
    if (switching !== attempt) throw new Error('账号已切换，请在当前账号重新操作')
  }
  const source = currentDb
  const next =
    nextId === accountId && !switching
      ? source
      : createDb(nextId ? `yanshi_db_u${nextId}` : 'yanshi_db')
  switching = attempt
  try {
    await next.open()
    assertLatest()
    let claimedGuest = false
    if (nextId && migrateGuest && accountId === null) {
      claimedGuest = await migrateGuestData(source, next)
      assertLatest()
    }
    // A cache failure must not prevent login. Reads and writes check ownership separately.
    await evictSharedMistakeImages(next, nextId).catch(() => {})
    assertLatest()
    if (source !== next) source.close()
    currentDb = next
    accountId = nextId

    if (claimedGuest) {
      const guestCurrent = readCurrentRaw(CUR_KEY)
      const accountCurrent = localStorage.getItem(currentKey())
      if (guestCurrent && !accountCurrent) localStorage.setItem(currentKey(), guestCurrent)
      if (guestCurrent) writeCurrentRaw(CUR_KEY, null)
    }
  } finally {
    if (next !== currentDb) next.close()
    if (switching === attempt) switching = null
  }
}

// Capture the actual account database, not just a numeric user ID (A→B→A is stale too).
export function localAccountScope() {
  const source = currentDb
  return {
    db: source,
    isCurrent: () => source === currentDb && !switching,
    assertCurrent() {
      if (source !== currentDb || switching) throw new Error('账号已切换，请在当前账号重新操作')
    },
  }
}

export function activeAccountId() {
  return accountId
}

// 首次启动：写入默认科目
async function seedSubjects(target) {
  const count = await target.subjects.count()
  if (count === 0) {
    await target.subjects.bulkAdd(
      DEFAULT_SUBJECTS.map((s, i) => ({
        id: s.id,
        name: s.name,
        color: s.color,
        icon: s.icon,
        tags: [],
        order: i,
        archived: 0,
        builtin: 1,
        createdAt: Date.now(),
      })),
    )
  }
}

// 旧记录没有账号归属，只能写入游客库。旧版完成标记可能来自失败、
// 已认领或主动删除；没有可验证的收据时不自动恢复、也不清理源数据。
const LEGACY_RECEIPT = 'guest:legacy-sessions:v1'

function matchesLegacy(row, source) {
  return (
    row.status === 'done' &&
    row.mode === 'timer' &&
    row.actualSec === (source.actualSec ?? 0) &&
    row.date === source.date &&
    (source.startedAt == null || row.startedAt === source.startedAt) &&
    (source.endedAt == null || row.endedAt === source.endedAt)
  )
}

async function migrateLegacy(guest) {
  try {
    if (localStorage.getItem(MIGRATE_FLAG)) return
    const raw = localStorage.getItem(LEGACY_SESS_KEY)
    if (!raw) return
    const old = JSON.parse(raw)
    if (!Array.isArray(old)) return
    const finished = old.filter((x) => x.status === 'done')
    if (!finished.length) return

    // The receipt and the whole batch commit together. An interrupted mirror
    // write can then be retried without issuing a new ID for an anonymous row.
    const committed = await guest.transaction(
      'rw',
      guest.sessions,
      guest.syncMeta,
      guest.subjects,
      async () => {
        const receipt = await guest.syncMeta.get(LEGACY_RECEIPT)
        if (receipt && receipt.value.ids.length !== finished.length) return false
        const ids = finished.map((x, i) => String(x.id ?? receipt?.value.ids[i] ?? uid('s')))
        if (new Set(ids).size !== ids.length) return false
        const existing = await guest.sessions.bulkGet(ids)
        const validIds = new Set((await guest.subjects.toArray()).map((s) => s.id))
        const rows = []
        for (const [i, x] of finished.entries()) {
          if (receipt && (receipt.value.ids[i] !== ids[i] || !existing[i])) return false
          if (existing[i]) {
            if (!matchesLegacy(existing[i], x)) return false
            continue
          }
          rows.push({
            id: ids[i],
            subjectId: validIds.has(x.subject) ? x.subject : 'other',
            mode: 'timer',
            activityType: '',
            plannedMin: x.plannedMin ?? 25,
            actualSec: x.actualSec ?? 0,
            status: 'done',
            startedAt: x.startedAt ?? Date.now(),
            endedAt: x.endedAt ?? Date.now(),
            date: x.date,
            note: x.note || '',
            createdAt: x.endedAt ?? Date.now(),
          })
        }
        // Never overwrite a pre-existing guest row. A constraint error rolls back
        // every insert, including the new receipt.
        if (rows.length) await guest.sessions.bulkAdd(rows)
        if (!receipt) await guest.syncMeta.put({ key: LEGACY_RECEIPT, value: { ids } })
        return true
      },
    )
    if (committed && localStorage.getItem(LEGACY_SESS_KEY) === raw)
      localStorage.setItem(MIGRATE_FLAG, '1')
  } catch {
    console.warn('旧计时迁移未完成，源记录已保留')
  }
}

export async function initDb() {
  const target = currentDb
  await seedSubjects(target)
  if (target === currentDb && accountId === null) await migrateLegacy(target)
}
