// @vitest-environment happy-dom
// W3：专注与模考——5 分钟微起步 / 3 小时全真模考 / 10 秒专注复盘 / 书桌环境音。
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi, beforeEach } from 'vitest'
import { nextTick } from 'vue'
import FocusView from '../src/features/study/pages/FocusView.vue'
import { useSubjectsStore } from '../src/features/study/stores/subjects'
import { useTimerStore } from '../src/features/study/stores/timer'
import { http } from '../src/platform/http/client'

const mocks = vi.hoisted(() => ({ save: vi.fn(), query: {} }))
vi.mock('../src/features/account/stores/profile', () => ({ useProfileStore: () => ({ save: mocks.save }) }))
vi.mock('vue-router', () => ({
  useRoute: () => ({ query: mocks.query }),
  useRouter: () => ({ push: vi.fn() }),
}))
vi.mock('../src/platform/http/client', () => ({ http: { post: vi.fn() } }))

class MockAudioContext {
  constructor() {
    this.state = 'suspended'
    this.currentTime = 0
    this.sampleRate = 44100
    this.destination = {}
    this.resume = vi.fn(async () => {
      this.state = 'running'
    })
    this.suspend = vi.fn(async () => {
      this.state = 'suspended'
    })
  }
  createBuffer(_channels, length) {
    return { getChannelData: () => new Float32Array(length), duration: length / this.sampleRate }
  }
  createBufferSource() {
    return {
      buffer: null,
      loop: false,
      connect: vi.fn(),
      disconnect: vi.fn(),
      start: vi.fn(),
      stop: vi.fn(),
    }
  }
  createGain() {
    return {
      gain: {
        value: 0,
        setTargetAtTime: vi.fn(),
        setValueAtTime: vi.fn(),
        exponentialRampToValueAtTime: vi.fn(),
      },
      connect: vi.fn(),
      disconnect: vi.fn(),
    }
  }
  createBiquadFilter() {
    return { type: '', frequency: { value: 0 }, connect: vi.fn(), disconnect: vi.fn() }
  }
  createOscillator() {
    return {
      frequency: { value: 0 },
      connect: vi.fn(),
      disconnect: vi.fn(),
      start: vi.fn(),
      stop: vi.fn(),
    }
  }
}

beforeEach(() => {
  mocks.query = {}
  vi.stubGlobal('AudioContext', MockAudioContext)
  http.post.mockResolvedValue({})
})

function setupSubjects() {
  const subjects = useSubjectsStore()
  subjects.list = [
    { id: 's1', name: '数学', color: '#6366f1', icon: 'book', order: 0 },
    { id: 's2', name: '英语', color: '#10b981', icon: 'book', order: 1 },
  ]
  subjects.loaded = true
  return subjects
}

function modeButton(wrapper, text) {
  return wrapper.findAll('.mode-btn').find((b) => b.text().includes(text))
}

function openReview(wrapper, sessionId = 'sess-1') {
  const timer = useTimerStore()
  timer.lastFinished = {
    session: {
      id: sessionId,
      actualSec: 1500,
      subjectId: 's1',
      mode: 'timer',
      plannedMin: 25,
      status: 'done',
    },
    at: Date.now(),
    auto: false,
  }
  return nextTick()
}

it('四种模式切换：微起步显示 05:00、模考显示 3:00:00、心流正向显示 00:00', async () => {
  setupSubjects()
  const wrapper = mount(FocusView)
  try {
    await wrapper.get('.more-toggle').trigger('click')
    await modeButton(wrapper, '5分钟微起步').trigger('click')
    expect(wrapper.get('.clock.tnum').text()).toBe('05:00')
    await modeButton(wrapper, '3小时全真模考').trigger('click')
    expect(wrapper.get('.clock.tnum').text()).toBe('3:00:00')
    await modeButton(wrapper, '心流正向').trigger('click')
    expect(wrapper.get('.clock.tnum').text()).toBe('00:00')
    await modeButton(wrapper, '倒计时').trigger('click')
    expect(wrapper.get('.clock.tnum').text()).toBe('25:00')
  } finally {
    wrapper.unmount()
  }
})

