// @vitest-environment happy-dom
// CRUD 表单产品化 W1：专注设置步进器 + 任务抽屉色点胶囊/步进器/日期中文提示
import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { getActivePinia } from 'pinia'
import { db, activateAccount } from '../src/db'
import LearningSettingsView from '../src/views/LearningSettingsView.vue'
import TasksView from '../src/views/TasksView.vue'
import { useAuthStore } from '../src/stores/auth'
import { useSubjectsStore } from '../src/stores/subjects'
import { useLearningSettingsStore } from '../src/stores/learningSettings'
import { mdWeekLabel } from '../src/utils/date'

const mocks = vi.hoisted(() => ({ back: vi.fn(), push: vi.fn(), toast: vi.fn() }))
vi.mock('vue-router', () => ({ useRouter: () => ({ back: mocks.back, push: mocks.push }) }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: mocks.toast }) }))
vi.mock('../src/sync/engine', () => ({
  writeRecord: vi.fn(async (type, record) => record),
  patchRecord: vi.fn(),
  enqueueDelete: vi.fn(),
}))

let wrapper
beforeEach(async () => {
  await activateAccount(701)
  await db.open()
  vi.clearAllMocks()
  useSubjectsStore().list = [
    { id: 'math', name: '数学', color: '#2563eb', archived: 0, order: 0 },
    { id: 'english', name: '英语', color: '#16a34a', archived: 0, order: 1 },
  ]
})
afterEach(async () => {
  wrapper?.unmount()
  wrapper = null
  await db.delete()
  await activateAccount(null)
})

const settingsStepper = (label) => wrapper.find(`button[aria-label="${label}"]`)

describe('专注与休息设置：步进器 + 预设胶囊（W1）', () => {
  async function render() {
    useAuthStore().user = { id: 701 }
    wrapper = mount(LearningSettingsView, { global: { plugins: [getActivePinia()] } })
    await flushPromises()
    return wrapper
  }

  it('四个 number 裸输入全部消失，改成步进器 + 预设胶囊 + 字段说明', async () => {
    await render()
    expect(wrapper.findAll('input[type="number"]')).toHaveLength(0)
    expect(wrapper.findAll('.stepper')).toHaveLength(4)
    expect(wrapper.findAll('.pill-row')).toHaveLength(4)
    expect(wrapper.text()).toContain('25 分钟')
    expect(wrapper.text()).toContain('5 分钟')
    expect(wrapper.text()).toContain('15 分钟')
    expect(wrapper.text()).toContain('4 次')
    expect(wrapper.text()).toContain('一次专注多久，5–180 分钟')
    expect(wrapper.text()).toContain('专注一次后的小歇，1–60 分钟')
    expect(wrapper.text()).toContain('攒够几次后的大歇，1–180 分钟')
    expect(wrapper.text()).toContain('比如每 4 次专注歇一次大的')
  })

  it('步进器 ± 步进、预设点选切换，上下限 clamp', async () => {
    await render()
    await settingsStepper('专注时长加 5 分钟').trigger('click')
    expect(wrapper.text()).toContain('30 分钟')
    await settingsStepper('专注时长减 5 分钟').trigger('click')
    expect(wrapper.text()).toContain('25 分钟')
    // 预设 60 分钟点选即切换，且对应胶囊变 active
    const preset60 = wrapper.findAll('.pill').find((b) => b.text() === '60 分钟')
    await preset60.trigger('click')
    expect(wrapper.text()).toContain('60 分钟')
    expect(preset60.classes()).toContain('active')
    // 下限 clamp：25 连减 5 次到 5，再减仍是 5
    const preset25 = wrapper.findAll('.pill').find((b) => b.text() === '25 分钟')
    await preset25.trigger('click')
    for (let i = 0; i < 6; i++) await settingsStepper('专注时长减 5 分钟').trigger('click')
    expect(wrapper.text()).toContain('5 分钟')
    // 次数步进 1、预设 2/3/4
    await settingsStepper('次数加 1').trigger('click')
    expect(wrapper.text()).toContain('5 次')
    const preset2 = wrapper.findAll('.pill').find((b) => b.text() === '2 次')
    await preset2.trigger('click')
    expect(wrapper.text()).toContain('2 次')
  })

  it('重登后旧设置表单不能提交到新会话', async () => {
    await render()
    const save = vi.spyOn(useLearningSettingsStore(), 'save')
    useAuthStore().sessionGeneration++
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(save).not.toHaveBeenCalled()
    expect(mocks.back).not.toHaveBeenCalled()
    expect(mocks.toast).toHaveBeenCalledWith(expect.stringContaining('账号'))
  })

  it('长休息可按 5 分钟快调和 1 分钟微调，支持保存两轮后的 2 分钟长休息', async () => {
    await render()
    const adjust = async (label, times = 1) => {
      for (let index = 0; index < times; index++) await settingsStepper(label).trigger('click')
    }
    await adjust('专注时长减 5 分钟', 4)
    await adjust('短休息减 1 分钟', 4)
    await adjust('次数减 1', 2)
    await adjust('长休息减 5 分钟', 3)
    await adjust('长休息减 1 分钟')
    const duration = wrapper.findAll('.stepper')[2].get('.tnum')
    expect(duration.text()).toBe('1 分钟')
    await adjust('长休息加 1 分钟')
    await adjust('长休息加 5 分钟')
    expect(duration.text()).toBe('7 分钟')
    await adjust('长休息减 5 分钟')
    expect(duration.text()).toBe('2 分钟')
    await wrapper.get('form').trigger('submit')
    await vi.waitFor(() => expect(mocks.back).toHaveBeenCalled())
    expect(useLearningSettingsStore().value).toMatchObject({
      focusMin: 5,
      shortBreakMin: 1,
      longBreakMin: 2,
      longBreakEvery: 2,
    })
  })

  it('改完保存走 store，成功后提示并返回', async () => {
    await render()
    const preset45 = wrapper.findAll('.pill').find((b) => b.text() === '45 分钟')
    await preset45.trigger('click')
    await wrapper.find('form').trigger('submit')
    // 保存走 Dexie 事务，flushPromises 的微任务 tick 不够跑完，等 toast 落定
    await vi.waitFor(() => expect(mocks.toast).toHaveBeenCalledWith('设置已保存，联网后同步'))
    expect(mocks.back).toHaveBeenCalled()
  })
})

