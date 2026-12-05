// @vitest-environment happy-dom
vi.mock('../src/components/EmailVerification.vue', () => ({ default: { template: '<div />' } }))
import { mount, flushPromises } from '@vue/test-utils'
import { getActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

const state = vi.hoisted(() => ({ source: null, toast: vi.fn(), build: vi.fn(), pause: vi.fn(), resume: vi.fn(), restore: vi.fn(),
  timer: { sessions: [], current: null, rest: null, load: vi.fn(), saveCycle: vi.fn(), stopTicker: vi.fn() } }))
vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }), useRoute: () => ({ params: { category: 'data' }, query: {} }) }))
vi.mock('../src/db', () => ({
  db: new Proxy({}, { get: (_, key) => state.source[key] }),
  currentKey: () => state.source.name + '/current',
  localAccountScope: () => { const source = state.source; return { db: source, isCurrent: () => source === state.source,
    assertCurrent() { if (source !== state.source) throw new Error('账号已切换，请重新操作') } } },
}))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ user: { id: 9181 }, fetchMe: vi.fn().mockResolvedValue() }) }))
vi.mock('../src/stores/timer', () => ({ useTimerStore: () => state.timer }))
vi.mock('../src/stores/profile', () => ({ useProfileStore: () => ({ load: vi.fn().mockResolvedValue() }) }))
vi.mock('../src/stores/learningSettings', () => ({ useLearningSettingsStore: () => ({ load: vi.fn().mockResolvedValue(), value: {} }) }))
vi.mock('../src/stores/schools', () => ({ useSchoolsStore: () => ({ rows: [], load: vi.fn().mockResolvedValue() }) }))
vi.mock('../src/stores/notifications', () => ({ useNotificationsStore: () => ({ unread: 0, refresh: vi.fn() }) }))
vi.mock('../src/sync/engine', () => ({ pauseSyncForAccountSwitch: (...args) => state.pause(...args), resumeSyncAfterAccountSwitch: () => state.resume(), syncNow: vi.fn(), enqueueDelete: vi.fn() }))
vi.mock('../src/utils/backup', () => ({ buildBackup: (...args) => state.build(...args) }))
vi.mock('../src/utils/restore', () => ({ inspectBackup: () => ({ subjects: 0, sessions: 0, tasks: 0, mistakes: 0, timeNodes: 0 }), restoreBackup: (...args) => state.restore(...args) }))
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: state.toast }) }))
vi.mock('../src/composables/useNotificationPreference', () => ({ useNotificationPreference: () => ({ toggle: vi.fn(), busy: false }) }))
vi.mock('../src/api', () => ({ authApi: {}, publicApi: { config: vi.fn().mockResolvedValue({}) }, attachmentApi: {}, messageApi: {} }))
import SettingsCategoryView from '../src/views/SettingsCategoryView.vue'

let wrapper
function database(name) {
  const result = { name }
  for (const table of ['subjects', 'kv', 'sessions', 'tasks', 'mistakes', 'outbox', 'syncMeta']) result[table] = {
    get: vi.fn().mockResolvedValue(), toArray: vi.fn().mockResolvedValue([]), delete: vi.fn().mockResolvedValue(),
  }
  result.transaction = vi.fn(async (...args) => args.at(-1)())
  return result
}
beforeEach(() => {
  state.source = database('yanshi_db_u9181')
  state.pause.mockResolvedValue()
  state.restore.mockResolvedValue({ imported: 0, skipped: 0 })
  state.timer.current = null
  vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:synthetic')
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
})
afterEach(() => wrapper?.unmount())
async function render() {
  wrapper = mount(SettingsCategoryView, { global: { plugins: [getActivePinia()], stubs: { ProfileCard: true, BlobImage: true } } })
  await flushPromises()
}
function button(text) { return wrapper.findAll('button').find(item => item.text().includes(text)) }
async function preview() {
  const input = wrapper.get('input[type="file"][accept="application/json,.json"]')
  Object.defineProperty(input.element, 'files', { configurable: true, value: [{ size: 1, text: async () => '{}' }] })
  await input.trigger('change'); await flushPromises()
}

it('备份导出固定发起账号数据库，换号后不创建下载文件', async () => {
  await render()
  const source = state.source
  let release
  state.build.mockImplementationOnce(() => new Promise(resolve => { release = resolve }))
  await button('导出个人学习备份').trigger('click')
  state.source = database('yanshi_db_u9182')
  release({ app: 'yanshi', ownerId: 9181, sessions: [{ id: 'private-a' }] })
  await flushPromises()
  expect(state.build.mock.calls[0][0]).toBe(source)
  expect(URL.createObjectURL).not.toHaveBeenCalled()
})

it('恢复等待同步结束期间换号，不能把旧预览恢复到新账号', async () => {
  await render(); await preview()
  let release
  state.pause.mockImplementationOnce(() => new Promise(resolve => { release = resolve }))
  await button('合并恢复').trigger('click')
  state.source = database('yanshi_db_u9182')
  release()
  await flushPromises()
  expect(state.restore).not.toHaveBeenCalled()
  expect(state.toast).toHaveBeenCalledWith(expect.stringContaining('账号已切换'))
  expect(state.resume).toHaveBeenCalledTimes(1)
})

it('清理等待同步期间换号，不能清空新库或清除新账号正在运行的计时', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  await render(); await button('清空本地记录').trigger('click')
  await wrapper.get('.sheet input[type="checkbox"]').setValue(true)
  let release
  state.pause.mockImplementationOnce(() => new Promise(resolve => { release = resolve }))
  await button('确认清空').trigger('click')
  const next = database('yanshi_db_u9182'); state.source = next
  state.timer.current = { id: 'b-running' }
  release(); await flushPromises()
  expect(next.transaction).not.toHaveBeenCalled()
  expect(state.timer.current).toEqual({ id: 'b-running' })
})

it('读取备份文件期间换号，不显示旧账号的恢复预览', async () => {
  await render()
  let release
  const input = wrapper.get('input[type="file"][accept="application/json,.json"]')
  Object.defineProperty(input.element, 'files', { configurable: true, value: [{ size: 1, text: () => new Promise(resolve => { release = resolve }) }] })
  await input.trigger('change')
  state.source = database('yanshi_db_u9182')
  release('{}'); await flushPromises()
  expect(wrapper.text()).not.toContain('恢复研时备份')
  expect(state.toast).toHaveBeenCalledWith(expect.stringContaining('账号已切换'))
})

it('正常恢复通过账号隔离加载器强制刷新计时，不直接覆盖计时缓存', async () => {
  await render(); await preview()
  const sessions = [{ id: 'cache-kept-until-loader-finishes' }]
  state.timer.sessions = sessions
  await button('合并恢复').trigger('click'); await flushPromises()
  await vi.waitFor(() => expect(state.timer.load, JSON.stringify(state.toast.mock.calls)).toHaveBeenCalledWith(true))
  expect(state.timer.sessions).toBe(sessions)
  expect(wrapper.text()).not.toContain('恢复研时备份')
  expect(state.toast).toHaveBeenCalledWith('已恢复0条，跳过0条重复记录')
})