it('微起步开始传 timer/5 分钟，模考开始传 timer/180 分钟，不动原有计时逻辑', async () => {
  setupSubjects()
  const timer = useTimerStore()
  const start = vi.spyOn(timer, 'start').mockResolvedValue(true)
  const wrapper = mount(FocusView)
  try {
    await wrapper.get('.more-toggle').trigger('click')
    await modeButton(wrapper, '5分钟微起步').trigger('click')
    await wrapper.get('.start-btn').trigger('click')
    await flushPromises()
    expect(start).toHaveBeenCalledWith(expect.objectContaining({ mode: 'timer', plannedMin: 5 }))
    await modeButton(wrapper, '3小时全真模考').trigger('click')
    await wrapper.get('.start-btn').trigger('click')
    await flushPromises()
    expect(start).toHaveBeenCalledWith(expect.objectContaining({ mode: 'timer', plannedMin: 180 }))
  } finally {
    wrapper.unmount()
  }
})

it('模考进行中按已过时间显示节奏提示', async () => {
  setupSubjects()
  const timer = useTimerStore()
  timer.current = {
    id: 's-mock',
    subjectId: 's1',
    mode: 'timer',
    plannedMin: 180,
    activityType: '',
    learningContent: '',
    taskId: null,
    startedAt: 0,
    pauseAccum: 0,
    paused: false,
    pausedAt: null,
  }
  timer.now = 30 * 60 * 1000
  const wrapper = mount(FocusView)
  try {
    expect(wrapper.text()).toContain('选择题阶段')
    timer.now = 70 * 60 * 1000
    await nextTick()
    expect(wrapper.text()).toContain('主观题阶段')
    timer.now = 140 * 60 * 1000
    await nextTick()
    expect(wrapper.text()).toContain('作文阶段')
    timer.now = 175 * 60 * 1000
    await nextTick()
    expect(wrapper.text()).toContain('收尾')
  } finally {
    wrapper.unmount()
  }
})

it('普通倒计时不显示模考节奏提示', async () => {
  setupSubjects()
  const timer = useTimerStore()
  timer.current = {
    id: 's-normal',
    subjectId: 's1',
    mode: 'timer',
    plannedMin: 25,
    activityType: '',
    learningContent: '',
    taskId: null,
    startedAt: 0,
    pauseAccum: 0,
    paused: false,
    pausedAt: null,
  }
  timer.now = 10 * 60 * 1000
  const wrapper = mount(FocusView)
  try {
    expect(wrapper.find('.mock-pace').exists()).toBe(false)
  } finally {
    wrapper.unmount()
  }
})

it('完成记录出现时弹复盘，提交调接口，同一记录只弹一次', async () => {
  setupSubjects()
  const wrapper = mount(FocusView)
  try {
    expect(wrapper.text()).not.toContain('10 秒专注复盘')
    await openReview(wrapper)
    await flushPromises()
    expect(wrapper.text()).toContain('10 秒专注复盘')

    await wrapper.findAll('.star-btn')[3].trigger('click')
    await wrapper.find('.review-note').setValue('卡在第三章')
    const submit = wrapper.findAll('button').find((b) => b.text() === '提交复盘')
    await submit.trigger('click')
    await flushPromises()
    expect(http.post).toHaveBeenCalledExactlyOnceWith('/v3/focus-reviews', {
      session_id: 'sess-1',
      rating: 4,
      note: '卡在第三章',
    })
    expect(wrapper.text()).not.toContain('10 秒专注复盘')

    // 同一条完成记录再出现也不重弹
    await openReview(wrapper)
    await flushPromises()
    expect(wrapper.text()).not.toContain('10 秒专注复盘')
  } finally {
    wrapper.unmount()
  }
})

it('复盘在途时只提交一次，明确失败后保留草稿并可重试', async () => {
  setupSubjects()
  let rejectAttempt
  http.post.mockImplementationOnce(
    () =>
      new Promise((_resolve, reject) => {
        rejectAttempt = reject
      }),
  )
  const wrapper = mount(FocusView)
  try {
    await openReview(wrapper, 'review-retry')
    await wrapper.get('button[aria-label="4 星"]').trigger('click')
    await wrapper.get('.review-note').setValue('卡在第三章')
    const submit = wrapper.get('.review-sheet .btn-primary')
    await submit.trigger('click')
    await submit.trigger('click')
    expect(http.post).toHaveBeenCalledTimes(1)
    expect(submit.element.disabled).toBe(true)

    rejectAttempt(new Error('复盘写入被拒绝'))
    await flushPromises()
    expect(submit.element.disabled).toBe(false)
    expect(wrapper.get('button[aria-label="4 星"]').attributes('aria-checked')).toBe('true')
    expect(wrapper.get('.review-note').element.value).toBe('卡在第三章')

    await submit.trigger('click')
    await flushPromises()
    const payload = { session_id: 'review-retry', rating: 4, note: '卡在第三章' }
    expect(http.post.mock.calls).toEqual([
      ['/v3/focus-reviews', payload],
      ['/v3/focus-reviews', payload],
    ])
    expect(wrapper.find('.review-sheet').exists()).toBe(false)
  } finally {
    wrapper.unmount()
  }
})

