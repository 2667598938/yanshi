// @vitest-environment happy-dom
// W2 今日首页：生物钟 / 请假条 / 高光打卡 / 快捷任务槽 / 结转 / 星光 + 总览板。
// http 层整体 mock，数字取 fixture（非原型演示数）。
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { askConfirm } from '../src/shared/composables/useConfirm'
vi.mock('../src/shared/composables/useConfirm',()=>({askConfirm:vi.fn().mockResolvedValue(true)}))
const state = vi.hoisted(() => ({
  toast: vi.fn(),
  push: vi.fn(),
  save: vi.fn(),
  leaveError: null,
  checkinResult: { date: '2026-12-01', already: false, stars_awarded: 5 },
  rolloverResult: { date: '2026-12-01', to: '2026-12-02', moved: 3, task_ids: ['a', 'b', 'c'] },
  fixtures: {
    bio: {
      date: '2026-12-01',
      items: [
        { key: 'wake', period: '上午', text: '7:00 起床洗漱', done: false },
        { key: 'morning_memorize', period: '上午', text: '7:30–8:30 晨读与背诵', done: true },
        { key: 'lunch_rest', period: '下午', text: '12:00 午饭 + 午休 30 分钟', done: false },
        { key: 'sleep', period: '晚间', text: '23:00 前入睡', done: false },
      ],
    },
    streak: { date: '2026-12-01', streak: 5, today_valid: false, leave_used: 1, leave_limit: 2 },
    stars: { balance: 37, rules: {}, events: [] },
    highlights: [{ id: 1, date: '2026-12-01', text: '数学刷完一套真题' }],
    slots: [{ id: 1, title: '背单词', subject: '英语', minutes: 25 }],
    overview: {
      date: '2026-12-01',
      tasks_done: 2,
      tasks_total: 4,
      focus_minutes_today: 90,
      mistakes: 12,
      stars: 37,
      streak: 5,
      papers: 3,
      cloze_cards: 8,
    },
  },
}))

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: state.push }),
  useRoute: () => ({ query: {} }),
}))
vi.mock('../src/features/account/stores/auth', () => ({
  useAuthStore: () => ({ user: { id: 1, nickname: '研友', exam_date: '2026-11-06' } }),
}))
vi.mock('../src/features/account/stores/profile', () => ({ useProfileStore: () => ({ save: state.save }) }))
vi.mock('../src/shared/composables/useToast', () => ({ useToast: () => ({ toast: state.toast }) }))
vi.mock('../src/platform/http/client', () => {
  const clone = (v) => JSON.parse(JSON.stringify(v))
  const get = vi.fn(async (path) => {
    if (path === '/v3/bio-clock') return clone(state.fixtures.bio)
    if (path === '/v3/streak') return clone(state.fixtures.streak)
    if (path === '/v3/stars') return clone(state.fixtures.stars)
    if (path === '/v3/highlights') return clone(state.fixtures.highlights)
    if (path === '/v3/quick-task-slots') return clone(state.fixtures.slots)
    if (path === '/v3/overview') return clone(state.fixtures.overview)
    throw new Error('未知接口 ' + path)
  })
  const post = vi.fn(async (path, body) => {
    if (path === '/v3/bio-clock')
      return { date: '2026-12-01', item_key: body.item_key, done: body.done }
    if (path === '/v3/leave-passes') {
      if (state.leaveError) throw new Error(state.leaveError)
      state.fixtures.streak.leave_used += 1
      return { id: 9, date: '2026-12-01', reason: body.reason }
    }
    if (path === '/v3/checkin') return clone(state.checkinResult)
    if (path === '/v3/highlights') {
      const row = { id: 2, date: '2026-12-01', text: body.text }
      state.fixtures.highlights.unshift(row)
      return row
    }
    if (path === '/v3/quick-task-slots') {
      const row = {
        id: 7,
        title: body.title,
        subject: body.subject,
        minutes: body.minutes,
        sort: 0,
      }
      state.fixtures.slots.push(row)
      return row
    }
    if (path === '/v3/quick-task-slots/1/start')
      return {
        id: 'task-x',
        type: 'task',
        title: '背单词',
        subjectId: '英语',
        dueDate: '2026-12-01',
        estimatedMin: 25,
        done: 0,
        record_id: 'task-x',
        revision: 1,
      }
    if (path === '/v3/tasks/rollover') return clone(state.rolloverResult)
    throw new Error('未知接口 ' + path)
  })
  const del = vi.fn(async () => ({}))
  return { http: { get, post, del } }
})

import { http } from '../src/platform/http/client'
import { useClockStore } from '../src/shared/stores/clock'
import { useTasksStore } from '../src/features/study/stores/tasks'
import HomeView from '../src/features/study/pages/HomeView.vue'
import OverviewBoardView from '../src/features/study/pages/OverviewBoardView.vue'

let wrapper
let pinia

const routerLinkStub = { template: '<a :href="to"><slot/></a>', props: ['to'] }

