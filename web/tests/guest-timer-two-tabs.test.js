// 游客计时：两个已打开的标签页不能同时开始同一账号的专注，避免产生重叠记录。
import { createPinia, setActivePinia } from 'pinia'
import { expect, it, vi } from 'vitest'
import { activateAccount, currentKey, db, readCurrentRaw, writeCurrentRaw } from '../src/db'
import { useTimerStore } from '../src/stores/timer'

function newTab() {
  setActivePinia(createPinia())
  return useTimerStore()
}

function cleanup(store) {
  if (!store) return
  store.current = null
  store.stopTicker()
  localStorage.removeItem(currentKey())
}

function failStorage(method, key) {
  const original = localStorage[method].bind(localStorage)
  return vi.spyOn(localStorage, method).mockImplementation((target, value) => {
    if (target === key) throw new DOMException('storage unavailable', 'QuotaExceededError')
    return original(target, value)
  })
}

it('旧键写入失败时，已经持久化的游客计时仍能开始、暂停并在重开后接管', async () => {
  await activateAccount(null)
  const tab = newTab()
  const failure = failStorage('setItem', currentKey())
  let reopened
  try {
    expect(await tab.start({ subjectId: 'math', mode: 'stopwatch' })).toBe(true)
    const first = tab.current.id
    tab.pause()
    expect(JSON.parse(readCurrentRaw())).toMatchObject({ id: first, paused: true })
    expect(localStorage.getItem(currentKey())).toBeNull()
    failure.mockRestore()
    reopened = newTab()
    await reopened.resumeOnLoad()
    expect(reopened.current).toMatchObject({ id: first, paused: true })
    expect(localStorage.getItem(currentKey())).toBe(readCurrentRaw())
  } finally {
    failure.mockRestore()
    cleanup(reopened)
    cleanup(tab)
  }
})

it('旧键删除失败不阻塞已落库的结算，重开后清理旧键且允许下一轮', async () => {
  await activateAccount(null)
  await db.sessions.clear()
  const tab = newTab()
  const failure = failStorage('removeItem', currentKey())
  let reopened
  try {
    expect(await tab.start({ subjectId: 'math', mode: 'stopwatch' })).toBe(true)
    const first = tab.current.id
    await tab.finish(false, '', 'abandoned')
    expect(tab.persisting).toBe(false)
    expect(readCurrentRaw()).toBeNull()
    expect(JSON.parse(localStorage.getItem(currentKey())).id).toBe(first)
    failure.mockRestore()
    reopened = newTab()
    await reopened.resumeOnLoad()
    expect(reopened.current).toBeNull()
    expect(localStorage.getItem(currentKey())).toBeNull()
    expect(await reopened.start({ subjectId: 'math', mode: 'stopwatch' })).toBe(true)
    expect(reopened.current.id).not.toBe(first)
    expect(await db.sessions.toArray()).toMatchObject([{ id: first }])
    expect(await db.outbox.count()).toBe(0)
  } finally {
    failure.mockRestore()
    cleanup(reopened)
    cleanup(tab)
    await db.sessions.clear()
  }
})

it.each(['yanshi:current:guest-v2', 'yanshi:current:u37'])(
  '主存储 %s 写入失败必须上报，不能只写旧键',
  (target) => {
    const failure = failStorage('setItem', target)
    try {
      const key = target.endsWith('guest-v2') ? 'yanshi:current' : target
      expect(() => writeCurrentRaw(key, '{}')).toThrow('storage unavailable')
      expect(localStorage.getItem(key)).toBeNull()
      expect(localStorage.getItem(target)).toBeNull()
    } finally {
      failure.mockRestore()
    }
  },
)

it('第二个标签页不能在同一游客账号上重复开始计时', async () => {
  await activateAccount(null)
  const tabB = newTab()
  expect(tabB.current).toBeNull()

  // 两个标签页都已打开后，A 先开始。
  const tabA = newTab()
  expect(await tabA.start({ subjectId: 'math', mode: 'stopwatch' })).toBe(true)
  const saved = JSON.parse(localStorage.getItem(currentKey()))
  expect(saved.id).toBe(tabA.current.id)

  try {
    expect(await tabB.start({ subjectId: 'math', mode: 'stopwatch' })).toBe(false)
    expect(tabB.startError).toContain('另一个标签页')
    expect(tabB.current).toBeNull()
  } finally {
    cleanup(tabA)
  }
})

it('超过单颗上限的遗留快照视为崩溃残留，不阻塞新计时', async () => {
  await activateAccount(null)
  const fourHoursAgo = Date.now() - 4 * 60 * 60 * 1000
  localStorage.setItem(
    currentKey(),
    JSON.stringify({
      id: 's_stale',
      startedAt: fourHoursAgo,
      source: 'guest_local',
      plannedMin: 25,
    }),
  )
  const tab = newTab()
  expect(tab.current?.id).toBe('s_stale')

  try {
    expect(await tab.start({ subjectId: 'math', mode: 'stopwatch' })).toBe(true)
    expect(tab.current.id).not.toBe('s_stale')
  } finally {
    cleanup(tab)
  }
})

it.each(['pause', 'resume', 'saveCurrent', 'finish'])(
  '过期游客标签执行 %s 不改变新会话，结束回执只保存一次',
  async (action) => {
    await activateAccount(null)
    await db.sessions.clear()
    const tabA = newTab()
    let tabB
    try {
      expect(await tabA.start({ subjectId: 'math', mode: 'stopwatch' })).toBe(true)
      const first = tabA.current.id
      if (action === 'resume') tabA.pause()
      tabB = newTab()
      await tabB.resumeOnLoad()
      if (action === 'resume') tabA.resume()
      await tabA.finish(false, '', 'abandoned')
      expect(await tabA.start({ subjectId: 'math', mode: 'stopwatch' })).toBe(true)
      const second = tabA.current.id
      const before = localStorage.getItem(currentKey())
      if (action === 'finish') await tabB.finish(false, '', 'abandoned')
      else await tabB[action]()
      expect(localStorage.getItem(currentKey())).toBe(before)
      expect(JSON.parse(readCurrentRaw()).id).toBe(second)
      expect((await db.sessions.toArray()).map((row) => row.id)).toEqual([first])
      expect(await db.outbox.count()).toBe(0)
    } finally {
      cleanup(tabB)
      cleanup(tabA)
      await db.sessions.clear()
    }
  },
)

it('升级前标签改写旧键后，新版重启仍恢复第二轮而非已结束的第一轮', async () => {
  await activateAccount(null)
  await db.sessions.clear()
  const tabA = newTab()
  let reopened
  try {
    await tabA.start({ subjectId: 'math', mode: 'stopwatch' })
    const first = localStorage.getItem(currentKey())
    await tabA.finish(false, '', 'abandoned')
    await tabA.start({ subjectId: 'math', mode: 'stopwatch' })
    const second = tabA.current.id
    // An already-open legacy bundle has no v2 storage listener or ID guard.
    localStorage.setItem(currentKey(), first)
    expect(JSON.parse(readCurrentRaw()).id).toBe(second)
    reopened = newTab()
    await reopened.resumeOnLoad()
    expect(reopened.current.id).toBe(second)
    expect(JSON.parse(localStorage.getItem(currentKey())).id).toBe(second)
    expect(await db.sessions.count()).toBe(1)
    expect(await db.outbox.count()).toBe(0)
  } finally {
    cleanup(reopened)
    cleanup(tabA)
    await db.sessions.clear()
  }
})
