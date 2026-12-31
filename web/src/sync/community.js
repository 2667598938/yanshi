// 社区离线队列与账号内镜像。网络请求之外的本地状态变更均在同一事务内完成。
import { syncSession } from './session'
import { reactive } from 'vue'
import { db, uid, activeAccountId, localAccountScope } from '../db'
import { postApi, resourceApi } from '../api'

export const SYNCED_EVENT = 'yanshi:community-synced'
export const communityState = reactive({ accountId: null, issues: [] })
const plain = (value) => JSON.parse(JSON.stringify(value))
const emit = () => {
  if (typeof window !== 'undefined') window.dispatchEvent(new Event(SYNCED_EVENT))
}

export async function queuePost(content) {
  const row = { id: uid('p-'), content: content.trim(), createdAt: Date.now() }
  await db.transaction('rw', db.localPosts, db.outbox, async () => {
    await db.localPosts.add(row)
    await db.outbox.add({
      recordId: row.id,
      type: 'post',
      version: uid(),
      record: { client_id: row.id, content: row.content },
      createdAt: row.createdAt,
    })
  })
  return row
}

export async function queuePostEdit(post, content) {
  post = plain(post)
  const key = `post-${post.id}`
  await db.transaction('rw', db.kv, db.outbox, async () => {
    const existing = await db.outbox.where('recordId').equals(key).first()
    const value = {
      recordId: key,
      type: 'postEdit',
      version: uid(),
      expectedRevision: existing?.expectedRevision ?? post.revision,
      record: { id: post.id, content: content.trim() },
      createdAt: Date.now(),
    }
    if (existing) await db.outbox.update(existing.id, value)
    else await db.outbox.add(value)
    const cache = await db.kv.get('postMirror')
    const rows = cache?.value || []
    await db.kv.put({
      key: 'postMirror',
      value: [
        ...rows.filter((p) => p.id !== post.id),
        { ...post, content: value.record.content, pending: true },
      ],
    })
  })
}

export async function queuePostDelete(post) {
  post = plain(post)
  const key = `post-${post.id}`
  await db.transaction('rw', db.kv, db.outbox, async () => {
    const existing = await db.outbox.where('recordId').equals(key).first()
    const value = {
      recordId: key,
      type: 'postDelete',
      version: uid(),
      expectedRevision: existing?.expectedRevision ?? post.revision,
      record: { id: post.id, content: post.content },
      createdAt: Date.now(),
    }
    if (existing) await db.outbox.update(existing.id, value)
    else await db.outbox.add(value)
    const cache = await db.kv.get('postMirror')
    await db.kv.put({
      key: 'postMirror',
      value: (cache?.value || []).map((p) =>
        p.id === post.id ? { ...p, deleted_at: new Date().toISOString(), pending: true } : p,
      ),
    })
  })
}

export async function queueFavorite(resourceId, favorited, resource = null) {
  if (resource) resource = plain(resource)
  const key = `fav-${resourceId}`
  await db.transaction('rw', db.localFavs, db.outbox, async () => {
    const old = await db.localFavs.get(resourceId)
    const existing = await db.outbox.where('recordId').equals(key).first()
    const revision = existing?.expectedRevision ?? old?.revision ?? resource?.favorite_revision ?? 0
    await db.localFavs.put({
      ...old,
      resourceId,
      favorited,
      revision,
      resource: resource || old?.resource,
      updatedAt: Date.now(),
    })
    const row = {
      recordId: key,
      type: 'favorite',
      version: uid(),
      expectedRevision: revision,
      record: { resourceId, favorited },
      createdAt: Date.now(),
    }
    if (existing) await db.outbox.update(existing.id, row)
    else await db.outbox.add(row)
  })
}

export const pendingPosts = () => db.localPosts.orderBy('createdAt').reverse().toArray()
export const pendingFavorites = () => db.localFavs.toArray()
export async function cachedPost(id) {
  const mirror = await db.kv.get('postMirror')
  return mirror?.value?.find((post) => post.id === id)
}

async function updateMirroredPost(db, id, changes) {
  const mirror = await db.kv.get('postMirror')
  if (!mirror) return
  const post = mirror.value.find((row) => row.id === id)
  if (!post || (changes.revision != null && changes.revision < post.revision)) return
  Object.assign(post, changes)
  await db.kv.put(mirror)
}

