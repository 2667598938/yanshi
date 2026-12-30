// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { it, expect, vi } from 'vitest'
import StudyStatusBar from '../src/components/StudyStatusBar.vue'
import { useStudyRoomStore } from '../src/stores/studyRoom'
import { useTimerStore } from '../src/stores/timer'
vi.mock('vue-router', () => ({ useRoute: () => ({ name: 'ai' }) }))
it('跨页计时条展示有效专注；离开共学不会结束计时或保留旧账号位置', async () => {
  sessionStorage.clear()
  const room = useStudyRoomStore(),
    timer = useTimerStore()
  room.enter({ id: 3, name: '数学共学' }, 2)
  timer.current = { id: 'focus-1', startedAt: 1000000, paused: false, pauseAccum: 1200000 }
  timer.now = 2800000
  const wrapper = mount(StudyStatusBar, {
    global: { stubs: { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } } },
  })
  try {
    expect(wrapper.text()).toContain('10:00')
    expect(wrapper.get('a[href="/rooms/3"]').text()).toContain('数学共学')
    expect(wrapper.find('button').exists()).toBe(false)
    expect(room.room.id).toBe(3)
    expect(timer.current.id).toBe('focus-1')
    room.leave()
    expect(room.room).toBeNull()
    room.enter({ id: 3, name: '数学共学' }, 2)
    room.load(9)
    expect(room.room).toBeNull()
    room.load(2)
    expect(room.room).toBeNull()
  } finally {
    wrapper.unmount()
    timer.current = null
    room.leave()
  }
})

it('刷新只能尝试恢复原页面，复制标签页不会自动接管，换号后不展示旧位置', () => {
  const store = useStudyRoomStore()
  const room = { id: 5, name: '模拟考场' }
  const saved = JSON.stringify({ epoch: 12, device: 'previous', room })
  const nav = vi.spyOn(performance, 'getEntriesByType')
  try {
    sessionStorage.setItem('yanshi:co-study:8', saved)
    nav.mockReturnValue([{ type: 'navigate' }])
    store.load(8)
    expect(store.room).toBeNull()
    expect(store.intent).toBeNull()
    store.load(null)
    sessionStorage.setItem('yanshi:co-study:8', saved)
    nav.mockReturnValue([{ type: 'reload' }])
    store.load(8)
    expect(store.epoch).toBe(12)
    expect(store.intent).toEqual({ position_action: 'resume', previous_device_id: 'previous' })
    store.reconcile(
      { positionEpoch: 13, positionAccepted: false, roomId: null, currentRoom: room },
      store.revision,
    )
    expect(store.room).toBeNull()
    expect(store.mirror).toEqual(room)
    expect(store.intent).toBeNull()
    store.load(9)
    expect(store.mirror).toBeNull()
    expect(store.epoch).toBe(0)
    expect(store.notice).toBe('')
  } finally {
    nav.mockRestore()
    store.load(null)
  }
})

it('同一文档重新登录时，服务端残存的原页面位置只能作为只读提示', () => {
  const store = useStudyRoomStore()
  const target = { id: 2, name: '晚自习' }
  store.enter(target, 12)
  store.load(null)
  store.load(12)
  store.reconcile({ positionEpoch: 4, roomId: 2, currentRoom: target }, store.revision)
  expect(store.room).toBeNull()
  expect(store.mirror).toEqual(target)
  expect(store.intent).toBeNull()
  store.load(null)
})
