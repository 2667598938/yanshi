// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { afterEach, expect, it, vi } from 'vitest'
import { activateAccount, activeAccountId, db } from '../src/db'
import { useAppStore } from '../src/stores/app'
import { useProfileStore } from '../src/stores/profile'
import { useSchoolsStore } from '../src/stores/schools'
import { useAuthStore } from '../src/stores/auth'
import { useTimerStore } from '../src/stores/timer'
import MeView from '../src/views/MeView.vue'
import SettingsCategoryView from '../src/views/SettingsCategoryView.vue'

const userId = 734
const today = '2026-12-06'
let wrapper

async function openProfile(path) {
  wrapper?.unmount()
  const pinia = createPinia()
  setActivePinia(pinia)
  useAuthStore(pinia).user = { id: userId, daily_goal_min: 60, nickname: '测试账号' }
  await useTimerStore(pinia).load()

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/me', component: MeView },
      { path: '/me/:category', component: SettingsCategoryView },
      { path: '/:pathMatch(.*)*', component: { template: '<div />' } },
    ],
  })
  await router.push(path)
  wrapper = mount(RouterView, { global: { plugins: [pinia, router] } })
  await flushPromises()
  return router
}

function expectGoal(rate, fill) {
  const goal = wrapper.get('.profile-card .today-goal')
  expect(goal.get('small').text()).toBe(`${rate}% · 目标 1 小时`)
  const track = goal.get('[role="progressbar"]')
  expect(track.attributes('aria-label')).toBe('今日专注目标完成进度')
  expect(track.attributes('aria-valuemin')).toBe('0')
  expect(track.attributes('aria-valuemax')).toBe('100')
  expect(track.attributes('aria-valuenow')).toBe(String(fill))
  expect(track.get('span').element.style.width).toBe(`${fill}%`)
  if (rate > 100) expect(track.attributes('aria-valuetext')).toBe(`${rate}%`)
}

afterEach(async () => {
  wrapper?.unmount()
  wrapper = undefined
  if (activeAccountId() === userId) {
    await db.delete()
    await activateAccount(null)
  }
  vi.useRealTimers()
})

it('当前账号未选梦校时，名片与设置不显示设备上旧账号的记录', async () => {
  await activateAccount(userId)
  const router = await openProfile('/me')
  const auth = useAuthStore()
  const app = useAppStore()
  app.dreamSchool = 'pku'
  await flushPromises()
  expect(wrapper.get('.school-chip').text()).toBe('选择你的梦校')

  await router.push('/me/content')
  await flushPromises()
  const schoolRow = wrapper.findAll('button.row').find((row) => row.text().includes('我的梦校'))
  expect(schoolRow.get('.row-val').text()).toBe('尚未选择梦校')

  auth.user = { ...auth.user, target_school: 'tsinghua' }
  await flushPromises()
  expect(schoolRow.get('.row-val').text()).toBe('清华')
  await router.push('/me/account')
  await flushPromises()
  expect(wrapper.get('.school-chip').text()).toContain('清华大学')
})

it.each([
  { minutes: 0, rate: 0, fill: 0 },
  { minutes: 29 / 60, rate: 1, fill: 1 },
  { minutes: 30, rate: 50, fill: 50 },
  { minutes: 60, rate: 100, fill: 100 },
  { minutes: 72, rate: 120, fill: 100 },
])(
  '两处名片重开前后，今日 $minutes 分钟显示 $rate%、填充 $fill%',
  async ({ minutes, rate, fill }) => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date(`${today}T12:00:00+08:00`))
    await activateAccount(userId)
    const valid = minutes
      ? [
          {
            id: 'valid',
            date: today,
            mode: 'timer',
            plannedMin: minutes,
            actualSec: minutes * 60,
            status: 'done',
          },
        ]
      : []
    await db.sessions.bulkAdd([
      ...valid,
      { id: 'conflict', date: today, actualSec: 1200, status: 'done', conflict_flag: true },
      { id: 'invalid', date: today, actualSec: 1800, status: 'done', validation_issue: 'invalid' },
      { id: 'yesterday', date: '2026-12-05', actualSec: 3600, status: 'done' },
    ])
    const before = await db.sessions.orderBy('id').toArray()

    const router = await openProfile('/me')
    expect(useTimerStore().todayMin).toBe(minutes)
    expectGoal(rate, fill)
    await router.push('/me/account')
    await flushPromises()
    expectGoal(rate, fill)

    await openProfile('/me/account')
    expect(useTimerStore().todayMin).toBe(minutes)
    expectGoal(rate, fill)
    expect(await db.sessions.orderBy('id').toArray()).toEqual(before)
    expect(await db.outbox.count()).toBe(0)
  },
)

