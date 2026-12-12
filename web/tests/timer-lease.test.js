// @vitest-environment happy-dom
import { beforeEach, afterEach, it, expect, vi } from 'vitest'
import { useTimerStore } from '../src/stores/timer'
import { timerApi } from '../src/api'
import { activateAccount, db, currentKey } from '../src/db'
vi.mock('../src/stores/auth', () => ({
  useAuthStore: () => ({ isLoggedIn: true, user: { id: 7 } }),
}))
vi.mock('../src/api', () => ({ timerApi: { start: vi.fn(), release: vi.fn() } }))
vi.mock('../src/sync/engine', () => ({ enqueueRecord: vi.fn(), enqueueDelete: vi.fn() }))
let timer
beforeEach(async () => {
  await activateAccount(7)
  timer = useTimerStore()
  timerApi.start.mockReset()
  timerApi.release.mockReset()
})
afterEach(async () => {
  timer.current = null
  timer.rest = null
  timer.stopTicker()
  await db.delete()
  await activateAccount(null)
})
it('等待服务端取得全局主计时后才创建本机当前计时', async () => {
  let done
  timerApi.start.mockImplementation(
    () =>
      new Promise((resolve) => {
        done = resolve
      }),
  )
  const request = timer.start({ subjectId: 'math' })
  expect(timer.current).toBeNull()
  expect(timer.claiming).toBe(true)
  done({ session_id: 'owned', device_id: 'desktop' })
  expect(await request).toBe(true)
  expect(timer.current.startedAt).toBeGreaterThanOrEqual(1767225600000)
  expect(JSON.parse(localStorage.getItem(currentKey())).id).toBe(timer.current.id)
})
it('其他设备占用时不偷偷开始本地计时', async () => {
  timerApi.start.mockRejectedValue({
    status: 409,
    message: '其他设备正在计时',
    data: { current: { session_id: 'peer', device_id: 'phone' } },
  })
  expect(await timer.start({ subjectId: 'math' })).toBe(false)
  expect(timer.current).toBeNull()
  expect(timer.remoteLease.session_id).toBe('peer')
  expect(timer.startError).toContain('其他设备')
})
it('纯网络故障仍支持离线计时，后续重叠由同步冲突处理', async () => {
  timerApi.start.mockRejectedValue(new Error('offline'))
  expect(await timer.start({ subjectId: 'math' })).toBe(true)
  expect(timer.current.onlineLease).not.toBe(true)
})

it('已经失去主计时权的设备不能通过继续按钮恢复计时', async () => {
  timerApi.start.mockResolvedValue({})
  await timer.start({ subjectId: 'math' })
  await timer.pause()
  timer.leaseLost = true
  timer.resume()
  expect(timer.current.paused).toBe(true)
  expect(timer.startError).toContain('主计时')
})

it('失去主计时权刷新后仍保留状态，不能通过刷新再点继续绕过', async () => {
  timerApi.start.mockResolvedValue({})
  await timer.start({ subjectId: 'math' })
  await timer.pause()
  timer.current.leaseLost = true
  await timer.saveCurrent()
  timer.leaseLost = false
  await timer.resumeOnLoad()
  timer.resume()
  expect(timer.leaseLost).toBe(true)
  expect(timer.current.paused).toBe(true)
})

it('游客库中的计时即使遇到未清除的认证缓存，也不会操作服务器租约', async () => {
  await activateAccount(null)
  expect(await timer.start({ subjectId: 'math' })).toBe(true)
  expect(await timer.finish(false)).toMatchObject({ source: 'guest_local' })
  expect(timerApi.start).not.toHaveBeenCalled()
  expect(timerApi.release).not.toHaveBeenCalled()
})

it('新客户端只在当前快照保留代次，完成时带回代次而不写入学习事实', async () => {
  timerApi.start.mockResolvedValue({ generation: 'server-generation' })
  timerApi.release.mockResolvedValue({})
  expect(await timer.start({ subjectId: 'math' })).toBe(true)
  expect(timerApi.start.mock.calls[0][0].claim_id).toMatch(/^[a-f0-9-]{36}$/)
  expect(JSON.parse(localStorage.getItem(currentKey())).leaseGeneration).toBe('server-generation')
  const saved = await timer.finish(false)
  expect(timerApi.release).toHaveBeenCalledWith(
    expect.objectContaining({ generation: 'server-generation' }),
  )
  expect(saved).not.toHaveProperty('leaseGeneration')
  expect(saved).not.toHaveProperty('leaseClaimId')
})