it('复盘提交中离开再进入时不重复请求，成功后关闭同条复盘', async () => {
  setupSubjects()
  let resolveRequest
  http.post.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        resolveRequest = resolve
      }),
  )
  const first = mount(FocusView)
  await openReview(first, 'same-review')
  await first.get('button[aria-label="4 星"]').trigger('click')
  await first.get('.review-sheet .btn-primary').trigger('click')
  first.unmount()

  const reopened = mount(FocusView)
  try {
    await reopened.get('button[aria-label="5 星"]').trigger('click')
    expect(reopened.get('.review-sheet .btn-primary').element.disabled).toBe(true)
    await reopened.get('.review-sheet .btn-primary').trigger('click')
    expect(http.post).toHaveBeenCalledTimes(1)
    resolveRequest({})
    await flushPromises()
    expect(reopened.find('.review-sheet').exists()).toBe(false)
  } finally {
    reopened.unmount()
  }
})

it('旧复盘的成功响应不会关闭后来打开的复盘', async () => {
  setupSubjects()
  let confirmOldReview
  http.post.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        confirmOldReview = resolve
      }),
  )
  const wrapper = mount(FocusView)
  try {
    await openReview(wrapper, 'older-review')
    await wrapper.get('button[aria-label="3 星"]').trigger('click')
    await wrapper.get('.review-sheet .btn-primary').trigger('click')
    await wrapper.get('button[aria-label="跳过复盘"]').trigger('click')

    await openReview(wrapper, 'newer-review')
    await wrapper.get('button[aria-label="5 星"]').trigger('click')
    confirmOldReview({})
    await flushPromises()
    expect(wrapper.get('.review-sheet .btn-primary').element.disabled).toBe(false)
    await wrapper.get('.review-sheet .btn-primary').trigger('click')
    await flushPromises()
    expect(http.post.mock.calls.map(([, payload]) => payload.session_id)).toEqual([
      'older-review',
      'newer-review',
    ])
    expect(wrapper.find('.review-sheet').exists()).toBe(false)
  } finally {
    wrapper.unmount()
  }
})

it('复盘可跳过，不调接口', async () => {
  setupSubjects()
  const wrapper = mount(FocusView)
  try {
    await openReview(wrapper)
    await flushPromises()
    expect(wrapper.text()).toContain('10 秒专注复盘')
    const skip = wrapper.findAll('button').find((b) => b.text() === '跳过')
    await skip.trigger('click')
    await flushPromises()
    expect(http.post).not.toHaveBeenCalled()
    expect(wrapper.text()).not.toContain('10 秒专注复盘')
  } finally {
    wrapper.unmount()
  }
})

it('环境音：点预设开始播放，音量可调，再点停止', async () => {
  setupSubjects()
  const wrapper = mount(FocusView)
  try {
    const card = wrapper.get('.ambient-card')
    expect(card.text()).toContain('图书馆微雨')
    expect(card.text()).toContain('已停止')
    const rain = card.findAll('.pill').find((b) => b.text().includes('图书馆微雨'))
    await rain.trigger('click')
    await flushPromises()
    expect(card.text()).toContain('正在播放：图书馆微雨')

    const slider = card.find('input[type="range"]')
    await slider.setValue('80')
    expect(card.text()).toContain('80%')

    const stop = card.findAll('button').find((b) => b.text() === '停止')
    await stop.trigger('click')
    await flushPromises()
    expect(card.text()).toContain('已停止')
  } finally {
    wrapper.unmount()
  }
})

it('环境音白噪音与篝火预设可切换播放', async () => {
  setupSubjects()
  const wrapper = mount(FocusView)
  try {
    const card = wrapper.get('.ambient-card')
    const white = card.findAll('.pill').find((b) => b.text().includes('白噪音'))
    await white.trigger('click')
    await flushPromises()
    expect(card.text()).toContain('正在播放：白噪音')
    const fire = card.findAll('.pill').find((b) => b.text().includes('篝火'))
    await fire.trigger('click')
    await flushPromises()
    expect(card.text()).toContain('正在播放：篝火')
    await fire.trigger('click')
    await flushPromises()
    expect(card.text()).toContain('已停止')
  } finally {
    wrapper.unmount()
  }
})
