// @vitest-environment happy-dom
import { afterEach, expect, it, vi } from 'vitest'
import { mount, RouterLinkStub } from '@vue/test-utils'
import { effectScope, nextTick, ref } from 'vue'
import { getActivePinia } from 'pinia'
import AchievementWall from '../src/components/achievements/AchievementWall.vue'
import {
  amount,
  collectAchievements,
  recentEntries,
} from '../src/components/achievements/collection'
import { createPile, mountPile } from '../src/components/achievements/pile'
import { useTilt } from '../src/components/achievements/useTilt'
import { useTimerStore } from '../src/stores/timer'
import { useTasksStore } from '../src/stores/tasks'
import { useClockStore } from '../src/stores/clock'
import { useSubjectsStore } from '../src/stores/subjects'

const date = '2026-12-13'
const session = {
  id: 'one',
  date,
  status: 'done',
  mode: 'timer',
  actualSec: 1500,
  plannedMin: 25,
  subjectId: 'math',
  startedAt: Date.parse(date + 'T07:05:00+08:00'),
}
function collect(rows, tasks = []) {
  useClockStore().today = date
  const timer = useTimerStore()
  timer.sessions = rows
  return Object.fromEntries(collectAchievements(timer, tasks, date).map((item) => [item.id, item]))
}

it('番茄、连续天数、有效时长与个人名片一致，冲突、校验问题和未完成任务不计入', () => {
  const wall = collect(
    [
      session,
      { ...session, id: 'quit', status: 'quit', actualSec: 120 },
      { ...session, id: 'early', actualSec: 600 },
      { ...session, id: 'free', mode: 'stopwatch', actualSec: 900 },
      { ...session, id: 'conflict', conflict_flag: true },
      { ...session, id: 'invalid', validation_issue: '无效' },
      { id: 'legacy', date: '2026-12-12', status: 'done', actualSec: 300 },
    ],
    [
      { id: 't1', done: 0 },
      { id: 't2', done: 1, title: '真题精读' },
    ],
  )
  expect(Object.keys(wall)).toHaveLength(16)
  expect(wall.tomato.records.map((r) => r.id)).toEqual(['one', 'legacy'])
  expect(wall.tomato.count).toBe(useTimerStore().totalCount)
  expect(wall.flame.count).toBe(2)
  expect(wall.watch.count).toBe(1)
  expect(wall.cat.count).toBe(3420)
  expect(amount(wall.cat)).toBe('57 分钟')
  expect(wall.books.count).toBe(1)
  expect(wall.seed.count).toBe(4)
})

it('晨间和晚间按北京时间的开始时刻判断，复用活动和科目记录', () => {
  const rows = ['04:59', '05:00', '08:59', '09:00', '18:59', '19:00', '23:59'].map((time, i) => ({
    ...session,
    id: String(i),
    startedAt: Date.parse(date + 'T' + time + ':00+08:00'),
    actualSec: i === 0 ? 2700 : 1500,
    taskId: i === 0 ? 't' : null,
    subjectId: i < 3 ? 'math' : 'cs',
    activityType: ['listen', 'practice', 'review', 'recite'][i],
  }))
  const wall = collect(rows)
  expect(wall.sun.records.map((s) => s.id)).toEqual(['1', '2'])
  expect(wall.moon.records.map((s) => s.id)).toEqual(['5', '6'])
  expect(wall.cap.count).toBe(2)
  expect(wall.calendar.count).toBe(1)
  for (const id of ['cup', 'target', 'pencil', 'headphones', 'star', 'book'])
    expect(wall[id].count).toBe(1)
  const entries = recentEntries(wall.cap, (id) => id)
  expect(entries.map((row) => row.title)).toEqual(['cs', 'math'])
  expect(entries[0].date).toBe(date + ' 23:59')
  expect(recentEntries(wall.tomato, (id) => id)).toHaveLength(5)
  expect(useTimerStore().sessions.map((r) => r.id)).toEqual(rows.map((r) => r.id))
})

it('今日没打卡时从昨天算，明细每个连续日期只取一次，断档前的记录不混入', () => {
  const wall = collect(
    ['2026-12-08', '2026-12-11', '2026-12-12', '2026-12-12'].map((d, i) => ({
      ...session,
      date: d,
      id: String(i),
      startedAt: Date.parse(d + 'T08:00:00+08:00'),
    })),
  )
  expect(wall.flame.count).toBe(2)
  expect(recentEntries(wall.flame, (id) => id).map((row) => row.date)).toEqual([
    '2026-12-12 08:00',
    '2026-12-11 08:00',
  ])
  expect(wall.calendar.count).toBe(3)
})