it('自建梦校缺档时保留选择，目录恢复后名片与设置重新显示名称', async () => {
  await activateAccount(userId)
  const router = await openProfile('/me')
  const auth = useAuthStore()
  const catalog = useSchoolsStore()
  const school = { key: 'private-school', name: '自建大学', short: '自大' }
  auth.user = { ...auth.user, target_school: school.key }
  await catalog.updateCatalog([])
  await flushPromises()
  expect(wrapper.get('.school-chip').text()).toBe('梦校资料暂不可用')
  await router.push('/me/content')
  await flushPromises()
  const row = wrapper.findAll('button.row').find((row) => row.text().includes('我的梦校'))
  expect(row.get('.row-val').text()).toBe('梦校资料暂不可用')
  expect(auth.user.target_school).toBe(school.key)
  await catalog.updateCatalog([school])
  await flushPromises()
  expect(row.get('.row-val').text()).toBe(school.short)
  await router.push('/me/account')
  await flushPromises()
  expect(wrapper.get('.school-chip').text()).toContain(school.name)
})

it('保存自建梦校并重开设置后，读取本账号记录并勾选该校', async () => {
  await activateAccount(userId)
  await openProfile('/me/content')
  const school = { key: 'saved-school', name: '自建学院', short: '自院' }
  await useSchoolsStore().updateCatalog([school])
  const row = () => wrapper.findAll('button.row').find((item) => item.text().includes('我的梦校'))
  await row().trigger('click')
  await wrapper.get('.school-cell').trigger('click')
  await vi.waitFor(() => expect(row().get('.row-val').text()).toBe(school.short))
  expect((await db.kv.get('profile')).value.target_school).toBe(school.key)

  await openProfile('/me/content')
  await useProfileStore().load()
  await useSchoolsStore().load()
  await flushPromises()
  expect(row().get('.row-val').text()).toBe(school.short)
  await row().trigger('click')
  expect(wrapper.get('.school-cell.on').text()).toContain(school.short)
})

const goalRow = () =>
  wrapper.findAll('button.row').find((row) => row.text().includes('每日专注目标'))

it.each([
  [null, '目标待设置'],
  [undefined, '目标待设置'],
  [0, '休息日'],
  ['0', '休息日'],
  [-1, '目标待设置'],
  [1441, '目标待设置'],
])('目标 %s 不读取其他账号的缓存或选中默认目标', async (value, label) => {
  await activateAccount(userId)
  const router = await openProfile('/me')
  const auth = useAuthStore()
  auth.user = { ...auth.user, daily_goal_min: value }
  await useProfileStore().load(true)
  await flushPromises()
  expect(wrapper.get('.today-goal small').text()).toBe(label)
  await router.push('/me/learning')
  await flushPromises()
  useAppStore().setDailyGoal(480)
  await flushPromises()
  expect(goalRow().get('.row-val').text()).toBe(label)
  await goalRow().trigger('click')
  expect(wrapper.find('.goal-opt.on').exists()).toBe(false)
  expect(wrapper.get('.sheet-sub').text()).toContain(label)
  expect(await db.outbox.count()).toBe(0)
})