beforeEach(() => {
  pinia = createPinia()
  setActivePinia(pinia)
  vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
  vi.setSystemTime(new Date('2026-10-29T15:59:59Z'))
  const clock = useClockStore()
  clock.start()
  state.toast.mockClear()
  http.get.mockClear()
  http.post.mockClear()
  http.del.mockClear()
  state.leaveError = null
  state.checkinResult = { date: '2026-12-01', already: false, stars_awarded: 5 }
  state.fixtures.streak = {
    date: '2026-12-01',
    streak: 5,
    today_valid: false,
    leave_used: 1,
    leave_limit: 2,
  }
  state.fixtures.highlights = [{ id: 1, date: '2026-12-01', text: '数学刷完一套真题' }]
  state.fixtures.slots = [{ id: 1, title: '背单词', subject: '英语', minutes: 25 }]
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  try {
    useClockStore().stop()
  } catch {
    /* 已卸载 */
  }
  vi.useRealTimers()
})

async function renderHome() {
  wrapper = mount(HomeView, {
    global: { plugins: [pinia], stubs: { SchoolHero: true, RouterLink: routerLinkStub } },
  })
  await flushPromises()
}

describe('W2 今日首页 v3 卡片', () => {
  it('首页快捷添加按所选时段保存任务，旧任务归入未分时段', async () => {
    useTasksStore().list = [{ id: 'old', title: '旧任务', dueDate: useClockStore().today, done: 0 }]
    const add = vi.spyOn(useTasksStore(), 'add').mockResolvedValue({ id: 'new' })
    await renderHome()
    expect(wrapper.get('.task-period-group h3').text()).toBe('未分时段')
    await wrapper.get('[aria-label="任务时段"]').setValue('evening')
    await wrapper.get('[aria-label="新任务"]').setValue('晚间复习')
    await wrapper.get('.today-tasks form').trigger('submit')
    expect(add).toHaveBeenCalledWith({
      title: '晚间复习',
      dueDate: useClockStore().today,
      dayPeriod: 'evening',
    })
    add.mockRestore()
  })
  it('加载后展示接口返回的真实数字：连续 5 天、星光 37、请假 1/2、生物钟与高光、快捷槽', async () => {
    await renderHome()
    const text = wrapper.text()
    expect(text).toContain('连续签到')
    expect(wrapper.find('.v3-streak').text()).toContain('5')
    expect(wrapper.find('.v3-streak').text()).toContain('37')
    expect(wrapper.find('.v3-streak').text()).toContain('1/2')
    expect(text).toContain('7:00 起床洗漱')
    expect(text).toContain('23:00 前入睡')
    expect(text).toContain('上午')
    expect(text).toContain('下午')
    expect(text).toContain('晚间')
    expect(text).toContain('数学刷完一套真题')
    expect(text).toContain('背单词')
    expect(text).toContain('英语 · 25 分钟')
    expect(http.get).toHaveBeenCalledWith('/v3/bio-clock')
    expect(http.get).toHaveBeenCalledWith('/v3/streak')
    expect(http.get).toHaveBeenCalledWith('/v3/stars')
    expect(http.get).toHaveBeenCalledWith('/v3/highlights')
    expect(http.get).toHaveBeenCalledWith('/v3/quick-task-slots')
  })

  it('首页有 AI 助教与全功能总览板入口', async () => {
    await renderHome()
    const links = wrapper.findAll('.v3-entries a')
    expect(links.map((a) => a.attributes('href'))).toEqual(['/ai', '/overview'])
  })

  it('勾选生物钟调用 POST /bio-clock', async () => {
    await renderHome()
    await wrapper.find('input[aria-label="7:00 起床洗漱"]').trigger('change')
    await flushPromises()
    expect(http.post).toHaveBeenCalledWith('/v3/bio-clock', { item_key: 'wake', done: true })
  })

  it('请假：填原因提交，成功后本月已用变为 2/2', async () => {
    await renderHome()
    await wrapper.find('input[aria-label="请假原因"]').setValue('身体不舒服')
    await wrapper.find('.v3-card[aria-label="请假条"] button').trigger('click')
    await flushPromises()
    expect(http.post).toHaveBeenCalledWith('/v3/leave-passes', { reason: '身体不舒服' })
    expect(state.toast).toHaveBeenCalledWith('请假条已使用，今日不断签')
    expect(wrapper.find('.v3-card[aria-label="请假条"]').text()).toContain('本月已用 2/2')
  })

  it('请假超额时如实提示后端 400 文案', async () => {
    state.leaveError = '本月请假条已用完（每月限 2 张）'
    await renderHome()
    await wrapper.find('.v3-card[aria-label="请假条"] button').trigger('click')
    await flushPromises()
    expect(state.toast).toHaveBeenCalledWith('本月请假条已用完（每月限 2 张）')
  })

  it('打卡：首次成功提示星光，重复打卡提示已打卡（后端幂等）', async () => {
    await renderHome()
    await wrapper.find('.v3-checkin').trigger('click')
    await flushPromises()
    expect(http.post).toHaveBeenCalledWith('/v3/checkin', {})
    expect(state.toast).toHaveBeenCalledWith('打卡成功，获得 5 星光')
    state.checkinResult = { date: '2026-12-01', already: true, stars_awarded: 0 }
    await wrapper.find('.v3-checkin').trigger('click')
    await flushPromises()
    expect(state.toast).toHaveBeenCalledWith('今日已打卡')
  })

  it('高光：新增后出现在列表，删除调 DELETE', async () => {
    await renderHome()
    await wrapper.find('input[aria-label="今日高光"]').setValue('英语阅读全对')
    await wrapper.find('.v3-form').trigger('submit')
    await flushPromises()
    expect(http.post).toHaveBeenCalledWith('/v3/highlights', { text: '英语阅读全对' })
    expect(wrapper.text()).toContain('英语阅读全对')
    await wrapper.find('button[aria-label="删除高光 数学刷完一套真题"]').trigger('click')
    await flushPromises()
    expect(http.del).toHaveBeenCalledWith('/v3/highlights/1')
    expect(wrapper.text()).not.toContain('数学刷完一套真题')
  })

  it('快捷任务槽：点开始建真实任务，新增与删除调对应接口', async () => {
    await renderHome()
    await wrapper.find('.v3-slot .v3-mini').trigger('click')
    await flushPromises()
    expect(http.post).toHaveBeenCalledWith('/v3/quick-task-slots/1/start', {})
    expect(state.toast).toHaveBeenCalledWith('已创建任务「背单词」')
    await wrapper.find('input[aria-label="槽位标题"]').setValue('默写公式')
    await wrapper.find('input[aria-label="槽位科目"]').setValue('数学')
    await wrapper.find('input[aria-label="预计分钟"]').setValue(15)
    await wrapper.find('.v3-slot-form').trigger('submit')
    await flushPromises()
    expect(http.post).toHaveBeenCalledWith('/v3/quick-task-slots', {
      title: '默写公式',
      subject: '数学',
      minutes: 15,
    })
    expect(wrapper.text()).toContain('默写公式')
    await wrapper.find('button[aria-label="删除快捷任务 背单词"]').trigger('click')
    await flushPromises()
    expect(http.del).toHaveBeenCalledWith('/v3/quick-task-slots/1')
  })

  it('任务结转：调用 POST /tasks/rollover 并提示结转项数', async () => {
    const date = useClockStore().today
    useTasksStore().list = ['a','b','c','d'].map(id=>({id,title:id,dueDate:date,done:id==='d'?1:0}))
    await renderHome()
    askConfirm.mockResolvedValueOnce(false)
    await wrapper.get('.task-heading-actions button').trigger('click')
    await flushPromises()
    expect(http.post).not.toHaveBeenCalled()
    await wrapper.get('.task-heading-actions button').trigger('click')
    await flushPromises()
    expect(http.post).toHaveBeenCalledWith('/v3/tasks/rollover', {date,task_ids:['a','b','c']})
    expect(state.toast).toHaveBeenCalledWith('已结转 3 项未完成任务到明天')
  })
})

