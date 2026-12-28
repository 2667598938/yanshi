// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, it, expect, vi } from 'vitest'
import { http } from '../src/platform/http/client'
import ClozeView from '../src/features/study/pages/ClozeView.vue'
import CardPractice from '../src/features/study/components/CardPractice.vue'

vi.mock('../src/shared/composables/useConfirm', () => ({ askConfirm: async () => true }))
vi.mock('../src/platform/http/client', () => ({ http: { get: vi.fn(), post: vi.fn() } }))
const card = { id: 99, version: 2, created_at: '2026-08-01T00:00:00Z' }
const viewState = {
  ...card,
  parts: [
    { id: 'one', answer: '第一空参考' },
    { id: 'two', answer: '第二空参考' },
  ],
  schedule: { due_at: 1000, occurrence: 'ab'.repeat(16) },
  server_time: 1000,
  last: null,
}
let view
const click = async (name) =>
  view
    .findAll('button')
    .find((b) => b.text() === name)
    .trigger('click')
async function open() {
  view = mount(CardPractice, { props: { card } })
  await flushPromises()
}
beforeEach(() => {
  vi.resetAllMocks()
  http.get.mockResolvedValue(structuredClone(viewState))
})
afterEach(() => view?.unmount())

it('逐项提示与跳过分记，未选择自评不能提交，重复点击只发送一次', async () => {
  await open()
  expect(view.text()).not.toContain('第一空参考')
  await click('提交到期复习')
  expect(http.post).not.toHaveBeenCalled()
  http.post.mockResolvedValueOnce({
    occurrence: viewState.schedule.occurrence,
    aids: { one: 'hint' },
  })
  await click('字数提示')
  await flushPromises()
  expect(http.post.mock.calls[0][1].aid).toBe('hint')
  http.post.mockClear()
  const fields = view.findAll('fieldset')
  await fields[0].get('textarea').setValue('自己的答案')
  await fields[0].get('select').setValue('remembered')
  await fields[1].get('select').setValue('skipped')
  http.post.mockImplementation(() => new Promise(() => {}))
  // 同一渲染帧连点。下一帧已经改为禁用的重试按钮。
  await Promise.all([click('提交到期复习'), click('提交到期复习')])
  expect(view.get('.card-practice button').element.disabled).toBe(true)
  expect(http.post).toHaveBeenCalledTimes(1)
  expect(http.post.mock.calls[0][1]).toMatchObject({
    mode: 'scheduled',
    occurrence: viewState.schedule.occurrence,
    parts: [
      { id: 'one', answer: '自己的答案', aid: 'hint', grade: 'remembered' },
      { id: 'two', answer: '', aid: 'none', grade: 'skipped' },
    ],
  })
})
it('查看整卡后即使重新隐藏也不能把本次作答标为独立，重试复用命令', async () => {
  await open()
  await view.setProps({ seen: true })
  await view.setProps({ seen: false })
  for (const f of view.findAll('fieldset')) {
    await f.get('textarea').setValue('自评')
    await f.get('select').setValue('remembered')
  }
  http.post.mockRejectedValue(new Error('未确认'))
  await click('记录自由练习')
  await flushPromises()
  await click('重试同一次提交')
  expect(http.post.mock.calls[0][1]).toEqual(http.post.mock.calls[1][1])
  const data = http.post.mock.calls[0][1]
  expect(data.occurrence).toBeNull()
  expect(data.parts.map((x) => x.aid)).toEqual(['revealed', 'revealed'])
})
it('同编号换版或重建时拒绝显示另一版的答题区域', async () => {
  http.get.mockResolvedValue({ ...viewState, created_at: '新对象' })
  await open()
  expect(view.get('[role=alert]').text()).toContain('版本已变化')
  expect(view.find('fieldset').exists()).toBe(false)
})

it('到期时先记录辅助，未收到确认不揭示答案，回查只提示证据', async () => {
  await open()
  http.post.mockRejectedValueOnce(new Error('未确认'))
  await click('揭示本项')
  await flushPromises()
  expect(http.post).toHaveBeenCalledWith('/v3/cloze-cards/99/practice/aid', {
    version: card.version,
    created_at: card.created_at,
    occurrence: viewState.schedule.occurrence,
    id: 'one',
    aid: 'revealed',
  })
  expect(view.text()).not.toContain('第一空参考')
  http.get.mockResolvedValueOnce({ ...viewState, occurrence_aids: { one: 'revealed' } })
  await click('回查记录')
  await flushPromises()
  expect(view.text()).toContain('本轮已揭示')
  expect(view.text()).not.toContain('第一空参考')
})

it('回查不能把本机旧作答自动绑定到另一台设备推进后的新轮次', async () => {
  await open()
  await view.get('textarea').setValue('旧作答')
  http.get.mockResolvedValueOnce({
    ...viewState,
    schedule: { ...viewState.schedule, occurrence: 'cc'.repeat(16) },
  })
  await click('回查记录')
  await flushPromises()
  expect(view.get('[role=alert]').text()).toContain('轮次已变化')
  expect(view.get('textarea').element.value).toBe('旧作答')
  expect(view.text()).not.toContain('提交到期复习')
})

