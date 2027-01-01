import { computed, ref } from 'vue'

// Separate pending work from the recent history sample. A refresh supersedes
// in-flight pages, e.g. when the administrator has just reviewed an item.
export function useReviewQueue({ read, history, status, key, toast }) {
  const pending = ref([])
  const recent = ref([])
  const total = ref(null)
  const cursor = ref(null)
  const loadingMore = ref(false)
  const rows = computed(() => [...pending.value, ...recent.value])
  let generation = 0

  async function refresh() {
    const current = ++generation
    loadingMore.value = true
    try {
      const page = await read({ paged: true, status })
      if (current !== generation) return
      if (Array.isArray(page)) {
        // Older servers only return a capped list. Never treat it as a count.
        cursor.value = null
        total.value = null
        pending.value = []
        recent.value = history ? page : page.filter((item) => item.status === status)
        return
      }
      const past = history ? await history() : []
      if (current !== generation) return
      const resolved = new Set(
        past.filter((item) => item.status !== status).map((item) => item[key]),
      )
      if (page.items.some((item) => resolved.has(item[key]))) {
        throw new Error('审核状态已变化，请刷新列表')
      }
      recent.value = past.filter((item) => item.status !== status)
      pending.value = page.items
      total.value = page.total
      cursor.value = page.next_after ? { after: page.next_after, through: page.through } : null
    } finally {
      if (current === generation) loadingMore.value = false
    }
  }

  async function more() {
    if (loadingMore.value || !cursor.value) return
    const current = generation
    loadingMore.value = true
    try {
      const page = await read({ paged: true, status, ...cursor.value })
      if (current !== generation) return
      if (page.total !== total.value) {
        try {
          await refresh()
          if (generation === current + 1) toast('待审队列已变动，已刷新列表')
        } catch {
          if (generation === current + 1) toast('待审队列已变动，刷新失败，请重试')
        }
        return
      }
      const seen = new Set(pending.value.map((item) => item[key]))
      pending.value.push(...page.items.filter((item) => !seen.has(item[key])))
      cursor.value = page.next_after ? { after: page.next_after, through: page.through } : null
    } catch (e) {
      if (current === generation) toast(e.message || '加载失败，请重试')
    } finally {
      if (current === generation) loadingMore.value = false
    }
  }
  return { rows, total, cursor, refresh, more, loadingMore }
}