let wrapper
afterEach(() => wrapper?.unmount())
it('空墙不伪造数据，点按可查看解锁条件，任务与计时变化实时更新已开的详情', async () => {
  const tasks = useTasksStore()
  const timer = useTimerStore()
  useSubjectsStore().list = [{ id: 'math', name: '数学' }]
  wrapper = mount(AchievementWall, {
    attachTo: document.body,
    global: { plugins: [getActivePinia()], stubs: { RouterLink: RouterLinkStub } },
  })
  expect(wrapper.findAll('[data-sticker]')).toHaveLength(16)
  expect(wrapper.findAll('[data-confetti][aria-hidden=true]')).toHaveLength(6)
  expect(wrapper.get('.collection-strip').text()).toContain('0 / 16')
  expect(wrapper.find('.multiple').exists()).toBe(false)
  await wrapper.get('[data-sticker=tomato]').trigger('click')
  expect(wrapper.get('dialog .condition').text()).toContain('倒计时')
  expect(wrapper.findComponent(RouterLinkStub).props('to')).toBe('/focus')
  timer.sessions = [session]
  await nextTick()
  expect(wrapper.get('dialog').text()).toContain('数学')
  expect(wrapper.get('dialog').text()).toContain('25 分钟')
  expect(wrapper.get('.featured .multiple').text()).toBe('×1')
  expect(wrapper.findComponent(RouterLinkStub).props('to')).toBe('/stats')
  await wrapper.get('.close-detail').trigger('click')
  await vi.waitFor(() => expect(wrapper.find('dialog').exists()).toBe(false))
  tasks.list = [{ id: 't', done: 1, title: '刷题一组', doneAt: session.startedAt }]
  await wrapper.get('[data-sticker=books]').trigger('click')
  expect(wrapper.get('dialog').text()).toContain('刷题一组')
  expect(wrapper.findComponent(RouterLinkStub).props('to')).toBe('/tasks')
  tasks.list = []
  await nextTick()
  expect(wrapper.get('dialog').text()).not.toContain('刷题一组')
  expect(wrapper.get('dialog').text()).toContain('待点亮')
})

it.each([
  [268, 176],
  [348, 182],
  [538, 234],
])('宽 %i 的碰撞区内，大贴纸带动小贴纸，释放后回落且数字朝上', (w, h) => {
  const p = createPile(w, h, 16, 0, 6)
  expect(p.bodies).toHaveLength(22)
  for (let t = 0; t < 120; t++) p.update()
  const start = p.bodies.slice(1, 16).map((b) => ({ ...b.position }))
  for (let t = 0; t < 45; t++) p.update({ index: 0, x: w - 54, y: h - 54 })
  const large = p.bodies[0]
  expect(large.position.x).toBeGreaterThan(w * 0.6)
  expect(
    p.bodies
      .slice(1, 16)
      .some(({ position }, i) => Math.hypot(position.x - start[i].x, position.y - start[i].y) > 10),
  ).toBe(true)
  for (let t = 0; t < 45; t++) p.update({ index: 0, x: w - 55, y: 45 })
  const lifted = large.position.y
  for (let t = 0; t < 140; t++) p.update()
  expect(large.position.y).toBeGreaterThan(lifted + 5)
  expect(large.angle).toBe(0)
  for (const {
    position: { x, y },
    circleRadius: r,
  } of p.bodies) {
    expect(x).toBeGreaterThanOrEqual(r - 2)
    expect(x).toBeLessThanOrEqual(w - r + 2)
    expect(y).toBeGreaterThanOrEqual(r - 2)
    expect(y).toBeLessThanOrEqual(h - r + 2)
  }
})

it('拖动和取消不触发轻点，键盘仍能打开详情，隐藏与离开时取消动画', () => {
  const stage = document.createElement('div')
  const button = document.createElement('button')
  button.dataset.sticker = 'one'
  button.setPointerCapture = vi.fn()
  stage.append(button)
  Object.defineProperties(stage, { clientWidth: { value: 320 }, clientHeight: { value: 180 } })
  const cancel = vi.spyOn(window, 'cancelAnimationFrame')
  const scene = mountPile(stage, 0, true)
  const e = { pointerId: 1, button: 0, isPrimary: true, clientX: 70, clientY: 60, timeStamp: 10 }
  scene.start(e, 0)
  scene.move({ ...e, clientX: 90, timeStamp: 40 })
  scene.end({ ...e, type: 'pointerup', timeStamp: 41 })
  expect(scene.allowClick({ detail: 1 })).toBe(false)
  expect(scene.allowClick({ detail: 0 })).toBe(true)
  scene.start(e, 0)
  scene.end({ ...e, type: 'pointercancel' })
  expect(scene.allowClick({ detail: 1 })).toBe(false)
  scene.start(e, 0)
  scene.move({ ...e, clientX: 73 })
  scene.end({ ...e, type: 'pointerup' })
  expect(scene.allowClick({ detail: 1 })).toBe(true)
  scene.setPlaying(false)
  expect(cancel).toHaveBeenCalled()
  scene.destroy()
})

