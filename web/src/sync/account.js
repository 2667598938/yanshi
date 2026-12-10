// 账号切换：切换独立本地库 → 重新载入各 store → 启动/停止同步
import { activateAccount, initDb, db } from '../db'

let guestActivation = null

export async function waitForGuestActivation() {
  await guestActivation?.catch(() => {})
}

function isSuperAdminUser(user) {
  return user?.is_super_admin ?? user?.role === 'admin'
}

// 第一步：只切本地库（不依赖登录态）。acceptSession 先完成这一步，
// 成功后才把新 token/user 落入内存，避免「已登录但库还是旧账号」。
export async function beginAccountSwitch(user) {
  const { useSchoolsStore } = await import('../stores/schools')
  useSchoolsStore().resetForAccount()
  await activateAccount(user?.id ?? null)
}

// 第二步：新登录态已在内存后载入本地数据（profile 等依赖 auth.user）。
// 失败由调用方回滚登录态并 rollbackAccountSwitch 回旧库。
export async function finishAccountSwitch(user) {
  const adminOnly = isSuperAdminUser(user)
  if (adminOnly) {
    const { useTimerStore } = await import('../stores/timer')
    useTimerStore().resetForAccount()
    const { resetSyncRuntime } = await import('./engine')
    resetSyncRuntime()
    return { adminOnly }
  }
  await initDb()
  await reloadLocal()
  const { resetSyncRuntime } = await import('./engine')
  resetSyncRuntime()
  return { adminOnly }
}

export async function startAccountSync(adminOnly) {
  if (adminOnly) return
  const { initSyncForUser } = await import('./engine')
  await initSyncForUser()
}

// 启动恢复等登录态已落定的路径：切库 → 载入 → 启动同步。
export async function afterLogin(userId, user = null) {
  const { useAuthStore } = await import('../stores/auth')
  const accountUser = user || useAuthStore().user || { id: userId }
  await beginAccountSwitch(accountUser)
  const { adminOnly } = await finishAccountSwitch(accountUser)
  await startAccountSync(adminOnly)
}

// 切换失败回滚到旧账号库并重载其本地数据（旧登录态由调用方恢复）。
export async function rollbackAccountSwitch(previousUser) {
  if (!previousUser) {
    await reloadGuestAccount()
    return
  }
  await beginAccountSwitch(previousUser)
  await finishAccountSwitch(previousUser)
}

export function afterLogout() {
  if (!guestActivation) {
    guestActivation = reloadGuestAccount().finally(() => {
      guestActivation = null
    })
  }
  return guestActivation
}

async function reloadGuestAccount() {
  const { useSchoolsStore } = await import('../stores/schools')
  useSchoolsStore().resetForAccount()
  await activateAccount(null)
  await initDb()
  await reloadLocal()
  const { resetSyncRuntime } = await import('./engine')
  resetSyncRuntime()
}

async function reloadLocal() {
  const [s, t, k, m] = await Promise.all([
    import('../stores/subjects'),
    import('../stores/timer'),
    import('../stores/tasks'),
    import('../stores/mistakes'),
  ])
  const ss = s.useSubjectsStore()
  ss.list = await db.subjects.toArray()
  ss.loaded = true

  const tm = t.useTimerStore()
  tm.resetForAccount()
  tm.sessions = await db.sessions.toArray()
  tm.loaded = true

  const tk = k.useTasksStore()
  tk.list = await db.tasks.toArray()
  tk.loaded = true

  const ms = m.useMistakesStore()
  await ms.load(true)
  const { useLearningSettingsStore } = await import('../stores/learningSettings')
  await useLearningSettingsStore().load(true)
  const { useProfileStore } = await import('../stores/profile')
  await useProfileStore().load(true)
  const { useTimeNodesStore } = await import('../stores/timeNodes')
  useTimeNodesStore().$reset()
  await useTimeNodesStore().load(true)
}
