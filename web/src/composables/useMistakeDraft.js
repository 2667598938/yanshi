import { onBeforeUnmount, onMounted, reactive, watch } from 'vue'
import { activeAccountId, uid } from '../db'
import { checkDraft, draftPrefix, MistakeDraftConflict } from '../utils/mistakeDraft'
import { toPlain } from '../utils/plain'
import { askConfirm } from './useConfirm'

export function useMistakeDraft(fields, { scope, auth, manual, saving }) {
  const owner = auth.user?.id
  const generation = auth.sessionGeneration
  const current = () =>
    owner &&
    owner === activeAccountId() &&
    auth.user?.id === owner &&
    generation === auth.sessionGeneration &&
    !auth.activatingAccount &&
    scope.isCurrent()
  const state = reactive({ choices: [], message: '', active: false, busy: false, conflict: false })
  const form = reactive(fields)
  const table = scope.db.kv
  const controller = new AbortController()
  let initial
  let handle
  let timer
  let pending
  let applying = false
  let closed = false
  const valid = () => !closed && current()

  async function list() {
    try {
      // Reading keys avoids decoding every image just to offer a resume action.
      const keys = await table.where('key').startsWith(draftPrefix).reverse().primaryKeys()
      if (!valid() || state.active) return
      state.choices = keys.map((key) => ({
        key,
        date: new Date(Number(key.slice(draftPrefix.length).split('-')[0])).toLocaleString('zh-CN'),
      }))
    } catch {
      if (valid()) state.message = '暂时无法读取本机草稿，可以继续填写。'
    }
  }

  function apply(value) {
    applying = true
    for (const key of Object.keys(fields)) form[key] = value[key]
    applying = false
  }

  function restorable(row) {
    if (row?.owner !== owner || !Number.isSafeInteger(row.revision) || row.revision < 1)
      return false
    const value = row.value
    if (!value) return false
    // Manual drafts contain processed local blobs, never remote image URLs or keys.
    return Object.keys(fields).every((key) => {
      const item = value[key]
      if (key === 'tags')
        return Array.isArray(item) && item.length <= 8 && item.every((t) => typeof t === 'string')
      if (key === 'images' || key === 'answerImages')
        return (
          Array.isArray(item) &&
          item.length <= 9 &&
          item.every((img) => img instanceof Blob && img.type === 'image/jpeg')
        )
      return typeof item === 'string'
    })
  }

  async function restore(key) {
    if (!valid() || state.active || state.busy || saving.value) return
    state.busy = true
    try {
      const row = await table.get(key)
      if (!valid() || state.active || saving.value) return
      if (!restorable(row)) {
        state.message = '该草稿已不可用，请选择其他草稿。'
        state.choices = state.choices.filter((entry) => entry.key !== key)
        return
      }
      handle = { key, revision: row.revision, owner }
      apply(row.value)
      state.active = true
      state.message = '已恢复本机草稿。收录后才会同步。'
    } catch {
      if (valid()) state.message = '读取失败，请重试。'
    } finally {
      state.busy = false
    }
  }

  function failure(error) {
    state.conflict = error instanceof MistakeDraftConflict
    state.message = state.conflict ? error.message : '草稿未能存到本机，请先保留内容或直接收录。'
  }

  function flush() {
    clearTimeout(timer)
    if (!timer || !valid() || state.conflict) return
    timer = null
    const value = toPlain({ ...form })
    const ticket = handle
    // Dexie serializes transactions touching the same table. Read the revision
    // only after acquiring the write lock, even for back-to-back pagehide events.
    const operation = scope.db
      .transaction('rw', table, async () => {
        if (!current()) return
        await checkDraft(table, ticket)
        scope.assertCurrent()
        const revision = ticket.revision + 1
        await table.put({ ...ticket, revision, value })
        scope.assertCurrent()
        return revision
      })
      .then((revision) => {
        if (!revision) return
        ticket.revision = revision
        if (valid() && !timer && pending === operation)
          state.message = '草稿已存到本机，收录后才会同步。'
      })
      .catch((error) => {
        if (pending === operation) failure(error)
      })
    pending = operation
  }

  function changed() {
    if (applying || !valid() || state.conflict) return
    if (!handle) handle = { key: draftPrefix + Date.now() + '-' + uid(), owner, revision: 0 }
    state.active = true
    state.message = '正在保存本机草稿…'
    clearTimeout(timer)
    timer = setTimeout(flush, 300)
  }

  async function prepare() {
    if (!handle) return
    flush()
    await pending
    if (state.conflict) throw new MistakeDraftConflict()
    // A quota failure must not prevent a direct save into the mistakes table.
    if (handle.revision > 0) return { ...handle }
  }

  async function discard() {
    if (!valid() || !handle || state.busy || saving.value) return
    state.busy = true
    try {
      const approved = await askConfirm('丢弃这份本机草稿和其中的图片？此操作无法撤销。', {
        confirmLabel: '丢弃',
        danger: true,
        signal: controller.signal,
      })
      if (!approved || !valid()) return
      clearTimeout(timer)
      timer = null
      await pending
      if (!valid()) return
      await scope.db.transaction('rw', table, async () => {
        await checkDraft(table, handle)
        scope.assertCurrent()
        await table.delete(handle.key)
      })
      if (!valid()) return
      handle = null
      apply(toPlain(initial))
      state.active = false
      state.choices = []
      state.message = '已丢弃本机草稿。'
      await list()
    } catch (error) {
      if (error instanceof MistakeDraftConflict) failure(error)
      else state.message = '未能丢弃本机草稿，请重试。'
    } finally {
      state.busy = false
    }
  }

  function hidden() {
    if (document.visibilityState === 'hidden') flush()
  }
  function stop() {
    closed = true
    clearTimeout(timer)
    controller.abort()
    window.removeEventListener('pagehide', flush)
    document.removeEventListener('visibilitychange', hidden)
  }

  onMounted(() => {
    if (!manual() || !current()) return
    initial = toPlain({ ...form })
    watch(form, changed, { flush: 'sync' })
    watch(
      [() => auth.user?.id, () => auth.sessionGeneration, () => auth.activatingAccount],
      () => {
        if (!current()) stop()
      },
      { flush: 'sync' },
    )
    window.addEventListener('pagehide', flush)
    document.addEventListener('visibilitychange', hidden)
    void list()
  })
  onBeforeUnmount(() => {
    flush()
    stop()
  })
  return { state, restore, discard, prepare, failure, stop }
}