it('设置仅勾选本人目标，保存后重开仍显示并勾选新值', async () => {
  await activateAccount(userId)
  await openProfile('/me/learning')
  const auth = useAuthStore()
  auth.user = { ...auth.user, daily_goal_min: '240' }
  await goalRow().trigger('click')
  expect(wrapper.get('.goal-opt.on').text()).toContain('4 小时')
  const input = wrapper.get('#goal-minutes')
  expect(input.element.value).toBe('240')
  auth.user = { ...auth.user, daily_goal_min: 95 }
  await flushPromises()
  expect(input.element.value).toBe('95')
  expect(wrapper.find('.goal-opt.on').exists()).toBe(false)
  expect(wrapper.get('.sheet-sub').text()).toContain('1 小时 35 分')
  await input.setValue('77')
  auth.user = { ...auth.user, daily_goal_min: 30 }
  await flushPromises()
  expect(input.element.value).toBe('77')
  await wrapper
    .findAll('.goal-opt')
    .find((item) => item.text().includes('2 小时'))
    .trigger('click')
  await vi.waitFor(() => expect(goalRow().get('.row-val').text()).toBe('2 小时'))
  expect((await db.kv.get('profile')).value.daily_goal_min).toBe(120)
  await openProfile('/me/learning')
  await useProfileStore().load(true)
  await goalRow().trigger('click')
  expect(wrapper.get('.goal-opt.on').text()).toContain('2 小时')
  expect(await db.outbox.count()).toBe(1)
})

it.each([
  [1, '1 分钟', '1m'],
  [95, '1 小时 35 分', '1h 35m'],
  [1440, '24 小时', '24h'],
])('两处名片的 %i 分钟目标与学习设置一致', async (minutes, label, compact) => {
  await activateAccount(userId)
  const router = await openProfile('/me')
  const auth = useAuthStore()
  auth.user = { ...auth.user, daily_goal_min: minutes }
  for (const path of ['/me', '/me/account']) {
    if (path !== '/me') await router.push(path)
    await flushPromises()
    expect(wrapper.get('.goal-head strong').text()).toBe(`0m / ${compact}`)
    expect(wrapper.get('.today-goal small').text()).toBe(`0% · 目标 ${label}`)
  }
  await router.push('/me/learning')
  await flushPromises()
  expect(goalRow().get('.row-val').text()).toBe(label)
  expect(await db.outbox.count()).toBe(0)
})

it.each([
  ['1', '1 分钟'],
  ['95', '1 小时 35 分'],
  ['1440', '24 小时'],
])('在学习设置改回 %s 分钟，重开后仍可编辑且只写一次', async (input, label) => {
  await activateAccount(userId)
  await openProfile('/me/learning')
  await goalRow().trigger('click')
  const field = wrapper.get('#goal-minutes')
  expect(field.element.value).toBe('60')
  await field.setValue(input)
  const form = wrapper.get('.goal-custom')
  await form.trigger('submit')
  await form.trigger('submit')
  await vi.waitFor(() => expect(wrapper.find('.goal-custom').exists()).toBe(false))
  expect(goalRow().get('.row-val').text()).toBe(label)
  expect((await db.kv.get('profile')).value.daily_goal_min).toBe(Number(input))
  expect(await db.outbox.count()).toBe(1)
  await openProfile('/me/learning')
  await useProfileStore().load(true)
  await goalRow().trigger('click')
  expect(wrapper.get('#goal-minutes').element.value).toBe(input)
  expect(wrapper.find('.goal-opt.on').exists()).toBe(false)
})

