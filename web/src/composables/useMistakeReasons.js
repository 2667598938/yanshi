import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { errorTypeApi } from '../api'
import { activeAccountId, localAccountScope } from '../db'
import { useAuthStore } from '../stores/auth'
import { useToast } from './useToast'

// This catalogue belongs to one account and is never a learning-sync record.
// Old mistakes keep their own label even when this catalogue changes.
const key = 'mistake:reasons:v1'

function snapshot(rows) {
  if (!Array.isArray(rows)) throw new Error('错误类型列表不可用')
  return rows.map(({ id, name }) => {
    if (!Number.isSafeInteger(id) || id <= 0 || typeof name !== 'string' || !name.trim())
      throw new Error('错误类型数据无效')
    return { id, name }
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

  async function publish(s, rows) {
    const data = snapshot(rows)
    try {
      await s.scope.db.kv.put({ key, owner: s.id, value: data })
      if (current(s)) cacheFailed.value = false
    } catch {
      if (current(s)) cacheFailed.value = true
    }
    if (current(s)) custom.value = data
  }

  async function refresh() {
    const s = session
    if (!current(s) || saving.value) return
    const ticket = ++sequence
    const valid = () => ticket === sequence && current(s)
    loading.value = true
    ready.value = false
    try {
      if (!s.hydrated) {
        try {
          const cached = await s.scope.db.kv.get(key)
          if (!valid()) return
          if (cached?.owner === s.id) custom.value = snapshot(cached.value)
          s.hydrated = true
        } catch {
          // Browser storage may be unavailable. Still try the authenticated API.
        }
      }
      if (!valid() || !online.value) return
      const { custom: rows } = await errorTypeApi.list()
      if (!valid()) return
      await publish(s, rows)
      if (valid()) ready.value = online.value
    } catch {
      // A failed request is not an empty list. Keep the last verified choices.
    } finally {
      if (valid()) loading.value = false
    }
  }

  async function mutate(action, row, name) {
    const s = session
    if (!current(s) || !writable.value) return false
    if (row && !custom.value.some((x) => x.id === row.id && x.name === row.name)) return false
    saving.value = true
    try {
      let rows
      if (action === 'create') {
        const added = await errorTypeApi.create(name)
        rows = [...custom.value, added]
      } else if (action === 'rename') {
        const renamed = await errorTypeApi.rename(row.id, name)
        rows = custom.value.map((x) => (x.id === row.id ? renamed : x))
      } else if (action === 'remove') {
        await errorTypeApi.remove(row.id)
        rows = custom.value.filter((x) => x.id !== row.id)
      } else return false
      if (!current(s)) return false
      await publish(s, rows)
      return current(s)
    } catch (error) {
      if (current(s)) {
        toast(error.message || '未能确认修改结果，请刷新后核对')
        // A missing receipt is ambiguous. Re-read before allowing another write.
        if (!error.status || error.status === 404 || error.status >= 500) ready.value = false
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
      hydrated: false,
    }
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
