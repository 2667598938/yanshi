// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { activateAccount, db } from '../src/platform/db'
import { useClockStore } from '../src/shared/stores/clock'
import { useMistakesStore } from '../src/features/study/stores/mistakes'
import { resetSyncRuntime } from '../src/platform/sync/engine'
import { REVIEW_INTERVALS } from '../src/features/study/data/subjects'
import { toastState } from '../src/shared/composables/useToast'
import MistakesView from '../src/features/study/pages/MistakesView.vue'

const userId = 707
let wrapper

afterEach(async () => {
  wrapper?.unmount()
  toastState.list.length = 0
  resetSyncRuntime()
  await db.delete()
  await activateAccount(null)
})

it('未到期可以查看解析，到期后从错题页确认一次只推进一轮', async () => {
  const dueAt = Date.parse('2026-10-29T12:00:00+08:00')
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(dueAt - 1)
  await activateAccount(userId)

  const pinia = createPinia()
  setActivePinia(pinia)
  const clock = useClockStore(pinia)
  const mistakes = useMistakesStore(pinia)
  const mistake = await mistakes.add({
    content: '换元积分练习',
    analysis: '先用换元法简化被积式。',
  })
  await mistakes.update(mistake.id, { nextReviewAt: dueAt })

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/mistakes', component: MistakesView }],
  })
  await router.push('/mistakes')
  wrapper = mount(MistakesView, { global: { plugins: [pinia, router] } })
  await wrapper.get('.mk-card').trigger('click')

  const actions = wrapper.get('.review-actions')
  const remember = actions.get('button.btn-primary')
  const forget = actions.get('button.btn-ghost')
  expect(remember.text()).toContain('后复习')
  function expectReviewState(dueCount, disabled) {
    expect(wrapper.get('.due-num').text()).toBe(`${dueCount} 道待复习`)
    expect(remember.element.disabled).toBe(disabled)
    expect(forget.element.disabled).toBe(disabled)
  }

  expectReviewState(0, true)
  expect(actions.get('p').text()).toContain('可随时自由练习，不推进排期节点')
  expect(wrapper.find('.dk-block').exists()).toBe(false)
  await wrapper.get('.sheet button[aria-expanded="false"]').trigger('click')
  expect(wrapper.get('.dk-block').text()).toContain(mistake.analysis)
  expect(await db.mistakes.get(mistake.id)).toMatchObject({
    stage: 0,
    nextReviewAt: dueAt,
    history: [],
  })

  vi.setSystemTime(dueAt)
  clock.tick()
  await nextTick()
  expectReviewState(1, false)

  await remember.trigger('click')
  await vi.waitFor(() => expectReviewState(0, true))

  const saved = await db.mistakes.get(mistake.id)
  expect(saved).toMatchObject({ id: mistake.id, stage: 1, mastered: 0 })
  expect(saved.nextReviewAt).toBeGreaterThan(dueAt)
  expect(saved.history).toHaveLength(1)
  expect(saved.history[0]).toMatchObject({ at: dueAt, fromStage: 0, remembered: true })
  expect(wrapper.get('.stage-text').text()).toMatch(/^第 2 \/ \d+ 轮复习$/)
})

it('末轮自评只写一次历史，列表与详情说明复习周期已完成', async () => {
  const dueAt = Date.parse('2026-10-29T12:00:00+08:00')
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(dueAt)
  await activateAccount(userId)

  const pinia = createPinia()
  setActivePinia(pinia)
  const store = useMistakesStore(pinia)
  const mistake = await store.add({ content: '最后一轮待复习' })
  const finalStage = REVIEW_INTERVALS.length - 1
  await store.update(mistake.id, { stage: finalStage, nextReviewAt: dueAt })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/mistakes', component: MistakesView }],
  })
  await router.push('/mistakes')
  wrapper = mount(MistakesView, { global: { plugins: [pinia, router] } })
  await wrapper.get('.mk-card').trigger('click')
  const confirm = wrapper.get('.review-actions .btn-primary')
  expect(confirm.text()).toContain('完成本轮复习')
  await Promise.all([confirm.trigger('click'), confirm.trigger('click')])

  await vi.waitFor(() => expect(wrapper.get('.master-badge').text()).toBe('复习周期已完成'))
  expect(wrapper.get('.mk-ok').text()).toBe('复习周期已完成')
  expect(toastState.list.map((item) => item.msg)).toContain('复习周期已完成')
  expect(wrapper.get('.due-num').text()).toBe('0 道待复习')
  expect(wrapper.find('.review-actions').exists()).toBe(false)
  const saved = await db.mistakes.get(mistake.id)
  expect(saved).toMatchObject({ mastered: 1, stage: REVIEW_INTERVALS.length, nextReviewAt: null })
  expect(saved.history).toHaveLength(1)
  expect(saved.history[0]).toMatchObject({ at: dueAt, fromStage: finalStage, remembered: true })
})

it('暂停保留原轮次，到期队列和旧标签页都不能推进', async () => {
  await activateAccount(userId)
  setActivePinia(createPinia())
  const store = useMistakesStore()
  const item = await store.add({ content: '暂停复习' })
  await store.update(item.id, { nextReviewAt: 1, reviewPaused: true })
  expect(store.dueReview).toHaveLength(0)
  expect(await store.review(item.id, true)).toMatchObject({ advanced: false })
  expect(await db.mistakes.get(item.id)).toMatchObject({ stage: 0, history: [], reviewPaused: true })
})