it('页面在到期前打开，停留至到期后揭示仍以服务端轮次为准', async () => {
  http.get.mockResolvedValueOnce({ ...structuredClone(viewState), server_time: 990 })
  await open()
  http.post.mockResolvedValueOnce({
    occurrence: viewState.schedule.occurrence,
    server_time: 1001,
    aids: { one: 'revealed' },
  })
  await click('揭示本项')
  await flushPromises()
  expect(http.post).toHaveBeenCalledTimes(1)
  expect(view.text()).toContain('本轮已揭示')
  expect(view.text()).toContain('提交到期复习')
})

it('背诵卡自定义周期先校验递增分钟数，再确认，回读策略版本', async () => {
  http.get.mockResolvedValueOnce({
    ...viewState,
    schedule: null,
    presets: {
      fixed: { kind: 'fixed', version: 1, minutes: [5, 30] },
      graded: { kind: 'graded', version: 1, minutes: [1440, 4320] },
    },
  })
  await open()
  await view.get('[aria-label="本版复习策略"]').setValue('custom')
  const input = view.get('[aria-label="自定义间隔分钟数"]')
  await input.setValue('5,5')
  await click('加入自定义复习')
  expect(view.text()).toContain('递增')
  expect(http.post).not.toHaveBeenCalled()
  await input.setValue('2，9')
  const policy = { version: 1, kind: 'custom', minutes: [2, 9] }
  http.post.mockResolvedValueOnce({ ...viewState.schedule, policy: { ...policy, cycle: 1 } })
  await click('加入自定义复习')
  await flushPromises()
  expect(http.post).toHaveBeenCalledWith('/v3/cloze-cards/99/practice/enroll', {
    version: 2,
    created_at: card.created_at,
    confirmed: true,
    rule: 'all_independent',
    policy,
  })
  expect(view.text()).toContain('自定义 · 版本 1')
  expect(view.text()).toContain('2、9 分钟')
})

it('暂停后不允许到期提交，恢复同一轮，延期绑定当前修订并保留草稿', async () => {
  const active = { ...viewState.schedule, revision: 0, paused: false, scheduled_at: 1000 }
  const paused = { ...active, paused: true, revision: 1, due_at: null }
  http.get.mockResolvedValueOnce({ ...viewState, schedule: active })
  http.post
    .mockResolvedValueOnce({ schedule: paused, server_time: 1200 })
    .mockResolvedValueOnce({ schedule: { ...active, revision: 2 }, server_time: 1300 })
    .mockResolvedValueOnce({
      schedule: { ...active, revision: 3, due_at: 86401300, original_due_at: 1000 },
      server_time: 1400,
    })
  await open()
  await view.get('textarea').setValue('未提交的草稿')
  await click('暂停复习')
  await flushPromises()
  expect(view.text()).toContain('已暂停')
  expect(view.text()).not.toContain('提交到期复习')
  await click('恢复复习')
  await flushPromises()
  expect(view.text()).toContain('提交到期复习')
  await click('延期一天')
  await flushPromises()
  expect(http.post).toHaveBeenLastCalledWith('/v3/cloze-cards/99/practice/schedule', {
    created_at: card.created_at,
    version: 2,
    occurrence: active.occurrence,
    revision: 2,
    action: 'defer',
    due_at: 86401300,
  })
  expect(view.get('textarea').element.value).toBe('未提交的草稿')
  expect(view.text()).not.toContain('提交到期复习')
})

it('暂停期间仍能看到原轮次已揭示的提示，不能提交到期复习', async () => {
  http.get.mockResolvedValueOnce({
    ...viewState,
    schedule: { ...viewState.schedule, paused: true, due_at: null, aids_from: 1000 },
    occurrence_aids: { one: 'revealed' },
  })
  await open()
  expect(view.text()).toContain('本轮已揭示')
  expect(view.text()).not.toContain('提交到期复习')
})

const completed = {
  ...viewState,
  schedule: {
    occurrence: null,
    complete: true,
    policy: { kind: 'custom', version: 1, cycle: 2, minutes: [1] },
  },
  presets: { fixed: { kind: 'fixed', version: 1, minutes: [5, 30] } },
}

