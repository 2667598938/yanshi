import { liveQuery } from 'dexie'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { errorTypeApi } from '../api'
import { activeAccountId, localAccountScope } from '../db'
import { useAuthStore } from '../stores/auth'
import { useToast } from './useToast'

// This catalogue belongs to one account and is never a learning-sync record.
// Old mistakes keep their own label even when this catalogue changes.
const key = 'mistake:reasons:v1'
// Keep one catalogue's worth of removals, without retaining any deleted labels.
const removalLimit = 30

function removedSince(removed, id, before) {
  // An older receipt may predate the retained history. Re-read instead of guessing.
  return (
    (removed.length === removalLimit && before < removed[0].revision) ||
    removed.some((item) => item.id === id && item.revision > before)
  )
}

function sameLabel(a, b) {
  return a.id === b.id && a.name === b.name && a.version === b.version
}

function snapshot(rows) {
  if (!Array.isArray(rows)) throw new Error('错误类型列表不可用')
  return rows.map(({ id, name, version }) => {
    if (!Number.isSafeInteger(id) || id <= 0 || typeof name !== 'string' || !name.trim())
      throw new Error('错误类型数据无效')
    // Legacy offline lists contain labels only. Keep the server's version
    // with a fresh label so edits can check what the user actually saw.
    return version == null ? { id, name } : { id, name, version }
  })
}

