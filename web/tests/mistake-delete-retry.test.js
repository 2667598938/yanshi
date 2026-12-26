// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import ToastLayer from '../src/shared/ui/ToastLayer.vue'
import { toastState } from '../src/shared/composables/useToast'
import { activateAccount, db } from '../src/platform/db'
import { useMistakesStore } from '../src/features/study/stores/mistakes'
import { resetSyncRuntime, waitForSync } from '../src/platform/sync/engine'
import MistakesView from '../src/features/study/pages/MistakesView.vue'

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
