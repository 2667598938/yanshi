// 游客计时：两个已打开的标签页不能同时开始同一账号的专注，避免产生重叠记录。
import { createPinia, setActivePinia } from 'pinia'
import { expect, it } from 'vitest'
import { activateAccount, currentKey } from '../src/platform/db'
import { useTimerStore } from '../src/features/study/stores/timer'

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

it('旧标签暂停、保存或清理上一轮计时，都不能覆盖新一轮的快照', async () => {
  await activateAccount(null)
  const a = newTab()
  await a.start({ subjectId: 'math', mode: 'stopwatch' })
  const b = newTab()
  await b.resumeOnLoad()
  expect(b.current.id).toBe(a.current.id)
  try {
    await a.finish(false)
    a.endRest()
    b.pause()
    expect(localStorage.getItem(currentKey())).toBeNull()
    expect(await a.start({ subjectId: 'math', mode: 'stopwatch' })).toBe(true)
    const snapshot = localStorage.getItem(currentKey())
    b.resume()
    b.pause()
    expect(b.saveCurrent()).toBe(false)
    expect(localStorage.getItem(currentKey())).toBe(snapshot)
    await b.clearAll()
    expect(localStorage.getItem(currentKey())).toBe(snapshot)
    await b.resumeOnLoad()
    expect(b.current.id).toBe(a.current.id)
    b.pause()
    expect(JSON.parse(localStorage.getItem(currentKey())).paused).toBe(true)
  } finally {
    cleanup(a)
    cleanup(b)
  }
})
