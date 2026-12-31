import { useAuthStore } from '../src/stores/auth'
import { beforeEach, afterEach, it, expect, vi } from 'vitest'
import { reactive } from 'vue'
import { db, activateAccount } from '../src/db'
import { postApi, resourceApi } from '../src/api'
import {
  queuePost,
  queueFavorite,
  queuePostEdit,
  flushCommunity,
  favoriteRows,
  cachedPosts,
  pullCommunityMirrors,
  resolveCommunityIssue,
} from '../src/sync/community'
vi.mock('../src/api', () => ({
  postApi: { create: vi.fn(), update: vi.fn(), mirror: vi.fn() },
  resourceApi: { setFavorite: vi.fn(), favoriteMirror: vi.fn() },
}))
beforeEach(async () => {
  await activateAccount(31)
  useAuthStore().$patch({ user: { id: 31 }, accessToken: 'synthetic' })
  postApi.mirror.mockResolvedValue({ items: [], next: null })
  resourceApi.favoriteMirror.mockResolvedValue({ items: [], next: null })
})
afterEach(async () => {
  await db.delete()
  vi.clearAllMocks()
})

it('收藏响应晚到时保留新操作，并推进其云端版本', async () => {
  const resource = reactive({ id: 8, title: 'book', owner: { id: 1 }, favorite_revision: 2 })
  await queueFavorite(8, true, resource)
  let finish
  resourceApi.setFavorite.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        finish = resolve
      }),
  )
  const running = flushCommunity()
  await vi.waitFor(() => expect(finish).toBeTypeOf('function'))
  await queueFavorite(8, false, resource)
  finish({ favorited: true, revision: 3 })
  await running
  const pending = await db.outbox.toArray()
  expect(pending).toHaveLength(1)
  expect(pending[0].record.favorited).toBe(false)
  expect(pending[0].expectedRevision).toBe(3)
})

it('镜像保留离线编辑，收藏全量拉取覆盖已取消项；支持新设备恢复', async () => {
  const post = { id: 3, content: 'cloud', revision: 1 }
  await queuePostEdit(reactive(post), 'local edit')
  postApi.update.mockRejectedValue({ status: 503 })
  postApi.mirror.mockResolvedValue({ items: [post], next: null })
  await db.localFavs.put({ resourceId: 9, favorited: true, resource: { id: 9 } })
  resourceApi.favoriteMirror.mockResolvedValue({
    items: [{ resourceId: 7, favorited: true, revision: 4, resource: { id: 7 } }],
    next: null,
  })
  await flushCommunity()
  expect((await cachedPosts())[0].content).toBe('local edit')
  expect((await favoriteRows()).map((r) => r.id)).toEqual([7])
})

it('校验失败不丢稿，用户修改后可以重新提交', async () => {
  const row = await queuePost('draft')
  postApi.create.mockRejectedValueOnce({ status: 400, message: 'invalid' })
  await flushCommunity()
  expect((await db.localPosts.get(row.id)).content).toBe('draft')
  const issue = (await db.outbox.toArray())[0]
  await resolveCommunityIssue(issue.id, 'local', 'corrected draft', issue.version)
  postApi.create.mockResolvedValueOnce({ id: 11, revision: 1 })
  await flushCommunity()
  expect(postApi.create).toHaveBeenLastCalledWith('corrected draft', row.id)
  expect(await db.localPosts.count()).toBe(0)
})

async function postConflict(status = 404) {
  const original = { id: 44, revision: 1, content: '原帖', mine: true }
  const cloud = { ...original, revision: 2, content: '云端修改' }
  await queuePostEdit(original, '离线修改')
  postApi.update.mockRejectedValueOnce({
    status,
    message: '有冲突',
    data: status === 409 ? { current: cloud } : null,
  })
  // 详情已返回冲突，但这轮全量回拉失败。
  postApi.mirror.mockRejectedValueOnce(new Error('offline'))
  await flushCommunity()
  const issue = await db.outbox.toCollection().first()
  expect(issue.errorStatus).toBe(status)
  return { issue, original, cloud }
}

it('云端已删后两个窗口同时另存，只建一条新帖，原帖不会留在离线列表', async () => {
  const { issue } = await postConflict()
  await Promise.all(
    ['第一份', '第二份'].map((text) =>
      resolveCommunityIssue(issue.id, 'local', text, issue.version),
    ),
  )
  expect(await db.localPosts.count()).toBe(1)
  const [row] = await db.localPosts.toArray()
  const [command] = await db.outbox.toArray()
  expect(await db.outbox.count()).toBe(1)
  expect(command).toMatchObject({
    type: 'post',
    record: { client_id: row.id, content: row.content },
  })
  expect(await cachedPosts()).toEqual([])
})

it('另存后清除原冲突失败时，回滚新帖和队列，重试仍只发布一份', async () => {
  const { issue } = await postConflict()
  vi.spyOn(db.outbox, 'delete').mockRejectedValueOnce(new Error('写入失败'))
  await expect(resolveCommunityIssue(issue.id, 'local', '新帖', issue.version)).rejects.toThrow(
    '写入失败',
  )
  expect(await db.localPosts.count()).toBe(0)
  expect(await db.outbox.toArray()).toEqual([issue])
  await resolveCommunityIssue(issue.id, 'local', '新帖', issue.version)
  expect(await db.localPosts.count()).toBe(1)
})

