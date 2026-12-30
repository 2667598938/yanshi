// @vitest-environment happy-dom
// P1 新手引导视图：设考试日期 → 选梦校（可搜索）→ 设科目/每日目标 → 功能介绍 → 完成。
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({ save: vi.fn(), push: vi.fn(), replace: vi.fn() }))
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: mocks.push, replace: mocks.replace }),
  useRoute: () => ({ query: {} }),
}))
vi.mock('../src/api', () => ({ schoolApi: { list: vi.fn() } }))
vi.mock('../src/db', () => {
  const db = { kv: { get: vi.fn(), put: vi.fn() } }
  return {
    db,
    activeAccountId: () => null,
    localAccountScope: () => ({ db, isCurrent: () => true, assertCurrent() {} }),
  }
})
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
vi.mock('../src/stores/profile', () => ({ useProfileStore: () => ({ save: mocks.save }) }))

import { schoolApi } from '../src/api'
import { db } from '../src/db'
import { useAuthStore } from '../src/stores/auth'
import { useAppStore } from '../src/stores/app'
import { useSubjectsStore } from '../src/stores/subjects'
import OnboardingView from '../src/views/OnboardingView.vue'

let wrapper
let pinia

const ROWS = [
  {
    key: 'fudan',
    name: '复旦大学',
    short: '复旦',
    logo_key: 'fu-logo',
    album_keys: ['fu-1'],
    info: { color: '#0e419c', motto: '博学而笃志，切问而近思', city: '上海' },
  },
  {
    key: 'tsinghua',
    name: '清华大学',
    short: '清华',
    logo_key: 'ts-logo',
    album_keys: ['ts-1'],
    info: { color: '#7c3aed', motto: '自强不息，厚德载物', city: '北京' },
  },
]

async function render() {
  wrapper = mount(OnboardingView, { global: { plugins: [pinia] } })
  await flushPromises()
  await flushPromises()
}

async function next() {
  await wrapper.get('.ob-next').trigger('click')
  await flushPromises()
}

beforeEach(() => {
  pinia = createPinia()
  setActivePinia(pinia)
  schoolApi.list.mockResolvedValue(ROWS)
  db.kv.get.mockResolvedValue(undefined)
  db.kv.put.mockResolvedValue(undefined)
  mocks.save.mockResolvedValue(undefined)
  useAuthStore().user = { id: 1, target_school: '', exam_date: '', daily_goal_min: 300 }
})

afterEach(() => {
  wrapper?.unmount()
})

it('新账号走完四步：每步保存，学完标记完成并进首页', async () => {
  const subjects = useSubjectsStore()
  const add = vi.spyOn(subjects, 'add').mockResolvedValue({ id: 'sub_1', name: '数学' })
  await render()
  expect(wrapper.get('.ob-progress').text()).toContain('第 1 步 / 共 4 步')

  // 第 1 步：考试日期
  await wrapper.get('.ob-exam-date').setValue('2027-12-20')
  await next()
  expect(mocks.save).toHaveBeenCalledWith({ exam_date: '2027-12-20' })
  expect(wrapper.get('.ob-progress').text()).toContain('第 2 步 / 共 4 步')

  // 第 2 步：搜梦校并选
  await wrapper.get('.ob-school-search').setValue('复旦')
  expect(wrapper.findAll('.ob-school-item')).toHaveLength(1)
  expect(wrapper.get('.ob-school-item').text()).toContain('复旦大学')
  await wrapper.get('.ob-school-item').trigger('click')
  await next()
  expect(mocks.save).toHaveBeenCalledWith({ target_school: 'fudan' })
  expect(wrapper.get('.ob-progress').text()).toContain('第 3 步 / 共 4 步')

  // 第 3 步：科目与每日目标
  await wrapper.get('.ob-subject-name').setValue('数学')
  await wrapper.get('.ob-subject-add').trigger('click')
  expect(add).toHaveBeenCalledWith(expect.objectContaining({ name: '数学' }))
  await wrapper.get('.ob-daily-goal').setValue(240)
  await next()
  expect(mocks.save).toHaveBeenCalledWith({ daily_goal_min: 240 })
  expect(wrapper.get('.ob-progress').text()).toContain('第 4 步 / 共 4 步')

  // 第 4 步：功能一句话介绍，学完进首页
  for (const name of ['专注', '任务', '错题', '统计', 'AI']) {
    expect(wrapper.text()).toContain(name)
  }
  await wrapper.get('.ob-finish').trigger('click')
  await flushPromises()
  expect(mocks.save).toHaveBeenCalledWith({ onboarding_state: 'done' })
  expect(mocks.replace).toHaveBeenCalledWith('/')
})

