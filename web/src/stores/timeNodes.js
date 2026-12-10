import { defineStore } from 'pinia'
import { localAccountScope, uid, activeAccountId } from '../db'
import { writeRecord, enqueueDelete } from '../sync/engine'
import { timeNodeApi } from '../api'
import { useAuthStore } from './auth'

export const useTimeNodesStore = defineStore('timeNodes', {
  state: () => ({ list: [], loaded: false }),
  actions: {
    async load(force = false) {
      const scope = localAccountScope()
      if (this.loaded && !force) return
      const account = activeAccountId()
      const local = await scope.db.timeNodes.toArray()
      if (!scope.isCurrent()) return
      this.list = local
      if (useAuthStore().isLoggedIn) {
        try {
          const rows = await timeNodeApi.list()
          if (!scope.isCurrent() || account !== activeAccountId()) return
          await scope.db.transaction(
            'rw',
            scope.db.timeNodes,
            scope.db.outbox,
            scope.db.syncMeta,
            async () => {
              const pending = new Set((await scope.db.outbox.toArray()).map((row) => row.recordId))
              for (const row of await scope.db.syncMeta.toArray())
                if (row.key.startsWith('conflict:')) pending.add(row.key.slice(9))
              const ids = new Set(rows.map((row) => row.id))
              for (const local of await scope.db.timeNodes.toArray())
                if (!ids.has(local.id) && !pending.has(local.id))
                  await scope.db.timeNodes.delete(local.id)
              for (const row of rows)
                if (!pending.has(row.id)) {
                  const { id, _rev, ...value } = row
                  await scope.db.timeNodes.put({ id, _rev, value })
                }
            },
          )
          const latest = await scope.db.timeNodes.toArray()
          if (!scope.isCurrent()) return
          this.list = latest
        } catch {
          /* 离线保留本人缓存 */
        }
      }
      if (!scope.isCurrent()) return
      this.loaded = true
    },
    async save(id, value) {
      const scope = localAccountScope()
      const row = id ? await scope.db.timeNodes.get(id) : null
      scope.assertCurrent()
      await writeRecord(
        'timeNodes',
        { id: id || uid('node-'), value, _rev: row?._rev || 0 },
        { scope },
      )
      const latest = await scope.db.timeNodes.toArray()
      if (scope.isCurrent()) this.list = latest
    },
    async remove(id) {
      const scope = localAccountScope()
      await enqueueDelete('timeNodes', id, scope)
      const latest = await scope.db.timeNodes.toArray()
      if (scope.isCurrent()) this.list = latest
    },
  },
})