it('旧计时缺失日期或时间证据时，不虚构时间段，也不影响已完成的番茄', () => {
  const wall = collect([{ id: 'old', status: 'done', mode: 'timer', actualSec: 300 }, session])
  expect(wall.tomato.count).toBe(2)
  expect(wall.calendar.count).toBe(1)
  expect(wall.sun.count).toBe(1)
  expect(wall.moon.count).toBe(0)
  const list = recentEntries(wall.tomato, () => '未分类')
  expect(list.map((x) => x.date)).toEqual([date + ' 07:05', ''])
})

it('重力只在明确开启并获得授权后生效，遮挡或离开时解绑方向监听', async () => {
  const ask = vi.fn().mockResolvedValueOnce('denied').mockResolvedValue('granted')
  vi.stubGlobal('DeviceOrientationEvent', { requestPermission: ask })
  vi.stubGlobal('isSecureContext', true)
  vi.stubGlobal('matchMedia', () => ({ matches: true }))
  const moving = ref(true)
  const set = vi.fn()
  const scope = effectScope()
  const tilt = scope.run(() => useTilt(moving, set))
  const tiltRight = () =>
    window.dispatchEvent(Object.assign(new Event('deviceorientation'), { gamma: 18, beta: 0 }))
  try {
    expect(ask).not.toHaveBeenCalled()
    await tilt.toggle()
    tiltRight()
    expect(set).not.toHaveBeenCalled()
    await tilt.toggle()
    await nextTick()
    tiltRight()
    expect(set).toHaveBeenLastCalledWith(0.5)
    moving.value = false
    await nextTick()
    tiltRight()
    expect(set).toHaveBeenLastCalledWith(0)
    moving.value = true
    await nextTick()
    tiltRight()
    expect(set).toHaveBeenLastCalledWith(0.5)
  } finally {
    scope.stop()
  }
  tiltRight()
  expect(set).toHaveBeenLastCalledWith(0)
})

// happy-dom 没有排版引擎。给真实碰撞区提供尺寸，手势仍从组件的 DOM 入口分发。
async function mountInteractiveWall({ touch = false, reduced = false } = {}) {
  vi.stubGlobal('IntersectionObserver', undefined)
  vi.stubGlobal('matchMedia', (query) => ({
    matches:
      query === '(pointer: coarse)'
        ? touch
        : query === '(prefers-reduced-motion: reduce)' && reduced,
  }))
  vi.stubGlobal(
    'ResizeObserver',
    class {
      constructor(layout) {
        this.layout = layout
      }
      observe(stage) {
        Object.defineProperties(stage, {
          clientWidth: { value: touch ? 348 : 538 },
          clientHeight: { value: touch ? 182 : 234 },
        })
        this.layout()
      }
      disconnect() {}
    },
  )
  wrapper = mount(AchievementWall, {
    attachTo: document.body,
    global: { plugins: [getActivePinia()], stubs: { RouterLink: RouterLinkStub } },
  })
  await nextTick()
  return wrapper.get('[data-sticker=tomato]')
}

async function pointer(target, type, y, pointerType = 'touch') {
  const el = target.element
  if (type === 'pointerdown') el.setPointerCapture = vi.fn()
  el.dispatchEvent(
    new PointerEvent(type, {
      bubbles: true,
      pointerId: 7,
      isPrimary: true,
      button: 0,
      clientX: 100,
      clientY: y,
      pointerType,
    }),
  )
  await nextTick()
}

it.each(['mouse', 'touch'])('%s 拖拽释放不误开详情，下一次轻点可打开并暂停碰撞', async (kind) => {
  const sticker = await mountInteractiveWall({ touch: kind === 'touch' })
  const pile = wrapper.get('.pile')
  expect(pile.classes()).toContain('playable')
  await pointer(sticker, 'pointerdown', 100, kind)
  await pointer(sticker, 'pointermove', 55, kind)
  expect(sticker.classes()).toContain('held')
  await pointer(sticker, 'pointerup', 55, kind)
  await sticker.trigger('click', { detail: 1 })
  expect(sticker.classes()).not.toContain('held')
  expect(wrapper.find('dialog').exists()).toBe(false)
  await pointer(sticker, 'pointerdown', 55, kind)
  await pointer(sticker, 'pointerup', 56, kind)
  await sticker.trigger('click', { detail: 1 })
  expect(wrapper.get('dialog').attributes('aria-label')).toBe('番茄收藏家')
  expect(pile.classes()).not.toContain('playable')
})

