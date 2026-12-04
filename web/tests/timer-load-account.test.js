import { afterEach, expect, it, vi } from 'vitest'
import { activateAccount, db, localAccountScope } from '../src/db'
import { useTimerStore } from '../src/stores/timer'

afterEach(async () => {
  const timer = useTimerStore()
  timer.current = null; timer.rest = null; timer.stopTicker()
  await db.delete()
  await activateAccount(901); await db.delete()
  await activateAccount(null)
})

it('换号后旧账号迟到的计时历史不会覆盖当前账号', async () => {
  await activateAccount(901)
  const timer = useTimerStore()
  let resolve
  vi.spyOn(localAccountScope().db.sessions, 'toArray').mockImplementationOnce(() => new Promise(done => { resolve = done }))
  const pending = timer.load()
  await activateAccount(902)
  timer.resetForAccount()
  const currentRows = [{ id: 'account-b-session', actualSec: 60 }]
  timer.sessions = currentRows; timer.loaded = true
  resolve([{ id: 'account-a-private-session', actualSec: 1500 }])
  await pending
  expect(timer.sessions).toEqual(currentRows)
})
