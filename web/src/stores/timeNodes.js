import { syncSession } from '../sync/session'
import { defineStore } from 'pinia'
import { validateTimedRecord } from '../utils/learningRecordValidation'
import { uid } from '../db'
import { writeRecord, enqueueDelete } from '../sync/engine'
import { RECORD_TABLES, conflictingIds } from '../sync/recordTypes'
import { timeNodeApi } from '../api'
import { localSessionScope } from './localSessionScope'

const refreshes = new WeakMap()

// 接口返回完整列表，但网络等待期间其他窗口可能已经完成了增删改及出队。
// 仅对请求前后未变且已同步的行应用更新或删除，未入队的首次同步数据也要保留。
async function mergeNodes(db, local, rows, current) {
  // 空字符串也可迭代，只有接口约定的数组才能作为删除依据。
  if (!Array.isArray(rows)) throw new Error('时间节点列表不完整')
  const before = new Map(local.map((row) => [row.id, row]))
  const incoming = new Map()
  for (const { id, _rev, ...value } of rows) {
    if (
      typeof id !== 'string' ||
      !id ||
      !Number.isSafeInteger(_rev) ||
      _rev < 1 ||
      incoming.has(id)
    )
      throw new Error('时间节点列表不完整')
    const row = { id, _rev, value }
    validateTimedRecord('timeNodes', row)
    incoming.set(id, row)
  }
  const { timeNodes, outbox, syncMeta } = db
  await db.transaction(
    'rw',
    ...RECORD_TABLES.map((name) => db[name]),
    outbox,
    syncMeta,
    async () => {
      // 完整的同步拉取会保存冲突双方版本。辅助列表不能先行修改这些记录。
      const targets = new Map()
      for (const id of [...before.keys(), ...incoming.keys()]) targets.set(id, 'timeNodes')
      const pending = await conflictingIds(db, targets)
      for (const id of await outbox.orderBy('recordId').keys()) pending.add(id)
      const batch = (await syncMeta.get('pendingLearningCommand'))?.value
      for (const item of batch?.items || []) pending.add(item.recordId)
      for (const key of await syncMeta.where('key').startsWith('conflict:').keys())
        pending.add(key.slice('conflict:'.length))
      const latest = new Map((await timeNodes.toArray()).map((row) => [row.id, row]))
      for (const [id, row] of latest) {
        const original = before.get(id)
        if (
          !original ||
          !row._rev ||
          pending.has(id) ||
          JSON.stringify(original) !== JSON.stringify(row)
        )
          continue
        const next = incoming.get(id)
        if (!next) await timeNodes.delete(id)
        else if (next._rev > row._rev) await timeNodes.put(next)
      }
      for (const [id, row] of incoming)
        if (!before.has(id) && !latest.has(id) && !pending.has(id)) await timeNodes.add(row)
      if (!current()) throw new Error('时间节点刷新已过期')
    },
  )
}

// 读原修订、写入或删除节点和更新待发记录共用事务，换号时一起回滚。
async function changeNode(store, mutate) {
  const { db, assertWritable } = localSessionScope()
  assertWritable()
  await db.transaction('rw', db.timeNodes, db.outbox, db.syncMeta, async () => {
    assertWritable()
    await mutate(db.timeNodes, assertWritable)
    assertWritable()
  })
  assertWritable()
  const latest = await db.timeNodes.toArray()
  assertWritable()
  store.list = latest
}

export const useTimeNodesStore = defineStore('timeNodes', {
  state: () => ({ list: [], loaded: false }),
  actions: {
    async load(force = false) {
      if (this.loaded && !force) return
      const scope = localSessionScope()
      if (!scope.current()) return
      const current = () => scope.current() && refreshes.get(this) === current
      refreshes.set(this, current)
      const local = await scope.db.timeNodes.toArray()
      if (!current()) return
      this.list = local
      const session = syncSession()
      if (session.isCurrent()) {
        try {
          const rows = await timeNodeApi.list()
          if (!current() || !session.isCurrent()) return
          await mergeNodes(scope.db, local, rows, () => current() && session.isCurrent())
          const latest = await scope.db.timeNodes.toArray()
          if (!current() || !session.isCurrent()) return
          this.list = latest
        } catch {
          /* 离线保留本人缓存 */
        }
      }
      if (!current()) return
      this.loaded = true
    },
    save(id, value) {
      return changeNode(this, async (table, assertWritable) => {
        const row = id ? await table.get(id) : null
        assertWritable()
        await writeRecord('timeNodes', { id: id || uid('node-'), value, _rev: row?._rev || 0 })
      })
    },
    remove(id) {
      return changeNode(this, () => enqueueDelete('timeNodes', id))
    },
  },
})
