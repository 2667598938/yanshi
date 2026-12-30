import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { activateAccount, db } from '../src/db'
import { useProfileStore } from '../src/stores/profile'
import { useLearningSettingsStore } from '../src/stores/learningSettings'
import { useAppStore } from '../src/stores/app'
import { useAuthStore } from '../src/stores/auth'
import { resetSyncRuntime } from '../src/sync/engine'
import { useNotificationPreference } from '../src/composables/useNotificationPreference'

const owner = 354
const profileRow = { key: 'profile', value: { nickname: '原同学' } }

beforeEach(async () => {
  await activateAccount(owner)
  useAuthStore().user = { id: owner, nickname: '当前资料' }
  await db.kv.put(profileRow)
})

afterEach(async () => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  resetSyncRuntime()
  await db.delete()
  await activateAccount(null)
})

it('身份与本机库尚未匹配时不读取旧资料或写入缓存', async () => {
  const auth = useAuthStore()
  auth.user = { id: owner + 1, nickname: '新同学' }
  const read = vi.spyOn(db.kv, 'get')
  const persist = vi.spyOn(useAppStore(), 'persist')
  await useProfileStore().load(true)
  expect(read).not.toHaveBeenCalled()
  expect(persist).not.toHaveBeenCalled()
  expect(auth.user.nickname).toBe('新同学')
})

it.each(['owner', 'activatingAccount', 'awaitingLocalAccount'])(
  '账号未就绪（%s）时保存不改变本地资料和待发队列',
  async (state) => {
    const auth = useAuthStore()
    if (state === 'owner') auth.user = { id: owner + 1, nickname: '新同学' }
    else auth[state] = true
    await expect(useProfileStore().save({ signature: '新的签名' })).rejects.toThrow('账号')
    expect(await db.kv.get('profile')).toEqual(profileRow)
    expect(await db.outbox.count()).toBe(0)
  },
)

it('同号重登时，旧读取不回退 Pinia、登录资料和应用缓存', async () => {
  const auth = useAuthStore()
  const store = useProfileStore()
  const old = Promise.withResolvers()
  vi.spyOn(db.kv, 'get').mockReturnValueOnce(old.promise)
  const pending = store.load(true)
  auth.sessionGeneration++
  await db.kv.put({ key: 'profile', value: { nickname: '新会话' } })
  await store.load(true)
  old.resolve(profileRow)
  await pending
  expect(store.value.nickname).toBe('新会话')
  expect(auth.user.nickname).toBe('新会话')
  expect(useAppStore().nickname).toBe('新会话')
})

it('保存中重登同一账号时，资料和待发记录一起回滚，重试可以保存', async () => {
  const auth = useAuthStore()
  const changeSession = () => {
    auth.sessionGeneration++
  }
  db.outbox.hook('creating', changeSession)
  try {
    await expect(useProfileStore().save({ nickname: '过期资料' })).rejects.toThrow('账号')
  } finally {
    db.outbox.hook('creating').unsubscribe(changeSession)
  }
  expect(await db.kv.get('profile')).toEqual(profileRow)
  expect(await db.outbox.count()).toBe(0)
  await useProfileStore().save({ nickname: '重试成功' })
  expect((await db.kv.get('profile')).value.nickname).toBe('重试成功')
  expect(await db.outbox.toArray()).toMatchObject([{ record: { value: { nickname: '重试成功' } } }])
})

it('恢复登录期间允许载入已匹配的本机资料，完成后才可更新', async () => {
  const auth = useAuthStore()
  auth.awaitingLocalAccount = true
  await useProfileStore().load(true)
  expect(auth.user.nickname).toBe('原同学')
  auth.awaitingLocalAccount = false
  await useProfileStore().save({ nickname: '更新成功' })
  expect(auth.user.nickname).toBe('更新成功')
})

it.each(['switch', 'login'])('等待通知权限时会话改变（%s），不替新会话开通知', async (mode) => {
  const auth = useAuthStore()
  const app = useAppStore()
  app.notifyEnabled = false
  const permission = Promise.withResolvers()
  const notification = { permission: 'default', requestPermission: vi.fn(() => permission.promise) }
  vi.stubGlobal('Notification', notification)
  vi.stubGlobal('window', { Notification: notification })
  const save = vi.spyOn(useProfileStore(), 'save').mockResolvedValue()
  const pending = useNotificationPreference().toggle()
  expect(notification.requestPermission).toHaveBeenCalledOnce()
  if (mode === 'switch') auth.user = { id: owner + 1 }
  auth.sessionGeneration++
  permission.resolve('granted')
  await pending
  expect(save).not.toHaveBeenCalled()
  expect(app.notifyEnabled).toBe(false)
})

it('学习偏好拒绝尚未匹配账号的读写，原始版本保留', async () => {
  const settings = useLearningSettingsStore()
  const row = { key: 'learning-settings', value: { focusMin: 45 } }
  await db.kv.put(row)
  useAuthStore().user = { id: owner + 1 }
  await settings.load(true)
  expect(settings.loaded).toBe(false)
  await expect(settings.save({ focusMin: 90 })).rejects.toThrow('账号')
  expect(await db.kv.get(row.key)).toEqual(row)
  expect(await db.outbox.count()).toBe(0)
})

it('学习偏好入队时重登不能留下半次保存', async () => {
  const settings = useLearningSettingsStore()
  const auth = useAuthStore()
  const changeSession = () => {
    auth.sessionGeneration++
  }
  db.outbox.hook('creating', changeSession)
  try {
    await expect(settings.save({ focusMin: 90 })).rejects.toThrow('账号')
  } finally {
    db.outbox.hook('creating').unsubscribe(changeSession)
  }
  expect(await db.kv.get('learning-settings')).toBeUndefined()
  expect(await db.outbox.count()).toBe(0)
  await settings.save({ focusMin: 65 })
  expect(settings.value.focusMin).toBe(65)
})

it('通知保存期间同号重登，不修改新会话的开关', async () => {
  const app = useAppStore()
  app.notifyEnabled = true
  const saved = Promise.withResolvers()
  vi.spyOn(useProfileStore(), 'save').mockReturnValueOnce(saved.promise)
  const pending = useNotificationPreference().toggle()
  useAuthStore().sessionGeneration++
  saved.resolve()
  await pending
  expect(app.notifyEnabled).toBe(true)
})

it('重登后迟到的学习偏好不能覆盖已加载的新值', async () => {
  const settings = useLearningSettingsStore()
  const old = Promise.withResolvers()
  vi.spyOn(db.kv, 'get').mockReturnValueOnce(old.promise)
  const pending = settings.load(true)
  useAuthStore().sessionGeneration++
  await db.kv.put({ key: 'learning-settings', value: { focusMin: 50 } })
  await settings.load(true)
  old.resolve({ key: 'learning-settings', value: { focusMin: 30 } })
  await pending
  expect(settings.value.focusMin).toBe(50)
})

it('游客仍可在本机保存学习偏好，登录资料仍须登录后编辑', async () => {
  await db.delete()
  await activateAccount(null)
  useAuthStore().user = null
  const settings = useLearningSettingsStore()
  await settings.save({ focusMin: 45 })
  settings.$reset()
  await settings.load()
  expect(settings.value.focusMin).toBe(45)
  await expect(useProfileStore().save({ nickname: '新昵称' })).rejects.toThrow('请先登录')
  expect(await db.kv.get('profile')).toBeUndefined()
})