it('桌面键盘激活显示最近五条记录，Esc 关闭后可再次打开', async () => {
  useTimerStore().sessions = Array.from({ length: 6 }, (_, i) => ({
    ...session,
    id: String(i),
    startedAt: session.startedAt + i * 1800000,
    learningContent: '专注' + i,
  }))
  const sticker = await mountInteractiveWall()
  await sticker.trigger('click', { detail: 0 })
  expect(wrapper.findAll('.entries strong').map((el) => el.text())).toEqual([
    '专注5',
    '专注4',
    '专注3',
    '专注2',
    '专注1',
  ])
  expect(wrapper.findComponent(RouterLinkStub).props('to')).toBe('/stats')
  await wrapper.get('dialog').trigger('cancel')
  expect(wrapper.find('dialog').exists()).toBe(false)
  expect(wrapper.get('.pile').classes()).toContain('playable')
  await wrapper.get('[data-sticker=books]').trigger('click', { detail: 0 })
  expect(wrapper.findComponent(RouterLinkStub).props('to')).toBe('/tasks')
})

it('移动端短滑和系统取消复位面板，长下滑才关闭并恢复拖动', async () => {
  const sticker = await mountInteractiveWall({ touch: true })
  await sticker.trigger('click')
  const head = wrapper.get('.detail-head')
  const dialog = wrapper.get('dialog').element
  for (const [event, distance] of [
    ['pointerup', 35],
    ['pointercancel', 90],
  ]) {
    await pointer(head, 'pointerdown', 100)
    await pointer(head, 'pointermove', 100 + distance)
    expect(dialog.style.translate).toContain(distance + 'px')
    await pointer(head, event, 100 + distance)
    expect(dialog.style.translate).toBe('')
    expect(wrapper.get('dialog').element).toBe(dialog)
  }
  await pointer(head, 'pointerdown', 100)
  await pointer(head, 'pointermove', 180)
  await pointer(head, 'pointerup', 180)
  expect(wrapper.find('dialog').exists()).toBe(false)
  expect(wrapper.get('.pile').classes()).toContain('playable')
})

it('减少动态效果时仍可点按贴纸、查看条件与跳转，隐藏运动控制', async () => {
  const sticker = await mountInteractiveWall({ touch: true, reduced: true })
  expect(wrapper.get('.pile').classes()).not.toContain('playable')
  expect(wrapper.get('.motion-controls').isVisible()).toBe(false)
  await pointer(sticker, 'pointerdown', 100)
  await pointer(sticker, 'pointerup', 100)
  await sticker.trigger('click', { detail: 1 })
  expect(wrapper.get('.condition').text()).toContain('倒计时')
  expect(wrapper.findComponent(RouterLinkStub).props('to')).toBe('/focus')
  await wrapper.get('.close-detail').trigger('click')
  expect(wrapper.find('dialog').exists()).toBe(false)
  expect(wrapper.get('.pile').classes()).not.toContain('playable')
})

it('手机倾斜只在点按后申请权限，拒绝时可继续操作，重试成功可手动关闭', async () => {
  const permission = Promise.withResolvers()
  const requestPermission = vi
    .fn()
    .mockReturnValueOnce(permission.promise)
    .mockResolvedValue('granted')
  vi.stubGlobal('DeviceOrientationEvent', { requestPermission })
  vi.stubGlobal('isSecureContext', true)
  const sticker = await mountInteractiveWall({ touch: true })
  const tilt = wrapper.get('.tilt')
  expect(requestPermission).not.toHaveBeenCalled()
  await tilt.trigger('click')
  expect(tilt.element.disabled).toBe(true)
  permission.resolve('denied')
  await vi.waitFor(() => expect(tilt.element.disabled).toBe(false))
  expect(tilt.attributes('aria-pressed')).toBe('false')
  await sticker.trigger('click')
  expect(wrapper.get('.condition').text()).toContain('倒计时')
  await wrapper.get('.close-detail').trigger('click')
  await tilt.trigger('click')
  await nextTick()
  expect(tilt.attributes('aria-pressed')).toBe('true')
  await tilt.trigger('click')
  expect(tilt.attributes('aria-pressed')).toBe('false')
  expect(requestPermission).toHaveBeenCalledTimes(2)
})