export async function cachedPosts() {
  return ((await db.kv.get('postMirror'))?.value || [])
    .filter((p) => !p.deleted_at)
    .sort((a, b) => b.id - a.id)
}
export async function favoriteRows() {
  return (await db.localFavs.toArray())
    .filter((s) => s.favorited && s.resource)
    .map((s) => ({ ...s.resource, favorited: true, favorite_revision: s.revision }))
}

async function allPages(fetch, scope) {
  const rows = []
  let after = 0
  for (;;) {
    scope.assertCurrent()
    const data = await fetch(after)
    rows.push(...data.items)
    if (data.next == null) return rows
    if (data.next <= after) throw new Error('镜像游标未前进')
    after = data.next
  }
}

export async function pullCommunityMirrors(scope = syncSession()) {
  scope.assertCurrent()
  const { db } = scope
  const [posts, favorites] = await Promise.all([
    allPages(postApi.mirror, scope),
    allPages(resourceApi.favoriteMirror, scope),
  ])
  if (!scope.isCurrent()) return
  await db.transaction('rw', db.kv, db.localFavs, db.outbox, async () => {
    const pending = await db.outbox.toArray()
    const edits = new Map(
      pending
        .filter((p) => ['postEdit', 'postDelete'].includes(p.type))
        .map((p) => [p.record.id, p]),
    )
    // 帖子和收藏的全量镜像包含删除记录，较早发出的请求可能最后才到。
    const mirror = await db.kv.get('postMirror')
    const current = new Map((mirror?.value || []).map((p) => [p.id, p]))
    const value = posts.map((incoming) => {
      const saved = current.get(incoming.id)
      const post = saved?.revision > incoming.revision ? saved : incoming
      const edit = edits.get(post.id)
      if (!edit) return post
      return {
        ...post,
        content: edit.record.content,
        pending: true,
        deleted_at: edit.type === 'postDelete' ? new Date().toISOString() : post.deleted_at,
      }
    })
    await db.kv.put({ key: 'postMirror', value })
    const held = new Set(
      pending.filter((p) => p.type === 'favorite').map((p) => p.record.resourceId),
    )
    const remaining = new Map(favorites.map((row) => [row.resourceId, row]))
    for (const row of await db.localFavs.toArray()) {
      if (held.has(row.resourceId)) continue
      const incoming = remaining.get(row.resourceId)
      if (!incoming) await db.localFavs.delete(row.resourceId)
      else if (row.revision > incoming.revision) remaining.delete(row.resourceId)
    }
    for (const row of remaining.values()) if (!held.has(row.resourceId)) await db.localFavs.put(row)
    scope.assertCurrent()
  })
}

async function refreshIssues() {
  const scope = localAccountScope()
  const items = await scope.db.outbox.toArray()
  if (!scope.isCurrent()) return
  communityState.issues = items.filter(
    (p) => p.error && ['post', 'postEdit', 'postDelete', 'favorite'].includes(p.type),
  )
  communityState.accountId = activeAccountId()
}

export function isDeletedEdit(item) {
  return item.type === 'postEdit' && (item.errorStatus === 404 || !!item.cloud?.deleted_at)
}

export async function resolveCommunityIssue(id, choice, content, version) {
  const scope = localAccountScope()
  const { db } = scope
  const resolved = await db.transaction(
    'rw',
    db.outbox,
    db.localPosts,
    db.localFavs,
    db.kv,
    async () => {
      const item = await db.outbox.get(id)
      scope.assertCurrent()
      // 只处理用户看到的版本，避免旧窗口移除新修改或重复另存。
      if (!item?.error || item.version !== version) return false
      const deleted = isDeletedEdit(item)
      const text = (content ?? item.record.content)?.trim()
      if (choice === 'local' && ['post', 'postEdit'].includes(item.type) && !text)
        throw new Error('请先填写帖子内容')
      if (choice === 'local' && !deleted) {
        await db.outbox.update(id, {
          error: '',
          errorStatus: null,
          cloud: null,
          record: content != null ? { ...item.record, content: text } : item.record,
          expectedRevision: item.cloud?.revision ?? item.expectedRevision,
          version: uid(),
        })
        if (item.type === 'post') await db.localPosts.update(item.recordId, { content: text })
        if (item.type === 'postEdit')
          await updateMirroredPost(db, item.record.id, { content: text, pending: true })
      } else {
        // 嵌套的 queuePost 共用当前事务。原冲突未清除时，新帖也不能提交。
        if (choice === 'local' && deleted) await queuePost(text)
        await db.outbox.delete(id)
        if (item.type === 'post') await db.localPosts.delete(item.recordId)
        if (item.type === 'favorite' && item.cloud)
          await db.localFavs.put({
            ...item.cloud,
            resourceId: item.record.resourceId,
            resource: (await db.localFavs.get(item.record.resourceId))?.resource,
          })
        if (['postEdit', 'postDelete'].includes(item.type))
          await updateMirroredPost(db, item.record.id, {
            ...item.cloud,
            ...(deleted
              ? { content: '', deleted_at: item.cloud?.deleted_at || new Date().toISOString() }
              : {}),
            pending: false,
          })
      }
      scope.assertCurrent()
      return true
    },
  )
  scope.assertCurrent()
  await refreshIssues()
  emit()
  return resolved
}

