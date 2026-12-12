// Loaded only in the disposable copy of web/ used by run.py.
import { createPinia, setActivePinia } from 'pinia'
import { activeAccountId, currentKey, db, initDb } from '../src/db/index.js'
import { useTimerStore } from '../src/stores/timer.js'

setActivePinia(createPinia())
const timer = useTimerStore()
const snapshot = () => JSON.parse(localStorage.getItem(currentKey()))

async function state() {
  return {
    guest: activeAccountId() === null,
    current: timer.current?.id ?? null,
    stored: snapshot()?.id ?? null,
    rows: (await db.sessions.toArray()).map(({ id, source, actualSec }) => ({
      id,
      source,
      actualSec,
    })),
    outbox: await db.outbox.count(),
  }
}

// Abort the first native transaction writing this exact synthetic row.
async function migrate(seed, inject) {
  const key = 'yanshi:sessions'
  const row = { id: 's900', status: 'done', subject: 'math', actualSec: 900, date: '2026-12-12' }
  if (seed) localStorage.setItem(key, JSON.stringify([row]))
  let aborted = 0
  const proto = IDBObjectStore.prototype
  const original = { put: proto.put, add: proto.add }
  if (inject) {
    for (const [name, write] of Object.entries(original)) {
      proto[name] = function (...args) {
        const request = write.apply(this, args)
        if (!aborted && this.name === 'sessions' && args[0]?.id === row.id) {
          this.transaction.abort()
          aborted++
        }
        return request
      }
    }
  }
  let error = null
  try {
    await initDb()
  } catch (e) {
    if (!aborted) throw e
    error = e.name
  } finally {
    if (inject) Object.assign(proto, original)
  }
  return {
    ...(await state()),
    aborted,
    error,
    flag: localStorage.getItem('yanshi:db_migrated_v1'),
    sourceIntact: localStorage.getItem(key) === JSON.stringify([row]),
  }
}

window.probe = {
  timer,
  state,
  migrate,
  async receipt() {
    return (await db.syncMeta.get('guest:legacy-sessions:v1'))?.value?.ids ?? null
  },
  snapshot,
  async boot() {
    await initDb()
    await timer.resumeOnLoad()
  },
  start: () => timer.start({ subjectId: 'math', mode: 'stopwatch' }),
  finish: () => timer.finish(false, '', 'abandoned'),
}