export function useMistakeReasons(resetDraft) {
  const auth = useAuthStore()
  const { toast } = useToast()
  const custom = ref([])
  const online = ref(navigator.onLine !== false)
  const loading = ref(false)
  const saving = ref(false)
  const ready = ref(false)
  const cacheFailed = ref(false)
  const writable = computed(() => online.value && ready.value && !loading.value && !saving.value)
  const notice = computed(() => {
    if (!auth.user) return ''
    if (!online.value)
      return custom.value.length
        ? '离线中，可选择本机已有错因。联网后才能管理类型。'
        : '离线中，暂无已缓存的自定义错因，可使用系统预置项。'
    if (loading.value) return ''
    if (!ready.value) return '暂时无法刷新自定义错因，可继续使用已有选项。'
    return cacheFailed.value ? '未能更新本机缓存，离线时可能看不到最新错因。' : ''
  })

  let active = false
  let session
  let sequence = 0
  function current(s) {
    return (
      !!s &&
      active &&
      session === s &&
      s.scope.isCurrent() &&
      !auth.activatingAccount &&
      auth.sessionGeneration === s.generation &&
      auth.user?.id === s.id &&
      activeAccountId() === s.id
    )
  }

  // Reads may finish after another tab has committed a change. Never replace a
  // newer catalogue with that response. Mutations merge into the latest rows
  // under the same IndexedDB write lock, regardless of receipt order.
  function read(s, entry) {
    if (entry?.owner !== s.id) return null
    return {
      rows: snapshot(entry.value),
      revision: entry.revision ?? 0,
      removed: entry.removed ?? [],
    }
  }

  function display(s, cached) {
    if (!current(s) || !cached?.rows || cached.revision < s.revision) return
    if (cacheFailed.value && cached.revision === s.revision) return
    s.revision = cached.revision
    s.removed = cached.removed
    custom.value = cached.rows
  }

  async function publish(s, update, valid) {
    const { db } = s.scope
    let result
    try {
      result = await db.transaction('rw', db.kv, async () => {
        const cached = read(s, await db.kv.get(key))
        if (!valid()) return
        const revision = cached?.revision ?? s.revision
        const useLocal = cacheFailed.value && revision === s.revision
        const source = !useLocal && cached ? cached.rows : snapshot(custom.value)
        const removed = !useLocal && cached ? cached.removed : s.removed
        const rows = update(source, revision, removed)
        if (!rows) return { ...cached, stale: true }
        if (rows === source && cached && !useLocal) return cached
        // Both a full list and a DELETE receipt can confirm that an ID disappeared.
        const ids = new Set(rows.map((row) => row.id))
        const missing = source.filter((row) => !ids.has(row.id))
        const next = {
          revision: revision + 1,
          removed: removed
            .concat(missing.map(({ id }) => ({ id, revision: revision + 1 })))
            .slice(-removalLimit),
        }
        await db.kv.put({ key, owner: s.id, value: rows, ...next })
        return { rows, ...next }
      })
    } catch {
      if (!valid()) return
      // A successful response is still usable if the local storage write failed.
      cacheFailed.value = true
      const rows = update(snapshot(custom.value), s.revision, s.removed)
      if (rows) custom.value = rows
      return !!rows
    }
    if (!valid() || !result) return
    cacheFailed.value = false
    display(s, result)
    return !result.stale
  }

  async function refresh() {
    const s = session
    if (!current(s) || saving.value) return
    const ticket = ++sequence
    const valid = () => ticket === sequence && current(s)
    loading.value = true
    ready.value = false
    try {
      try {
        const cached = read(s, await s.scope.db.kv.get(key))
        if (valid()) display(s, cached)
      } catch {
        // Browser storage may be unavailable. Still try the authenticated API.
      }
      if (!valid() || !online.value) return
      // 两个窗口重连时，先提交的列表未必更新。若等响应期间缓存已变，
      // 以最新本机修订重新请求一次，仍有分歧则保留缓存并等待手动重试。
      for (let attempt = 0; attempt < 2; attempt++) {
        const before = s.revision
        const { custom: rows } = await errorTypeApi.list()
        if (!valid() || !online.value) return
        const data = snapshot(rows)
        const applied = await publish(
          s,
          (source, version) => {
            if (version === before) return data
            // 多窗同时重连，另一窗已提交同一份带版本的列表时无需重写或重试。
            return source.length === data.length &&
              data.every((row, i) => sameLabel(row, source[i]))
              ? source
              : null
          },
          valid,
        )
        if (!valid() || !online.value) return
        if (applied) {
          ready.value = true
          return
        }
      }
    } catch {
      // A failed request is not an empty list. Keep the last verified choices.
    } finally {
      if (valid()) loading.value = false
    }
  }

  async function mutate(action, row, name) {
    const s = session
    if (!current(s) || !writable.value) return false
    if (row && !custom.value.some((x) => sameLabel(x, row))) {
      toast('此错因已变更，请核对最新名称。')
      return false
    }
    saving.value = true
    const before = s.revision
    try {
      let change
      if (action === 'create') {
        const [added] = snapshot([await errorTypeApi.create(name)])
        change = (rows, _, removed) => {
          const existing = rows.find((x) => x.id === added.id)
          if (existing) return sameLabel(existing, added) ? rows : null
          if (removedSince(removed, added.id, before)) return null
          return [...rows, added].sort((a, b) => a.id - b.id)
        }
      } else if (action === 'rename') {
        const [renamed] = snapshot([await errorTypeApi.rename(row.id, name, row.version)])
        change = (rows, _, removed) => {
          if (removedSince(removed, row.id, before)) return null
          const existing = rows.find((x) => x.id === row.id)
          if (!existing || (!sameLabel(existing, row) && !sameLabel(existing, renamed))) return null
          return rows.map((x) => (x.id === row.id ? renamed : x))
        }
      } else if (action === 'remove') {
        await errorTypeApi.remove(row.id, row.version)
        change = (rows, _, removed) => {
          if (removedSince(removed, row.id, before)) return null
          if (rows.some((x) => x.id === row.id && !sameLabel(x, row))) return null
          return rows.filter((x) => x.id !== row.id)
        }
      } else return false
      if (!current(s)) return false
      const applied = await publish(s, change, () => current(s))
      // Conflicting replies for the same ID cannot be ordered locally.
      if (current(s) && !applied) {
        ready.value = false
        toast('错因已变更，请核对最新列表。')
        return false
      }
      return current(s)
    } catch (error) {
      if (current(s)) {
        toast(error.message || '未能确认修改结果，请刷新后核对')
        // A missing receipt is ambiguous. Re-read before allowing another write.
        if (!error.status || error.status === 404 || error.status === 409 || error.status >= 500)
          ready.value = false
      }
      return false
    } finally {
      if (current(s)) {
        saving.value = false
        if (!ready.value && online.value) void refresh()
      }
    }
  }

  function reset() {
    ++sequence
    session?.subscription.unsubscribe()
    session = null
    custom.value = []
    ready.value = loading.value = saving.value = cacheFailed.value = false
    resetDraft?.()
    const id = auth.user?.id
    if (!active || !id || auth.activatingAccount || activeAccountId() !== id) return
    session = {
      id,
      generation: auth.sessionGeneration,
      scope: localAccountScope(),
      revision: 0,
      removed: [],
    }
    const s = session
    s.subscription = liveQuery(() => s.scope.db.kv.get(key)).subscribe({
      next(entry) {
        if (!current(s)) return
        try {
          const cached = read(s, entry)
          if (cached?.revision > s.revision) display(s, cached)
        } catch {
          cacheFailed.value = true
        }
      },
      error() {
        if (current(s)) cacheFailed.value = true
      },
    })
    void refresh()
  }
  function network() {
    online.value = navigator.onLine !== false
    if (!online.value) ready.value = false
    void refresh()
  }
  watch([() => auth.user?.id, () => auth.sessionGeneration, () => auth.activatingAccount], reset, {
    flush: 'sync',
  })
  onMounted(() => {
    active = true
    window.addEventListener('online', network)
    window.addEventListener('offline', network)
    reset()
  })
  onBeforeUnmount(() => {
    active = false
    window.removeEventListener('online', network)
    window.removeEventListener('offline', network)
    reset()
  })
  return { custom, online, notice, loading, saving, ready, writable, refresh, mutate }
}