it('第 2 步没选梦校时不让过；点跳过记为没学完并回首页', async () => {
  await render()
  await wrapper.get('.ob-exam-date').setValue('2027-12-20')
  await next()
  expect(wrapper.get('.ob-progress').text()).toContain('第 2 步 / 共 4 步')

  await next()
  expect(mocks.save).not.toHaveBeenCalledWith({ target_school: expect.anything() })
  expect(wrapper.get('.ob-progress').text()).toContain('第 2 步 / 共 4 步')

  await wrapper.get('.ob-skip').trigger('click')
  await flushPromises()
  expect(mocks.save).toHaveBeenCalledWith({ onboarding_state: 'skipped' })
  expect(mocks.replace).toHaveBeenCalledWith('/')
})

it('可以分别略过未知日期和梦校，继续填写科目和时间', async () => {
  mocks.save.mockClear()
  await render()
  expect(wrapper.get('.ob-exam-date').element.value).toBe('')

  await wrapper.get('.ob-step-1 .ob-omit').trigger('click')
  expect(wrapper.get('.ob-progress').text()).toContain('第 2 步 / 共 4 步')
  await wrapper.get('.ob-step-2 .ob-omit').trigger('click')
  expect(wrapper.get('.ob-progress').text()).toContain('第 3 步 / 共 4 步')
  expect(mocks.save).not.toHaveBeenCalled()

  await wrapper.get('.ob-daily-goal').setValue(120)
  await next()
  expect(mocks.save).toHaveBeenCalledExactlyOnceWith({ daily_goal_min: 120 })
  expect(wrapper.get('.ob-progress').text()).toContain('第 4 步 / 共 4 步')
})

it('已完成的账号只查看使用指引，返回设置时不保存或重置账号数据', async () => {
  const auth = useAuthStore()
  auth.user = {
    ...auth.user,
    exam_date: '2027-12-20',
    target_school: 'fudan',
    onboarding_state: 'done',
  }
  mocks.save.mockClear()
  mocks.replace.mockClear()
  await render()

  expect(wrapper.get('h1').text()).toBe('研时能帮你什么')
  expect(wrapper.find('.ob-progress').exists()).toBe(false)
  expect(wrapper.find('.ob-skip').exists()).toBe(false)
  expect(wrapper.find('.ob-exam-date').exists()).toBe(false)
  expect(wrapper.get('.ob-finish').text()).toBe('返回设置')
  await wrapper.get('.ob-finish').trigger('click')

  expect(mocks.replace).toHaveBeenCalledExactlyOnceWith('/me/account')
  expect(mocks.save).not.toHaveBeenCalled()
  expect(auth.user.onboarding_state).toBe('done')
})

it('继续引导时，略过已有日期和梦校不会清空或改写它们', async () => {
  const auth = useAuthStore()
  auth.user = { ...auth.user, exam_date: '2029-12-22', target_school: 'fudan' }
  mocks.save.mockClear()
  await render()
  expect(wrapper.get('.ob-exam-date').element.value).toBe('2029-12-22')
  await wrapper.get('.ob-exam-date').setValue('2030-12-22')
  await wrapper.get('.ob-step-1 .ob-omit').trigger('click')
  expect(wrapper.get('.ob-picked').text()).toContain('复旦大学')
  await wrapper.get('.ob-step-2 .ob-omit').trigger('click')
  expect(mocks.save).not.toHaveBeenCalled()
  expect(auth.user).toMatchObject({ exam_date: '2029-12-22', target_school: 'fudan' })
})

it.each([
  [0, '休息日'],
  [null, '目标待设置'],
  [1500, '目标待设置'],
])('引导的目标 %s 不预填设备旧值，用户填写后才保存', async (goal, label) => {
  mocks.save.mockClear()
  useAppStore().setDailyGoal(480)
  useAuthStore().user.daily_goal_min = goal
  await render()
  await wrapper.get('.ob-step-1 .ob-omit').trigger('click')
  await wrapper.get('.ob-step-2 .ob-omit').trigger('click')
  const input = wrapper.get('.ob-daily-goal')
  expect(input.element.value).toBe('')
  expect(input.attributes('placeholder')).toContain(label)
  await next()
  expect(mocks.save).not.toHaveBeenCalled()
  await input.setValue(95)
  await next()
  expect(mocks.save).toHaveBeenCalledExactlyOnceWith({ daily_goal_min: 95 })
})
