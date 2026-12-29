// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { activateAccount, db } from '../src/db'
import { useClockStore } from '../src/stores/clock'
import { studyTimeLabel } from '../src/utils/date'
import { useMistakesStore } from '../src/stores/mistakes'
import { useSubjectsStore } from '../src/stores/subjects'
import MistakesView from '../src/views/MistakesView.vue'

const userId = 708
let wrapper

afterEach(async () => {
  wrapper?.unmount()
  await db.delete()
  await activateAccount(null)
})

it('按科目切换错题卡和到期数量，切回全部后恢复总数', async () => {
  await activateAccount(userId)
  const pinia = createPinia()
  setActivePinia(pinia)
  const now = Date.parse('2026-10-29T12:00:00+08:00')
  useClockStore(pinia).now = now

  await db.subjects.bulkAdd([
    { id: 'math', name: '数学', icon: 'sigma', color: '#2563eb', order: 0, archived: 0 },
    { id: 'english', name: '英语', icon: 'book', color: '#16a34a', order: 1, archived: 0 },
  ])
  const fixtures = [
    {
      id: 'math-due',
      subjectId: 'math',
      content: '数学已到期',
      nextReviewAt: now - 1,
      mastered: 0,
    },
    {
      id: 'math-later',
      subjectId: 'math',
      content: '数学未到期',
      nextReviewAt: now + 60000,
      mastered: 0,
    },
    {
      id: 'english-due-1',
      subjectId: 'english',
      content: '英语到期甲',
      nextReviewAt: now - 1,
      mastered: 0,
    },
    {
      id: 'english-due-2',
      subjectId: 'english',
      content: '英语到期乙',
      nextReviewAt: now,
      mastered: 0,
    },
    {
      id: 'english-mastered',
      subjectId: 'english',
      content: '英语旧完成条目',
      nextReviewAt: now - 1,
      mastered: 1,
    },
  ]
  await db.mistakes.bulkAdd(
    fixtures.map((row, index) => ({
      ...row,
      stage: 0,
      createdAt: now - index,
      tags: [],
      images: [],
      answerImages: [],
    })),
  )
  await useSubjectsStore(pinia).load()
  await useMistakesStore(pinia).load()

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/mistakes', component: MistakesView }],
  })
  await router.push('/mistakes')
  wrapper = mount(MistakesView, { global: { plugins: [pinia, router] } })

  function expectCards(dueCount, expectedCards) {
    expect(wrapper.get('.due-num').text()).toBe(`${dueCount} 道待复习`)
    const cards = wrapper.findAll('.mk-card')
    expect(cards).toHaveLength(Object.keys(expectedCards).length)
    expect(
      Object.fromEntries(
        cards.map((card) => [card.get('.mk-content').text(), card.find('.mk-due').exists()]),
      ),
    ).toEqual(expectedCards)
  }

  async function chooseSubject(label) {
    const button = wrapper.findAll('.filter-row button').find((item) => item.text() === label)
    expect(button).toBeDefined()
    await button.trigger('click')
  }

  const math = { 数学已到期: true, 数学未到期: false }
  const english = { 英语到期甲: true, 英语到期乙: true, 英语旧完成条目: false }
  expectCards(3, { ...math, ...english })

  await chooseSubject('数学')
  expectCards(1, math)
  await chooseSubject('英语')
  expectCards(2, english)
  expect(wrapper.get('.mk-ok').text()).toBe('复习周期已完成')
  const reviewFilter = wrapper.get('select[aria-label="复习状态"]')
  const completed = reviewFilter
    .findAll('option')
    .find((option) => option.text() === '复习周期已完成')
  expect(completed).toBeDefined()
  await reviewFilter.setValue(completed.element.value)
  expectCards(2, { 英语旧完成条目: false })
  await wrapper.get('.mk-card').trigger('click')
  expect(wrapper.get('.master-badge').text()).toBe('复习周期已完成')
  expect(wrapper.find('.review-actions').exists()).toBe(false)
  await wrapper.get('button[aria-label="关闭错题详情"]').trigger('click')

  await reviewFilter.setValue('open')
  expectCards(2, { 英语到期甲: true, 英语到期乙: true })
  await reviewFilter.setValue('all')
  await chooseSubject('全部')
  expectCards(3, { ...math, ...english })
})

