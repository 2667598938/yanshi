import { afterEach, beforeEach, expect, it } from 'vitest'
import { activateAccount, db } from '../src/db'
import { useAuthStore } from '../src/stores/auth'
import { useClockStore } from '../src/stores/clock'
import { useMistakesStore } from '../src/stores/mistakes'
import { resetSyncRuntime } from '../src/sync/engine'
import { studyTimeLabel } from '../src/utils/date'
import { isProvenMissedLegacyMigration } from '../src/utils/mistakeMigration'

beforeEach(async () => {
  await activateAccount(331)
  useAuthStore().user = { id: 331 }
})

afterEach(async () => {
  resetSyncRuntime()
  await db.delete()
  await activateAccount(null)
})

it.each([
  ['2026-03-09', '2026-03-08T16:00:00Z'],
  ['2026-11-02', '2026-11-01T16:00:00Z'],
  ['2026-12-30', '2026-12-29T16:00:00Z'],
  ['2027-01-01', '2026-12-31T16:00:00Z'],
])('缺档案时区时旧日期 %s 与北京时间午夜一致，断网重开不重排历史', async (day, iso) => {
  const midnight = Date.parse(iso)
  const history = [{ date: '2026-02-08', at: Date.parse('2026-02-08T22:00:00Z'), remembered: true }]
  const local = {
    id: 'legacy',
    stage: 1,
    mastered: 0,
    nextReviewAt: day,
    sourceDate: '2026-02-07',
    history,
    _rev: 5,
  }
  const timed = { ...local, id: 'timed', nextReviewAt: midnight + 3600000 }
  const later = { ...local, id: 'later', nextReviewAt: midnight - 3600000 }
  await db.mistakes.bulkPut([local, timed, later])
  const clock = useClockStore()
  clock.now = midnight - 7200000
  const store = useMistakesStore()
  await store.load()
  expect(store.dueReview).toEqual([])
  expect(store.laterToday).toEqual([later])
  const migrated = { ...local, nextReviewAt: midnight, stage: 4 }
  expect(await db.mistakes.get(local.id)).toEqual(migrated)
  expect(studyTimeLabel(midnight, { withDate: true })).toBe(day.slice(5) + ' 00:00')
  const queue = await db.outbox.toArray()
  expect(queue).toMatchObject([
    { recordId: local.id, expectedRevision: 5, record: { nextReviewAt: midnight, history } },
  ])
  resetSyncRuntime()
  db.close()
  await db.open()
  await store.load(true)
  clock.now = midnight - 1
  expect(store.dueReview).toEqual([later])
  expect(store.laterToday).toEqual([])
  clock.now = midnight
  expect(store.dueReview.map((row) => row.id).sort()).toEqual(['later', 'legacy'])
  expect(store.laterToday).toEqual([timed])
  expect(await db.mistakes.get(timed.id)).toEqual(timed)
  expect(await db.mistakes.get(local.id)).toEqual(migrated)
  expect(await db.outbox.toArray()).toEqual(queue)
})

it('漏入队核对兼容旧设备午夜和北京时间，不改写已有 UTC 或误认其他修改', () => {
  const remote = {
    id: 'legacy',
    type: 'mistake',
    nextReviewAt: '2026-12-30',
    stage: 1,
    history: [],
  }
  for (const nextReviewAt of [
    Date.parse('2026-12-30T00:00:00'),
    Date.parse('2026-12-29T16:00:00Z'),
  ]) {
    const migrated = { ...remote, nextReviewAt, stage: 4 }
    expect(isProvenMissedLegacyMigration(migrated, remote)).toBe(true)
    expect(
      isProvenMissedLegacyMigration({ ...migrated, nextReviewAt: nextReviewAt + 1 }, remote),
    ).toBe(false)
    expect(isProvenMissedLegacyMigration({ ...migrated, history: ['其他修改'] }, remote)).toBe(
      false,
    )
  }
})