export async function flushCommunity(scope = syncSession()) {
  scope.assertCurrent()
  const { db } = scope
  let changed = false
  const items = (await db.outbox.toArray()).filter((p) =>
    ['post', 'postEdit', 'postDelete', 'favorite'].includes(p.type),
  )
  for (const item of items) {
    scope.assertCurrent()
    if (item.error) continue
    try {
      let response
      if (item.type === 'post')
        response = await postApi.create(item.record.content, item.record.client_id)
      else if (item.type === 'postEdit')
        response = await postApi.update(item.record.id, item.record.content, item.expectedRevision)
      else if (item.type === 'postDelete') {
        await postApi.remove(item.record.id, '', item.expectedRevision)
        response = { revision: item.expectedRevision + 1 }
      } else
        response = await resourceApi.setFavorite(
          item.record.resourceId,
          item.record.favorited,
          item.expectedRevision,
        )
      await db.transaction('rw', db.outbox, db.localPosts, db.localFavs, db.kv, async () => {
        scope.assertCurrent()
        const current = await db.outbox.get(item.id)
        scope.assertCurrent()
        if (!current) return
        if (current.version !== item.version) {
          if (
            !current.error &&
            current.expectedRevision === item.expectedRevision &&
            response.revision > current.expectedRevision
          )
            await db.outbox.update(item.id, { expectedRevision: response.revision })
          scope.assertCurrent()
          return // 请求过程中发生了新修改；只推进基线，不删除新队列。
        }
        await db.outbox.delete(item.id)
        if (item.type === 'post') await db.localPosts.delete(item.recordId)
        if (item.type === 'postEdit' || item.type === 'postDelete')
          await updateMirroredPost(db, item.record.id, { ...response, pending: false })
        if (item.type === 'favorite') {
          const local = await db.localFavs.get(item.record.resourceId)
          await db.localFavs.put({ ...local, ...response, resourceId: item.record.resourceId })
        }
        scope.assertCurrent()
      })
      changed = true
    } catch (e) {
      scope.assertCurrent()
      if (!e.status) break
      if ([400, 404, 409, 422].includes(e.status)) {
        // 保留原文与队列，由用户明确选择；不因校验或删除目标而悄悄丢稿。
        let cloud = e.data?.current || null
        if (!cloud && e.status === 409) {
          try {
            if (item.type === 'favorite') {
              const remote = await resourceApi.get(item.record.resourceId)
              cloud = {
                resourceId: remote.id,
                favorited: remote.favorited,
                revision: remote.favorite_revision,
              }
            } else if (item.type === 'postEdit') cloud = await postApi.get(item.record.id)
          } catch {
            /* 下次重试仍保留本机内容 */
          }
        }
        await db.transaction('rw', db.outbox, async () => {
          scope.assertCurrent()
          const current = await db.outbox.get(item.id)
          if (!current || current.version !== item.version || current.error) return
          await db.outbox.update(item.id, {
            error: e.message || '同步失败',
            errorStatus: e.status,
            cloud,
          })
          scope.assertCurrent()
        })
      }
    }
  }
  scope.assertCurrent()
  try {
    await pullCommunityMirrors(scope)
  } catch {
    /* 离线保留上次完整镜像，学习同步可继续 */
  }
  scope.assertCurrent()
  await refreshIssues()
  if (changed) emit()
  return changed
}