it('休息日不默认填入目标，拦截空值、越界、小数和科学计数法，原有快捷选择仍可用', async () => {
  await activateAccount(userId)
  await openProfile('/me/learning')
  useAuthStore().user.daily_goal_min = 0
  await goalRow().trigger('click')
  const field = wrapper.get('#goal-minutes')
  expect(field.element.value).toBe('')
  for (const invalid of ['', '0', '-1', '1441', '95.5', '1e2', '0x10', '95分']) {
    await field.setValue(invalid)
    await wrapper.get('.goal-custom').trigger('submit')
    expect(field.attributes('aria-invalid')).toBe('true')
    expect(wrapper.get('[role="alert"]').text()).toContain('1–1440')
    expect(goalRow().get('.row-val').text()).toBe('休息日')
  }
  expect(await db.kv.get('profile')).toBeUndefined()
  expect(await db.outbox.count()).toBe(0)
  await wrapper.get('.goal-opt').trigger('click')
  await vi.waitFor(() => expect(goalRow().get('.row-val').text()).toBe('2 小时'))
})

it('分钟保存失败可在原处重试，关闭或切换账号后不保留草稿', async () => {
  await activateAccount(userId)
  await openProfile('/me/learning')
  await goalRow().trigger('click')
  await wrapper.get('#goal-minutes').setValue('95')
  const save = vi.spyOn(useProfileStore(), 'save').mockRejectedValueOnce(new Error('保存失败'))
  await wrapper.get('.goal-custom').trigger('submit')
  await flushPromises()
  expect(wrapper.get('#goal-minutes').element.value).toBe('95')
  expect(goalRow().get('.row-val').text()).toBe('1 小时')
  await wrapper.get('.mask').trigger('click')
  await goalRow().trigger('click')
  expect(wrapper.get('#goal-minutes').element.value).toBe('60')
  await wrapper.get('#goal-minutes').setValue('79')
  useAuthStore().user = { id: userId + 1, daily_goal_min: 30 }
  await flushPromises()
  expect(wrapper.find('.goal-custom').exists()).toBe(false)
  await goalRow().trigger('click')
  expect(wrapper.get('#goal-minutes').element.value).toBe('30')
  expect(save).toHaveBeenCalledTimes(1)
  expect(await db.outbox.count()).toBe(0)
})

it('两个窗口同时修改目标和梦校，资料与待同步版本都保留两项修改', async () => {
  await activateAccount(userId)
  await openProfile('/me/learning')
  const profile = useProfileStore()
  // useAuthStore(second) 会切换当前 Pinia，先捕获第一窗口的身份。
  const user = { ...useAuthStore().user }
  const second = createPinia()
  useAuthStore(second).user = user
  expect(useAuthStore(second).user.id).toBe(userId)
  const other = useProfileStore(second)
  await Promise.all([
    profile.save({ daily_goal_min: 95 }),
    other.save({ target_school: 'tsinghua' }),
  ])
  const expected = { daily_goal_min: 95, target_school: 'tsinghua' }
  expect((await db.kv.get('profile')).value).toMatchObject(expected)
  const pending = await db.outbox.where('recordId').equals('profile').toArray()
  expect(pending).toHaveLength(1)
  expect(pending[0].record.value).toMatchObject(expected)
})

it('历史错误资料不污染账号显示和零分钟导入权限，原值保留待修正', async () => {
  await activateAccount(userId)
  await openProfile('/me/learning')
  const auth = useAuthStore()
  auth.user = { ...auth.user, daily_goal_min: 95, exam_date: '2030-02-01' }
  const value = { daily_goal_min: 0, exam_date: '2030-02-30', nickname: '仍可显示' }
  await db.kv.put({ key: 'profile', value })
  const profile = useProfileStore()
  await profile.load(true)
  expect(auth.user).toMatchObject({
    daily_goal_min: 95,
    exam_date: '2030-02-01',
    nickname: '仍可显示',
  })
  await expect(profile.save({ daily_goal_min: 0 })).rejects.toThrow('每日专注目标')
  await expect(profile.save({ exam_date: '2030-02-30' })).rejects.toThrow('考试日期')
  expect((await db.kv.get('profile')).value).toEqual(value)
  expect(await db.outbox.count()).toBe(0)
})
