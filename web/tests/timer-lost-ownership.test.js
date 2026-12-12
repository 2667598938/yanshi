// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { defineComponent, reactive } from 'vue'
import { expect, it, vi } from 'vitest'
import { useTimerOwnership } from '../src/composables/useTimerOwnership'
import { timerApi } from '../src/api'
const state = vi.hoisted(() => ({ timer: null }))
vi.mock('../src/stores/auth', () => ({
  useAuthStore: () => ({ isLoggedIn: true, user: { id: 1 } }),
}))
vi.mock('../src/stores/timer', () => ({ useTimerStore: () => state.timer }))
vi.mock('../src/api', () => ({
  timerApi: { start: vi.fn(), heartbeat: vi.fn(), current: vi.fn().mockResolvedValue(null) },
}))
it('已失权的旧设备只读取主设备状态，不自动重新抢占租约', async () => {
  state.timer = reactive({
    leaseLost: true,
    current: {
      id: 'old-round',
      startedAt: Date.now(),
      deviceId: 'desktop',
      paused: true,
      leaseLost: true,
    },
    saveCurrent: vi.fn(),
  })
  const Host = defineComponent({
    setup() {
      useTimerOwnership()
      return () => null
    },
  })
  const wrapper = mount(Host)
  try {
    await flushPromises()
    expect(timerApi.heartbeat).not.toHaveBeenCalled()
    expect(timerApi.start).not.toHaveBeenCalled()
    expect(timerApi.current).toHaveBeenCalled()
    expect(state.timer.leaseLost).toBe(true)
  } finally {
    wrapper.unmount()
  }
})

it('旧续约收到409后暂停并保留本地会话，不再裸 start；因代次而非设备名裁决', async () => {
  vi.clearAllMocks()
  timerApi.heartbeat.mockRejectedValueOnce({ status: 409 })
  state.timer = reactive({
    leaseLost: false,
    current: {
      id: 'same',
      deviceId: 'desktop',
      startedAt: 1780000000000,
      onlineLease: true,
      leaseGeneration: 'old',
      paused: false,
    },
    saveCurrent: vi.fn(),
  })
  const wrapper = mount(
    defineComponent({
      setup() {
        useTimerOwnership()
        return () => null
      },
    }),
  )
  try {
    await flushPromises()
    expect(timerApi.heartbeat).toHaveBeenCalledWith(expect.objectContaining({ generation: 'old' }))
    expect(timerApi.start).not.toHaveBeenCalled()
    expect(state.timer.current).toMatchObject({ id: 'same', leaseLost: true, paused: true })
    expect(state.timer.saveCurrent).toHaveBeenCalledOnce()
  } finally {
    wrapper.unmount()
  }
})