it('按完成的周期确认重开，丢回执重试后自由练习绑定新轮次', async () => {
  http.get.mockResolvedValueOnce(structuredClone(completed))
  await open()
  expect(view.text()).toContain('重新加入固定间隔复习')
  const policy = completed.presets.fixed
  http.post.mockRejectedValueOnce(new Error('未收到回执'))
  await click('重新加入固定间隔复习')
  await flushPromises()
  expect(view.get('[role=alert]').text()).toContain('请回查')
  http.post.mockResolvedValueOnce({
    ...viewState.schedule,
    policy: { ...policy, cycle: 3 },
  })
  await click('重新加入固定间隔复习')
  await flushPromises()
  expect(http.post).toHaveBeenCalledWith('/v3/cloze-cards/99/practice/enroll', {
    version: 2,
    created_at: card.created_at,
    confirmed: true,
    rule: 'all_independent',
    completed_cycle: 2,
    policy,
  })
  expect(http.post.mock.calls[0]).toEqual(http.post.mock.calls[1])
  expect(view.text()).toContain('第 3 个周期')
  expect(view.text()).not.toContain('重新加入')
  for (const f of view.findAll('fieldset')) {
    await f.get('textarea').setValue('自评')
    await f.get('select').setValue('remembered')
  }
  http.post.mockRejectedValueOnce(new Error('未确认'))
  await click('记录自由练习')
  await flushPromises()
  expect(http.post.mock.calls.at(-1)[1].practice_occurrence).toBe(viewState.schedule.occurrence)
})

it('已有自由练习草稿时禁止直接带入新周期', async () => {
  http.get.mockResolvedValueOnce(structuredClone(completed))
  await open()
  await view.get('textarea').setValue('上一周期未提交')
  await click('重新加入固定间隔复习')
  expect(http.post).not.toHaveBeenCalled()
  expect(view.get('textarea').element.value).toBe('上一周期未提交')
  expect(view.text()).toContain('请先记录自由练习')
})

it('重开隐藏整卡旧答案，迟到的揭示回执不能跨入新周期', async () => {
  const item = { ...card, front: '题面', answer: '整卡答案', practice_occurrence: null }
  http.get.mockResolvedValueOnce([item]).mockResolvedValueOnce(structuredClone(completed))
  view = mount(ClozeView)
  await flushPromises()
  await click('逐项作答')
  await flushPromises()
  http.post.mockResolvedValueOnce({ confirmed: [item.id] })
  await click('揭示答案')
  await flushPromises()
  expect(view.text()).toContain('第一空参考')
  await click('隐藏答案')
  let finish
  http.post.mockImplementationOnce(() => new Promise((resolve) => (finish = resolve)))
  await click('揭示答案')
  await flushPromises()
  const renewed = { ...viewState.schedule, policy: { ...completed.presets.fixed, cycle: 3 } }
  http.post.mockResolvedValueOnce(renewed)
  await click('重新加入固定间隔复习')
  await flushPromises()
  finish({ confirmed: [item.id] })
  await flushPromises()
  expect(view.text()).not.toContain('整卡答案')
  expect(view.text()).not.toContain('第一空参考')
  http.post.mockResolvedValueOnce({ confirmed: [item.id] })
  await click('揭示答案')
  await flushPromises()
  expect(http.post).toHaveBeenLastCalledWith('/v3/cloze-cards/reveal', {
    cards: [{ ...card, practice_occurrence: renewed.occurrence }],
  })
  expect(view.text()).toContain('整卡答案')
})

it('已完成的自由练习携带周期，旧页被拒后保留作答', async () => {
  http.get.mockResolvedValueOnce(structuredClone(completed))
  await open()
  for (const f of view.findAll('fieldset').filter((field) => field.find('textarea').exists())) {
    await f.get('textarea').setValue('原周期草稿')
    await f.get('select').setValue('remembered')
  }
  http.post.mockRejectedValueOnce(Object.assign(new Error('复习周期已变化'), { status: 409 }))
  await click('记录自由练习')
  await flushPromises()
  expect(http.post.mock.calls.at(-1)[1].practice_occurrence).toBe('completed-2')
  expect(view.get('textarea').element.value).toBe('原周期草稿')
})

it('新增卡片明确携带未排期状态，异端已加入首轮时不能揭示', async () => {
  http.get.mockResolvedValueOnce([])
  view = mount(ClozeView)
  await flushPromises()
  const saved = { ...card, version: 1, front: '新卡题面', answer: '新卡答案' }
  http.post.mockResolvedValueOnce(saved)
  await view.get('.form-card textarea').setValue(saved.front)
  await view.get('.form-card input').setValue(saved.answer)
  await click('新增卡片')
  await flushPromises()
  http.post.mockRejectedValueOnce(new Error('复习轮次已变化'))
  await click('揭示答案')
  await flushPromises()
  expect(JSON.parse(JSON.stringify(http.post.mock.calls.at(-1)[1])).cards[0]).toMatchObject({
    id: saved.id,
    practice_occurrence: null,
  })
  expect(view.text()).toContain('复习轮次已变化')
  expect(view.text()).not.toContain(saved.answer)
  http.post.mockResolvedValueOnce({ confirmed: [saved.id] })
  await click('揭示答案')
  await flushPromises()
  expect(view.text()).toContain(saved.answer)
})

it('异端已结束本次重开的周期，重试回执仍按已结束周期通知列表', async () => {
  http.get.mockResolvedValueOnce(structuredClone(completed))
  await open()
  http.post.mockResolvedValueOnce({
    ...completed.schedule,
    policy: { ...completed.presets.fixed, cycle: 3 },
  })
  await click('重新加入固定间隔复习')
  await flushPromises()
  expect(view.emitted('occurrence').at(-1)).toEqual(['completed-3'])
})
