// Copy into the disposable web/tests directory. No physics or DOM component imports.
import { expect, it, vi } from 'vitest'
import { activeAccountId, activateAccount, db, LEGACY_SESS_KEY } from '../src/db'
import { afterLogout } from '../src/sync/account'
import { useAuthStore } from '../src/stores/auth'
import { useClockStore } from '../src/stores/clock'
import { useTasksStore } from '../src/stores/tasks'
import { useTimerStore } from '../src/stores/timer'
import { collectAchievements, recentEntries } from '../src/components/achievements/collection'

vi.mock('../src/api', () => ({ authApi: { logout: vi.fn() }, groupApi: {} }))
vi.mock('../src/sync/engine', () => ({
  initSyncForUser: vi.fn(),
  resetSyncRuntime: vi.fn(),
  pauseSyncForAccountSwitch: vi.fn(),
  resumeSyncAfterAccountSwitch: vi.fn(),
}))

const basis = process.env.DAY_BASIS
if (!['start', 'completion'].includes(basis)) throw new Error('Set DAY_BASIS=start or completion')
const projected = basis === 'completion'
const today = '2026-12-13'
function session(id, time) {
  const startedAt = Date.parse(time + ':00+08:00')
  return {
    id,
    date: time.slice(0, 10),
    startedAt,
    endedAt: startedAt + 1500000,
    status: 'done',
    mode: 'timer',
    actualSec: 1500,
    plannedMin: 25,
    pauseAccum: 0,
    pauseIntervals: [],
    focusDay: { version: 1, zone: 'Asia/Shanghai', boundary: '00:00' },
  }
}

function wall() {
  useClockStore().today = today
  const items = collectAchievements(useTimerStore(), useTasksStore().list, today)
  return Object.fromEntries(items.map((item) => [item.id, item]))
}

const noon = session('noon', '2026-12-12T12:00')
const late = session('late', '2026-12-12T23:50')
const next = session('next', '2026-12-13T12:00')

it.each([
  ['daytime', [noon, next], 1, 2],
  ['legacy', [noon, { ...late, focusDay: undefined }], 0, 1],
  ['same start day', [noon, late], projected ? 1 : 0, projected ? 2 : 1],
  ['same completion day', [late, next], projected ? 2 : 1, projected ? 1 : 2],
])('%s: check totals, streak and daily details', (name, rows, todayCount, days) => {
  const timer = useTimerStore()
  timer.sessions = rows
  const { flame, calendar, tomato, cat } = wall()
  const entries = (item) => recentEntries(item, () => '').map((entry) => entry.id)
  expect([tomato.count, timer.totalCount, cat.count]).toEqual([2, 2, 3000])
  expect(flame.count).toBe(timer.streak)
  const result = {
    todayCount: timer.todayCount,
    streak: flame.count,
    details: entries(flame),
    days: calendar.count,
    calendar: entries(calendar),
  }
  console.log(name, JSON.stringify(result))
  expect([timer.todayCount, timer.streak]).toEqual([todayCount, days])
  // Each fixture has at most two adjacent days, well below the five-entry cap.
  expect([result.details.length, result.days, result.calendar.length]).toEqual([days, days, days])
})

it('guest → A → B → A → guest: records, tasks and local queues stay separate', async () => {
  const auth = useAuthStore()
  const a = 31
  const b = 32
  const check = async (owner, name) => {
    const { tomato, books } = wall()
    expect(activeAccountId()).toBe(owner)
    expect(tomato.records.map((row) => row.id)).toEqual([name])
    expect(recentEntries(books, () => '').map((row) => row.title)).toEqual([name])
    expect((await db.sessions.toArray()).map((row) => row.id)).toEqual([name])
    expect(await db.outbox.count()).toBe(0)
  }
  for (const [owner, name] of [
    [a, 'A'],
    [b, 'B'],
    [null, 'guest'],
  ]) {
    await activateAccount(owner)
    await db.tasks.add({ id: 'task', done: 1, title: name })
    if (owner) await db.sessions.add({ ...noon, id: name })
  }
  localStorage.setItem(LEGACY_SESS_KEY, JSON.stringify([{ ...noon, id: 'guest' }]))
  await afterLogout()
  await check(null, 'guest')
  for (const id of [a, b, a]) {
    await auth.acceptSession({ user: { id }, access_token: 'fixture' })
    await check(id, id === a ? 'A' : 'B')
  }
  await auth.logout()
  await check(null, 'guest')
  db.close()
})
