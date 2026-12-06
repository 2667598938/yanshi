// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { activateAccount, db } from '../src/db'
import { useClockStore } from '../src/stores/clock'
import { useMistakesStore } from '../src/stores/mistakes'
import { resetSyncRuntime } from '../src/sync/engine'
import MistakesView from '../src/views/MistakesView.vue'

const userId = 707
let wrapper

afterEach(async () => {
  wrapper?.unmount()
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
    content: '换元积分练习', analysis: '先用换元法简化被积式。',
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
    stage: 0, nextReviewAt: dueAt, history: [],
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
