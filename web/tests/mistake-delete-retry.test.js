// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import ToastLayer from '../src/components/ToastLayer.vue'
import { toastState } from '../src/composables/useToast'
import { activateAccount, db } from '../src/db'
import { useMistakesStore } from '../src/stores/mistakes'
import { resetSyncRuntime, waitForSync } from '../src/sync/engine'
import MistakesView from '../src/views/MistakesView.vue'

let page

afterEach(async () => {
  page?.unmount()
  toastState.list.splice(0)
  resetSyncRuntime()
  await waitForSync()
  await db.delete()
  await activateAccount(null)
})

it('错题删除失败时保留详情与解析，原按钮重试后只更新一条删除待发', async () => {
  await activateAccount(747)
  const pinia = createPinia()
  setActivePinia(pinia)
  const store = useMistakesStore(pinia)
  const item = await store.add({ content: '分部积分例题', analysis: '先确定被积函数。' })
  await db.mistakes.update(item.id, { _rev: 3 })
  await db.outbox.where('recordId').equals(item.id).modify({ expectedRevision: 3 })
  const before = await db.mistakes.get(item.id)
  const pendingBefore = await db.outbox.toArray()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/mistakes', component: MistakesView }],
  })
  await router.push('/mistakes')
  const errorHandler = vi.fn()
  page = mount(
    { render: () => [h(RouterView), h(ToastLayer)] },
    {
      global: { plugins: [pinia, router], config: { errorHandler } },
    },
  )
  await page.get('.mk-card').trigger('click')
  await page.get('.mistake-detail-mask button[aria-expanded="false"]').trigger('click')
  expect(page.get('.dk-block').text()).toContain(item.analysis)
  const fail = () => {
    throw new Error('outbox update failed')
  }
  db.outbox.hook('updating', fail)
  try {
    await page.get('.mistake-detail-mask .ra-btn.danger').trigger('click')
    await vi.waitFor(() =>
      expect(page.get('.toast-layer').text()).toContain('错题删除失败，请重试'),
    )
    expect(errorHandler).not.toHaveBeenCalled()
    expect(page.find('.mistake-detail-mask').exists()).toBe(true)
    expect(page.get('.dk-block').text()).toContain(item.analysis)
    expect(page.get('.mk-card').text()).toContain(item.content)
    expect(await db.mistakes.get(item.id)).toEqual(before)
    expect(await db.outbox.toArray()).toEqual(pendingBefore)
  } finally {
    db.outbox.hook('updating').unsubscribe(fail)
  }
  await page.get('.mistake-detail-mask .ra-btn.danger').trigger('click')
  await vi.waitFor(() => expect(page.find('.mk-card').exists()).toBe(false))
  expect(page.find('.mistake-detail-mask').exists()).toBe(false)
  expect(page.get('.toast-layer').text()).toContain('已删除')
  expect(await db.mistakes.get(item.id)).toBeUndefined()
  const changes = await db.outbox.toArray()
  expect(changes).toHaveLength(1)
  expect(changes[0]).toMatchObject({
    id: pendingBefore[0].id,
    recordId: item.id,
    expectedRevision: 3,
    record: null,
  })
})

async function sharedDetail() {
  await activateAccount(747)
  const pinia = createPinia()
  const store = useMistakesStore(pinia)
  const row = await store.add({ content: '打开时的题目', analysis: '旧解析' })
  await store.update(row.id, { nextReviewAt: Date.now() - 1000 })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/mistakes', component: MistakesView }],
  })
  await router.push('/mistakes')
  page = mount(MistakesView, { global: { plugins: [pinia, router] } })
  await page.get('.mk-card').trigger('click')
  const other = useMistakesStore(createPinia())
  await other.load()
  return { row, store, other }
}

const deleteOpen = () => page.get('.mistake-detail-mask .ra-btn.danger').trigger('click')

it.each(['edit', 'review'])(
  '旧详情删除前，保留另一窗口的 %s 和待同步记录，核对后仍能删除',
  async (action) => {
    const { row, store, other } = await sharedDetail()
    if (action === 'edit') {
      await other.update(row.id, { content: '修改后的题目', analysis: '新解析' })
      // A sync reload can replace the list while the old detail is still displayed.
      await store.load(true)
      expect(page.get('.dk-content').text()).toBe('打开时的题目')
    } else {
      expect(await other.review(row.id, true)).toEqual({ advanced: true })
    }
    const current = await db.mistakes.get(row.id)
    const pending = await db.outbox.toArray()
    await deleteOpen()
    await vi.waitFor(() => expect(toastState.list.length).toBeGreaterThan(0))
    expect(await db.mistakes.get(row.id)).toEqual(current)
    expect(await db.outbox.toArray()).toEqual(pending)
    expect(page.get('.dk-content').text()).toBe(current.content)
    expect(page.get('.stage-text').text()).toContain('第 ' + (current.stage + 1))
    expect(toastState.list.at(-1).msg).toContain('已变更')
    await deleteOpen()
    await vi.waitFor(() => expect(page.find('.mk-card').exists()).toBe(false))
    expect(await db.mistakes.get(row.id)).toBeUndefined()
    expect(await db.outbox.count()).toBe(0)
  },
)

it('存在待裁决冲突时，删除不能把本地候选改成空记录', async () => {
  const { row } = await sharedDetail()
  const current = await db.mistakes.get(row.id)
  const key = 'conflict:' + row.id
  const held = {
    key,
    value: { id: row.id, localRecord: current, cloudRecord: { ...current, stage: 2 } },
  }
  await db.outbox.clear()
  await db.syncMeta.put(held)
  await deleteOpen()
  await vi.waitFor(() => expect(toastState.list.length).toBeGreaterThan(0))
  expect(await db.syncMeta.get(key)).toEqual(held)
  expect(await db.mistakes.get(row.id)).toEqual(current)
  expect(await db.outbox.count()).toBe(0)
  expect(toastState.list.at(-1).msg).toContain('同步冲突')
})

it('另一窗已删除时不再次改写待发删除的版本', async () => {
  const { row, other } = await sharedDetail()
  await db.mistakes.update(row.id, { _rev: 8 })
  await db.outbox.where('recordId').equals(row.id).modify({ expectedRevision: 8 })
  await other.remove(row.id)
  const queued = await db.outbox.toArray()
  expect(queued[0]).toMatchObject({ record: null, expectedRevision: 8 })
  await deleteOpen()
  await vi.waitFor(() => expect(page.find('.mk-card').exists()).toBe(false))
  expect(await db.outbox.toArray()).toEqual(queued)
  expect(toastState.list.at(-1).msg).toContain('已被删除')
})