describe('任务抽屉：科目色点胶囊 + 预计用时步进器 + 截止日期中文提示（W1）', () => {
  async function openSheet() {
    wrapper = mount(TasksView, { global: { plugins: [getActivePinia()] } })
    await flushPromises()
    await wrapper
      .findAll('button')
      .find((b) => b.text().includes('新建任务'))
      .trigger('click')
    await flushPromises()
    return wrapper.get('.sheet')
  }

  it('科目 select 消失，改色点胶囊：点选切换、选中态背景取科目色、圆点变白', async () => {
    const sheet = await openSheet()
    expect(sheet.findAll('select')).toHaveLength(0)
    const math = sheet.findAll('.pill').find((b) => b.text() === '数学')
    const english = sheet.findAll('.pill').find((b) => b.text() === '英语')
    expect(math).toBeTruthy()
    expect(english).toBeTruthy()
    // 默认选中第一个科目（数学）
    expect(math.classes()).toContain('active')
    expect(math.attributes('style')).toContain('background')
    await english.trigger('click')
    expect(english.classes()).toContain('active')
    expect(math.classes()).not.toContain('active')
    expect(english.attributes('style')).toContain('background')
    expect(english.find('.dot').attributes('style')).toMatch(/fff|255/)
    expect(math.find('.dot').attributes('style')).toMatch(/2563eb|37, 99, 235/)
  })

  it('预计用时 number 消失，改 ±15 分钟步进器，0–1440 clamp，0 表示未设置', async () => {
    const sheet = await openSheet()
    expect(sheet.findAll('input[type="number"]')).toHaveLength(0)
    expect(sheet.text()).toContain('0 分钟')
    expect(sheet.text()).toContain('0 表示未设置')
    await sheet.find('button[aria-label="预计用时加 15 分钟"]').trigger('click')
    expect(sheet.text()).toContain('15 分钟')
    await sheet.find('button[aria-label="预计用时加 15 分钟"]').trigger('click')
    expect(sheet.text()).toContain('30 分钟')
    await sheet.find('button[aria-label="预计用时减 15 分钟"]').trigger('click')
    expect(sheet.text()).toContain('15 分钟')
    await sheet.find('button[aria-label="预计用时减 15 分钟"]').trigger('click')
    expect(sheet.text()).toContain('0 分钟')
    // 下限 clamp：0 再减仍是 0
    await sheet.find('button[aria-label="预计用时减 15 分钟"]').trigger('click')
    expect(sheet.text()).toContain('0 分钟')
  })

  it('截止日期下显示中文提示（M月D日 周X），改日期跟着变', async () => {
    const sheet = await openSheet()
    const dateInput = sheet.find('input[type="date"]')
    await dateInput.setValue('2026-12-05')
    await flushPromises()
    expect(sheet.find('.date-hint').text()).toBe(mdWeekLabel('2026-12-05'))
    await dateInput.setValue('2026-12-07')
    await flushPromises()
    expect(sheet.find('.date-hint').text()).toBe(mdWeekLabel('2026-12-07'))
  })
})
