// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { activateAccount, db } from '../src/db'
import { useClockStore } from '../src/stores/clock'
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
  // 清除空结果的三个筛选，只恢复列表；不变更题目或复习状态。
  await chooseSubject('数学')
  await reviewFilter.setValue('completed')
  const search = wrapper.get('input[aria-label="搜索错题"]')
  await search.setValue('无匹配的标签')
  expect(wrapper.findAll('.mk-card')).toHaveLength(0)
  const clear = wrapper.get('.ub-clear-filter')
  expect(clear.element.textContent).toBe('清除筛选')
  const saved = await db.mistakes.toArray()
  await clear.trigger('click')
  expect(search.element.value).toBe('')
  expect(reviewFilter.element.value).toBe('all')
  expect(wrapper.get('.filter-row .on').text()).toBe('全部')
  expectCards(3, { ...math, ...english })
  expect(await db.mistakes.toArray()).toEqual(saved)
})
