// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { activateAccount, db } from '../src/platform/db'
import { useMistakesStore } from '../src/features/study/stores/mistakes'
import { resetSyncRuntime } from '../src/platform/sync/engine'
import MistakesView from '../src/features/study/pages/MistakesView.vue'

const userId = 709
let wrapper

async function mountMistakes() {
  const pinia = createPinia()
  setActivePinia(pinia)
  await useMistakesStore(pinia).load()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/mistakes', component: MistakesView }],
  })
  await router.push('/mistakes')
  wrapper = mount(MistakesView, { global: { plugins: [pinia, router] } })
}

async function openMistake(content) {
  const card = wrapper.findAll('.mk-card').find((row) => row.get('.mk-content').text() === content)
  expect(card).toBeDefined()
  await card.trigger('click')
}

function expectScheduledAgain() {
  expect(wrapper.get('.stage-text').text()).toMatch(/^第 2 \/ \d+ 轮复习$/)
  expect(wrapper.get('.stage-next').text()).toBe('30 分钟后复习')
  expect(wrapper.get('.due-num').text()).toBe('1 道待复习')
  expect(wrapper.get('.review-actions button.btn-ghost').element.disabled).toBe(true)
}

afterEach(async () => {
  wrapper?.unmount()
  resetSyncRuntime()
  await db.delete()
  await activateAccount(null)
})

it('到期错题点击还没记住后回退一轮，保留历史且重载后排期一致', async () => {
  const now = Date.parse('2026-10-29T12:00:00+08:00')
  const previousDate = '2026-10-28'
  const yesterday = Date.parse('2026-10-28T12:00:00+08:00')
  const history = [
    { date: previousDate, remembered: true, at: yesterday, fromStage: 0, intervalMinutes: 5 },
    {
      date: previousDate,
      remembered: true,
      at: yesterday + 1800000,
      fromStage: 1,
      intervalMinutes: 30,
    },
  ]
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(now)
  await activateAccount(userId)
  const target = {
    id: 'retry-mistake',
    content: '复习换元积分',
    stage: 2,
    mastered: 0,
    nextReviewAt: now - 1,
    history,
    createdAt: yesterday,
    sourceDate: previousDate,
    subjectId: 'math',
    tags: [],
    images: [],
    answerImages: [],
    _rev: 5,
  }
  const other = {
    ...target,
    id: 'keep-mistake',
    content: '仍待复习的另一道题',
    stage: 0,
    history: [],
    _rev: 2,
  }
  await db.mistakes.bulkAdd([target, other])
  await mountMistakes()
  expect(wrapper.get('.due-num').text()).toBe('2 道待复习')

  await openMistake(target.content)
  expect(wrapper.get('.stage-text').text()).toMatch(/^第 3 \/ \d+ 轮复习$/)
  const forget = wrapper.get('.review-actions button.btn-ghost')
  expect(forget.text()).toContain('还没记住')
  expect(forget.element.disabled).toBe(false)
  await forget.trigger('click')
  await vi.waitFor(expectScheduledAgain)

  const saved = await db.mistakes.get(target.id)
  expect(saved).toMatchObject({
    id: target.id,
    stage: 1,
    mastered: 0,
    nextReviewAt: now + 30 * 60000,
    history: [
      ...history,
      {
        date: '2026-10-29',
        at: now,
        fromStage: 2,
        remembered: false,
        intervalMinutes: 720,
      },
    ],
  })
  expect(saved.history).toHaveLength(3)
  expect(await db.mistakes.get(other.id)).toEqual(other)
  expect(await db.outbox.toArray()).toMatchObject([
    { recordId: target.id, type: 'mistake', expectedRevision: target._rev, record: { stage: 1 } },
  ])

  wrapper.unmount()
  wrapper = undefined
  db.close()
  await activateAccount(userId)
  await mountMistakes()
  await openMistake(target.content)
  expectScheduledAgain()
  vi.setSystemTime(now + 19 * 60000)
  const { useClockStore } = await import('../src/shared/stores/clock')
  useClockStore().tick()
  await wrapper.vm.$nextTick()
  expect(wrapper.get('.stage-next').text()).toBe('11 分钟后复习')
  await wrapper.get('[role="dialog"]').trigger('keydown', { key: 'Escape' })
  expect(wrapper.find('.mistake-detail-mask').exists()).toBe(false)
  expect(await db.mistakes.get(target.id)).toEqual(saved)
  expect(await db.mistakes.get(other.id)).toEqual(other)
})

it.each([true, false])(
  '错题已更新：明确告知未推进；只查看此题，不自动再次确认 (%s)',
  async (remembered) => {
    await activateAccount(userId)
    const now = Date.now()
    const row = {
      id: 'same',
      content: '旧题',
      createdAt: now - 10000,
      nextReviewAt: now - 1000,
      stage: 0,
      mastered: 0,
      history: [],
      subjectId: 'math',
      tags: [],
    }
    await db.mistakes.add(row)
    await mountMistakes()
    await openMistake(row.content)
    await db.mistakes.update(row.id, { content: '最新订正', _rev: 9 })
    await wrapper
      .get('.review-actions ' + (remembered ? '.btn-primary' : '.btn-ghost'))
      .trigger('click')
    await vi.waitFor(() =>
      expect(wrapper.get('[role=status]').text()).toContain('这道错题已更新，本次未推进复习'),
    )
    expect(wrapper.find('.review-actions').exists()).toBe(false)
    await wrapper.get('[role=status] button').trigger('click')
    expect(wrapper.get('.dk-content').text()).toBe('最新订正')
    expect(wrapper.find('.review-actions').exists()).toBe(true)
    expect((await db.mistakes.get(row.id)).history).toEqual([])
    expect(await db.outbox.count()).toBe(0)
  },
)