it('旧窗口选择云端不能清除另一窗口已经修正的本地帖子', async () => {
  const { issue, original } = await postConflict(409)
  await resolveCommunityIssue(issue.id, 'local', '校正后', issue.version)
  await resolveCommunityIssue(issue.id, 'cloud', undefined, issue.version)
  expect(await db.outbox.get(issue.id)).toMatchObject({
    type: 'postEdit',
    expectedRevision: 2,
    record: { id: original.id, content: '校正后' },
  })
  expect((await cachedPosts())[0]).toMatchObject({ content: '校正后', pending: true })
})

it('云端删帖与本机编辑并发时，409 删除标记与 404 一样允许保留为新帖', async () => {
  const original = { id: 64, content: '原帖', revision: 1 }
  await queuePostEdit(original, '未发布的修改')
  postApi.update.mockRejectedValueOnce({
    status: 409,
    data: { current: { ...original, deleted_at: '2026-12-29', revision: 2, content: '' } },
  })
  await flushCommunity()
  const [issue] = await db.outbox.toArray()
  await resolveCommunityIssue(issue.id, 'local', '保留的文字', issue.version)
  expect((await db.outbox.toArray()).map((x) => x.type)).toEqual(['post'])
  expect((await db.localPosts.toArray())[0].content).toBe('保留的文字')
})

it('旧窗口迟到的列表不能恢复已删除的帖子或已取消的收藏', async () => {
  const post = { id: 18, content: '曾经发布', revision: 2, deleted_at: null }
  const favorite = { resourceId: 8, resource: { id: 8 }, favorited: true, revision: 4 }
  let finish
  postApi.mirror.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        finish = resolve
      }),
  )
  resourceApi.favoriteMirror.mockResolvedValueOnce({ items: [favorite] })
  const stale = pullCommunityMirrors()
  await vi.waitFor(() => expect(finish).toBeTypeOf('function'))
  postApi.mirror.mockResolvedValueOnce({
    items: [{ ...post, content: '', deleted_at: '2026-12-29', revision: 3 }],
  })
  resourceApi.favoriteMirror.mockResolvedValueOnce({
    items: [{ ...favorite, favorited: false, revision: 5 }],
  })
  await pullCommunityMirrors()
  finish({ items: [post] })
  await stale
  expect(await cachedPosts()).toEqual([])
  expect(await favoriteRows()).toEqual([])
})

it('离线修改成功后整页回拉失败，详情仍以服务端回执为准', async () => {
  const post = { id: 62, content: '原文', revision: 1 }
  await queuePostEdit(post, '新内容')
  postApi.update.mockResolvedValueOnce({ ...post, content: '新内容', revision: 2 })
  postApi.mirror.mockRejectedValueOnce(new Error('offline'))
  await flushCommunity()
  expect((await cachedPosts())[0]).toMatchObject({ content: '新内容', revision: 2, pending: false })
  expect(await db.outbox.count()).toBe(0)
})

it('另存为空时保留原冲突和原文，不重复提交', async () => {
  const { issue } = await postConflict()
  await expect(resolveCommunityIssue(issue.id, 'local', '   ', issue.version)).rejects.toThrow(
    '请先填写帖子内容',
  )
  expect(await db.outbox.toArray()).toEqual([issue])
  expect(await db.localPosts.count()).toBe(0)
})

it('切换账号再回来时，旧会话中发出的列表请求不覆盖当前账号的本地版本', async () => {
  let finish
  postApi.mirror.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        finish = resolve
      }),
  )
  const previous = pullCommunityMirrors()
  await vi.waitFor(() => expect(finish).toBeTypeOf('function'))
  await activateAccount(9201)
  try {
    expect(await cachedPosts()).toEqual([])
  } finally {
    await db.delete()
    await activateAccount(31)
  }
  await db.kv.put({ key: 'postMirror', value: [{ id: 51, content: '新会话' }] })
  finish({ items: [{ id: 51, content: '旧会话' }] })
  await previous
  expect((await cachedPosts())[0].content).toBe('新会话')
})

it('旧窗口重复选择云端不能撤销已经确认的取消收藏操作', async () => {
  await queueFavorite(7, false, { id: 7, title: '资料' })
  resourceApi.setFavorite.mockRejectedValueOnce({
    status: 409,
    data: { current: { resourceId: 7, favorited: true, revision: 5 } },
  })
  await flushCommunity()
  const [issue] = await db.outbox.toArray()
  expect(await resolveCommunityIssue(issue.id, 'local', undefined, issue.version)).toBe(true)
  expect(await resolveCommunityIssue(issue.id, 'cloud', undefined, issue.version)).toBe(false)
  expect(await db.outbox.get(issue.id)).toMatchObject({
    expectedRevision: 5,
    record: { resourceId: 7, favorited: false },
  })
  expect(await favoriteRows()).toEqual([])
})

it('同号重登时旧社区回执不得删除队列或启动下一次镜像请求', async () => {
  await queueFavorite(5, true)
  const pending = await db.outbox.toArray()
  resourceApi.setFavorite.mockImplementationOnce(async () => {
    useAuthStore().sessionGeneration++
    return { favorited: true, revision: 1 }
  })
  await expect(flushCommunity()).rejects.toThrow('账号')
  expect(await db.outbox.toArray()).toEqual(pending)
  expect(postApi.mirror).not.toHaveBeenCalled()
})
