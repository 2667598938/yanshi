import { onBeforeUnmount, ref, watch } from 'vue'
import { http } from '../api/http'
import { activeAccountId, localAccountScope } from '../db'
import { useAuthStore } from '../stores/auth'

const endpoint = '/v3/paper-scores'
const pageSize = 200

export function usePaperHistory(resetDraft) {
  const auth = useAuthStore()
  const records = ref([])
  const historyStatus = ref('loading')
  const busy = ref(false)
  const error = ref('')
  let session

  function current(source) {
    return (
      source &&
      source === session &&
      source.owner === (auth.user?.id ?? null) &&
      source.generation === auth.sessionGeneration &&
      !auth.activatingAccount &&
      source.owner === activeAccountId() &&
      source.scope.isCurrent()
    )
  }

  async function load() {
    if (auth.activatingAccount) return
    const source = {
      owner: auth.user?.id ?? null,
      generation: auth.sessionGeneration,
      scope: localAccountScope(),
    }
    session = source
    historyStatus.value = 'loading'
    const history = []
    let afterId = 0
    try {
      while (current(source)) {
        const page = await http.get(endpoint, { query: { after_id: afterId, limit: pageSize } })
        if (!current(source)) break
        // Old servers can ignore the cursor. Never publish partial or repeated pages.
        if (!Array.isArray(page) || page.length > pageSize) throw new Error('分页响应无效')
        for (const row of page) {
          if (!Number.isSafeInteger(row.id) || row.id <= afterId) throw new Error('分页顺序无效')
          afterId = row.id
        }
        history.push(...page)
        if (page.length < pageSize) {
          records.value = history
          historyStatus.value = 'ready'
          return
        }
      }
    } catch {
      // The retry starts from the beginning and keeps this account's draft.
    }
    if (source === session) historyStatus.value = 'failed'
  }

  watch(
    [() => auth.user?.id, () => auth.sessionGeneration, () => auth.activatingAccount],
    (_, previous) => {
      session = null
      records.value = []
      historyStatus.value = 'loading'
      error.value = ''
      busy.value = false
      if (previous.length) resetDraft()
      if (!previous.length || auth.user) load()
    },
    { immediate: true },
  )
  onBeforeUnmount(() => {
    session = null
  })

  async function change(request, apply) {
    const source = session
    if (busy.value || historyStatus.value !== 'ready' || !current(source)) return false
    busy.value = true
    error.value = ''
    try {
      const result = await request()
      if (!current(source)) return false
      apply(result)
      return true
    } catch (e) {
      if (current(source)) error.value = e.message || '操作失败，请重试'
      return false
    } finally {
      if (session === source) busy.value = false
    }
  }

  function addScore(body) {
    return change(
      () => http.post(endpoint, body),
      (row) => records.value.push(row),
    )
  }
  function deleteScore(id) {
    return change(
      () => http.del(`${endpoint}/${id}`),
      () => {
        records.value = records.value.filter((row) => row.id !== id)
      },
    )
  }

  return { records, historyStatus, busy, error, load, addScore, deleteScore }
}
