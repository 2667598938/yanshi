// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { http } from '../src/platform/http/client'
import { activateAccount, db } from '../src/platform/db'
import { useAuthStore } from '../src/features/account/stores/auth'
import { useMistakesStore } from '../src/features/study/stores/mistakes'
import { resetSyncRuntime, syncNow, waitForSync } from '../src/platform/sync/engine'
import MistakesView from '../src/features/study/pages/MistakesView.vue'

const ownerId = 716
const otherId = 717
const mistakeId = 'legacy-review-shared-id'
let wrapper

async function openAccountPage(userId) {
  wrapper?.unmount()
  wrapper = undefined
  await waitForSync()
  resetSyncRuntime()
  await activateAccount(userId)
  const pinia = createPinia()
  setActivePinia(pinia)
  useAuthStore(pinia).user = { id: userId }
  await useMistakesStore(pinia).load()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/mistakes', component: MistakesView }],
  })
  await router.push('/mistakes')
  wrapper = mount(MistakesView, { global: { plugins: [pinia, router] } })
}

afterEach(async () => {
  wrapper?.unmount()
  wrapper = undefined
  await waitForSync()
  resetSyncRuntime()
  for (const userId of [ownerId, otherId]) {
    await activateAccount(userId)
    await db.delete()
  }
  await activateAccount(null)
  vi.restoreAllMocks()
})

it('旧复习响应丢失后只在原账号重放待发批次，历史仅增加一次', async () => {
  const now = Date.parse('2026-10-29T12:00:00+08:00')
  vi.useFakeTimers({ toFake: ['Date', 'setTimeout', 'clearTimeout'] })
  vi.setSystemTime(now)
  vi.spyOn(console, 'warn').mockImplementation(() => {})

  const priorReview = {
    date: '2026-10-28',
    at: now - 86400000,
    fromStage: 0,
    remembered: true,
    intervalMinutes: 5,
  }
  const ownerMistake = {
    id: mistakeId,
    content: '账号 A 的积分错题',
    subjectId: 'math',
    createdAt: now - 86400000,
    sourceDate: '2026-10-28',
    tags: [],
    images: [],
    answerImages: [],
    stage: 1,
    mastered: 0,
    nextReviewAt: now - 1,
    history: [priorReview],
    _rev: 5,
  }
  const otherMistake = {
    ...ownerMistake,
    content: '账号 B 的同 ID 错题',
    _rev: 2,
    history: [{ ...priorReview, remembered: false }],
  }
  await activateAccount(ownerId)
  await db.mistakes.put(ownerMistake)
  await activateAccount(otherId)
  await db.mistakes.put(otherMistake)

  const asCloudRow = ({ _rev, ...record }) => ({
    id: record.id,
    revision: _rev,
    record: { ...record, type: 'mistake' },
  })
  const cloud = new Map([
    [ownerId, asCloudRow(ownerMistake)],
    [otherId, asCloudRow(otherMistake)],
  ])
  vi.spyOn(http, 'get').mockImplementation(async (path, options) => {
    if (path === '/time-nodes') return []
    expect(path).toBe('/sync/records')
    const row = cloud.get(useAuthStore().user.id)
    return {
      records: options?.query?.since === row.revision ? [] : [row],
      cursor: row.revision,
    }
  })

  let acceptedCommand
  const post = vi.spyOn(http, 'post').mockImplementation(async (path, command) => {
    expect(path).toBe('/sync/commands')
    expect(useAuthStore().user.id).toBe(ownerId)
    if (acceptedCommand) {
      expect(command).toEqual(acceptedCommand)
      return { changed: [cloud.get(ownerId)] }
    }
    const [change] = command.changes
    expect(command.changes).toHaveLength(1)
    expect(change.expectedRevision).toBe(ownerMistake._rev)
    acceptedCommand = structuredClone(command)
    cloud.set(ownerId, {
      id: change.id,
      revision: change.expectedRevision + 1,
      record: change.record,
    })
    throw new TypeError('review response lost after commit')
  })

  await openAccountPage(ownerId)
  expect(await syncNow()).toBe(true)
  expect(wrapper.get('.mk-content').text()).toBe(ownerMistake.content)
  await wrapper.get('.mk-card').trigger('click')
  const remember = wrapper.get('.review-actions button.btn-primary')
  expect(remember.text()).toContain('记住了')
  expect(remember.element.disabled).toBe(false)
  await remember.trigger('click')
  await vi.waitFor(() => expect(remember.element.disabled).toBe(true))

  const saved = await db.mistakes.get(mistakeId)
  expect(saved).toMatchObject({
    _rev: 5,
    stage: 2,
    history: [
      priorReview,
      {
        date: '2026-10-29',
        at: now,
        fromStage: 1,
        remembered: true,
        intervalMinutes: 30,
      },
    ],
  })
  expect(await syncNow()).toBe(false)
  const pending = await db.syncMeta.get('pendingLearningCommand')
  const rows = await db.outbox.toArray()
  expect(rows).toMatchObject([
    {
      recordId: mistakeId,
      type: 'mistake',
      expectedRevision: 5,
      record: { id: mistakeId, history: saved.history },
    },
  ])
  expect(acceptedCommand).toEqual({
    operationId: pending.value.operationId,
    changes: [{ id: mistakeId, expectedRevision: 5, record: rows[0].record }],
  })
  expect(acceptedCommand.operationId).toEqual(expect.any(String))
  expect(post).toHaveBeenCalledTimes(1)

  await openAccountPage(otherId)
  expect(wrapper.get('.mk-content').text()).toBe(otherMistake.content)
  expect(await db.mistakes.toArray()).toEqual([otherMistake])
  expect(await db.outbox.count()).toBe(0)
  expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()
  expect(await syncNow()).toBe(true)
  expect(post).toHaveBeenCalledTimes(1)
  expect(await db.mistakes.toArray()).toEqual([otherMistake])

  await openAccountPage(ownerId)
  expect(wrapper.get('.mk-content').text()).toBe(ownerMistake.content)
  expect(await db.mistakes.toArray()).toEqual([saved])
  expect(await db.outbox.toArray()).toEqual(rows)
  expect(await db.syncMeta.get('pendingLearningCommand')).toEqual(pending)
  expect(await syncNow()).toBe(true)
  expect(post.mock.calls).toEqual([
    ['/sync/commands', acceptedCommand],
    ['/sync/commands', acceptedCommand],
  ])
  const confirmed = { ...saved, _rev: 6 }
  expect(await db.mistakes.toArray()).toEqual([confirmed])
  expect(useMistakesStore().list).toEqual([confirmed])
  expect(await db.outbox.count()).toBe(0)
  expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()

  await openAccountPage(otherId)
  expect(wrapper.get('.mk-content').text()).toBe(otherMistake.content)
  expect(await db.mistakes.toArray()).toEqual([otherMistake])
  expect(await db.outbox.count()).toBe(0)
  expect(await db.syncMeta.get('pendingLearningCommand')).toBeUndefined()
})
