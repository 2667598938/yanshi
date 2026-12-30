import { defineStore } from 'pinia'
import { localAccountScope, uid, activeAccountId } from '../db'
import { writeRecord, enqueueDelete } from '../sync/engine'
import { RECORD_TABLES, conflictingIds } from '../sync/recordTypes'
import { timeNodeApi } from '../api'
import { useAuthStore } from './auth'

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
      typeof value.node_name !== 'string' ||
      !value.node_name ||
      typeof value.target_date !== 'string' ||
      !/^\d{4}-\d{2}-\d{2}$/.test(value.target_date) ||
      incoming.has(id)
    )
      throw new Error('时间节点列表不完整')
    incoming.set(id, { id, _rev, value })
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

export const useTimeNodesStore = defineStore('timeNodes', {
  state: () => ({ list: [], loaded: false }),
  actions: {
    async load(force = false) {
      const scope = localAccountScope()
      if (this.loaded && !force) return
      const auth = useAuthStore()
      const owner = auth.user?.id
      const generation = auth.sessionGeneration
      const current = () =>
        scope.isCurrent() &&
        auth.user?.id === owner &&
        auth.sessionGeneration === generation &&
        refreshes.get(this) === current
      refreshes.set(this, current)
      const local = await scope.db.timeNodes.toArray()
      if (!current()) return
      this.list = local
      if (auth.isLoggedIn && owner === activeAccountId()) {
        try {
          const rows = await timeNodeApi.list()
          if (!current()) return
          await mergeNodes(scope.db, local, rows, current)
          const latest = await scope.db.timeNodes.toArray()
          if (!current()) return
          this.list = latest
        } catch {
          /* 离线保留本人缓存 */
        }
      }
      if (!current()) return
      this.loaded = true
    },
    async save(id, value) {
      const scope = localAccountScope()
      const row = id ? await scope.db.timeNodes.get(id) : null
      scope.assertCurrent()
      await writeRecord('timeNodes', { id: id || uid('node-'), value, _rev: row?._rev || 0 })
      const latest = await scope.db.timeNodes.toArray()
      if (scope.isCurrent()) this.list = latest
    },
    async remove(id) {
      const scope = localAccountScope()
      await enqueueDelete('timeNodes', id)
      const latest = await scope.db.timeNodes.toArray()
      if (scope.isCurrent()) this.list = latest
    },
  },
})