it.each(['2026-03-08', '2026-11-01'])(
  '纽约夏令时切换日 %s 按北京时间区分逾期、立即到期和今日稍后，按预计时间排序并随时钟移动',
  async (day) => {
    await activateAccount(userId)
    const pinia = createPinia()
    setActivePinia(pinia)
    const now = Date.parse(`${day}T00:01:00+08:00`)
    const tomorrow = Date.parse(`${day}T16:00:00Z`)
    const clock = useClockStore(pinia)
    clock.now = now
    const sample = [
      ['之前', now - 3600000],
      ['到点', now],
      ['午前', Date.parse(`${day}T11:59:00+08:00`)],
      ['快到了', now + 120000],
      ['睡前', tomorrow - 1],
      ['次日', tomorrow],
      ['次日稍后', tomorrow + 60000],
      ['完成', now + 1000, 1],
      ['无排期', null],
      ['无效阶段', now + 500, 0, 8],
    ]
    await db.mistakes.bulkAdd(
      sample.map(([content, nextReviewAt, mastered = 0, stage = 0], index) => ({
        id: 'm' + index,
        content,
        nextReviewAt,
        mastered,
        stage,
        createdAt: now + index,
        subjectId: 'other',
        tags: [],
        images: [],
        answerImages: [],
        history: [],
      })),
    )
    await useMistakesStore(pinia).load()
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/mistakes', component: MistakesView }],
    })
    await router.push('/mistakes')
    wrapper = mount(MistakesView, { global: { plugins: [pinia, router] } })
    const status = wrapper.get('select[aria-label="复习状态"]')
    const titles = () => wrapper.findAll('.mk-content').map((x) => x.text())
    expect(wrapper.get('.due-num').text()).toBe('2 道待复习')
    expect(wrapper.get('.due-cap').text()).toContain('今天稍后 3 道')
    expect(wrapper.get('.due-cap').text()).toContain('00:03')
    await status.setValue('due')
    expect(titles()).toEqual(['之前', '到点'])
    await status.setValue('later')
    expect(titles()).toEqual(['快到了', '午前', '睡前'])
    clock.now = now + 120000
    await wrapper.vm.$nextTick()
    expect(titles()).toEqual(['午前', '睡前'])
    expect(wrapper.get('.due-num').text()).toBe('3 道待复习')
    clock.now = tomorrow
    await wrapper.vm.$nextTick()
    expect(titles()).toEqual(['次日稍后'])
    expect(wrapper.get('.due-num').text()).toBe('6 道待复习')
    expect(wrapper.get('.due-cap').text()).toContain('今天稍后 1 道')
    expect((await db.mistakes.get('m3')).history).toEqual([])
  },
)

it('错因筛选保留历史自定义名称，与科目、关键词和复习状态叠加并可清除', async () => {
  await activateAccount(userId)
  const pinia = createPinia()
  setActivePinia(pinia)
  const now = Date.parse('2026-09-01T10:00:00+08:00')
  useClockStore(pinia).now = now
  await db.subjects.bulkAdd([
    { id: 'math', name: '数学', icon: 'sigma', order: 0, archived: 0 },
    { id: 'english', name: '英语', icon: 'book', order: 1, archived: 0 },
  ])
  await db.mistakes.bulkAdd(
    [
      ['甲', 'math', 'calc', now],
      ['乙', 'math', '历史自定义', now + 1],
      ['丙', 'english', '历史自定义', now],
      ['丁', 'math', '历史自定义', now - 1],
    ].map(([content, subjectId, reason, nextReviewAt], i) => ({
      id: 'r' + i,
      content,
      subjectId,
      reason,
      nextReviewAt,
      stage: 0,
      mastered: 0,
      createdAt: now + i,
      images: [],
      answerImages: [],
      tags: [],
    })),
  )
  await useMistakesStore(pinia).load()
  await useSubjectsStore(pinia).load()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/mistakes', component: MistakesView }],
  })
  await router.push('/mistakes')
  wrapper = mount(MistakesView, { global: { plugins: [pinia, router] } })
  const reason = wrapper.get('select[aria-label="错误原因"]')
  expect(reason.text()).toContain('计算失误')
  await reason.setValue('历史自定义')
  expect(wrapper.get('.due-num').text()).toBe('2 道待复习')
  await wrapper
    .findAll('.filter-row button')
    .find((x) => x.text() === '数学')
    .trigger('click')
  expect(wrapper.get('.due-num').text()).toBe('1 道待复习')
  expect(wrapper.get('.due-cap').text()).toContain('今天稍后 1 道')
  await wrapper.get('select[aria-label="复习状态"]').setValue('later')
  expect(wrapper.get('.mk-content').text()).toBe('乙')
  await wrapper.get('[aria-label="搜索错题"]').setValue('甲')
  await wrapper.get('.ub-clear-filter').trigger('click')
  expect(reason.element.value).toBe('')
  expect(wrapper.findAll('.mk-card')).toHaveLength(4)
  expect(wrapper.get('.due-num').text()).toBe('3 道待复习')
})

it.each([
  ['2026-03-08T01:59:00-05:00', '2026-03-08T03:00:00-04:00', '15:00'],
  ['2026-11-01T01:30:00-04:00', '2026-11-01T01:30:00-05:00', '14:30'],
  ['2026-12-29T14:00:00Z', '2026-12-29T15:00:00Z', '23:00'],
])('同一 UTC 到期时刻仅进入一个队列，跨设备重读保留历史（%s）', async (start, end, label) => {
  await activateAccount(userId)
  const clock = useClockStore()
  const store = useMistakesStore()
  clock.now = Date.parse(start)
  const row = {
    id: 'saved',
    nextReviewAt: Date.parse(end),
    stage: 1,
    mastered: 0,
    sourceDate: '2026-01-02',
    history: [{ date: '2026-01-03', at: Date.parse('2026-01-02T23:00:00Z') }],
  }
  await db.mistakes.add(row)
  await store.load()
  expect(store.dueReview).toEqual([])
  expect(store.laterToday).toEqual([row])
  expect(studyTimeLabel(row.nextReviewAt)).toBe(label)
  clock.now = row.nextReviewAt
  expect(store.dueReview).toEqual([row])
  expect(store.laterToday).toEqual([])
  await store.load(true)
  expect(await db.mistakes.get(row.id)).toEqual(row)
  expect(await db.outbox.count()).toBe(0)
})