describe('W2 全功能总览板', () => {
  it('一页展示各空间摘要卡并链到对应页面', async () => {
    wrapper = mount(OverviewBoardView, { global: { stubs: { RouterLink: routerLinkStub } } })
    await flushPromises()
    expect(http.get).toHaveBeenCalledWith('/v3/overview')
    const text = wrapper.text()
    expect(text).toContain('2/4')
    expect(text).toContain('90 分钟')
    expect(text).toContain('12 道')
    expect(text).toContain('37')
    expect(text).toContain('5 天')
    expect(text).toContain('3 条得分')
    expect(text).toContain('8 张')
    const hrefs = wrapper.findAll('.ov-card').map((a) => a.attributes('href'))
    expect(hrefs).toContain('/tasks')
    expect(hrefs).toContain('/focus')
    expect(hrefs).toContain('/mistakes')
  })
})

it('主区域展示任务，逾期逐项重排，专注携带任务与科目',async()=>{
  const store = useTasksStore()
  store.list = [
    {id:'old',title:'昨天的题',dueDate:'2026-10-28',done:0},
    {id:'now',title:'解析积分题',subjectId:'math',dueDate:useClockStore().today,done:0},
  ]
  const update = vi.spyOn(store,'update').mockResolvedValue()
  await renderHome()
  expect(wrapper.get('.today-tasks').element.closest('details')).toBeNull()
  expect(wrapper.get('a.plan-start').attributes('href')).toBe('/focus?taskId=now&subjectId=math')
  await wrapper.get('.older-tasks button').trigger('click')
  await flushPromises()
  expect(update).toHaveBeenCalledWith('old',expect.objectContaining({dueDate:useClockStore().today}))
  update.mockRestore()
})
it('空计划可选择一项带验收标准和预估时长的练习',async()=>{
  const add = vi.spyOn(useTasksStore(),'add').mockResolvedValue({id:'p'})
  await renderHome()
  expect(add).not.toHaveBeenCalled()
  await wrapper.get('.starters button').trigger('click')
  await flushPromises()
  expect(add).toHaveBeenCalledWith(expect.objectContaining({estimatedMin:25,acceptCriteria:expect.any(String)}))
  add.mockRestore()
})
