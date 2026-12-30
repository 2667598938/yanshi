// 账号切换：切换独立本地库 → 重新载入各 store → 启动/停止同步
import { activateAccount, initDb, localAccountScope } from '../db'

let guestActivation = null

export async function waitForGuestActivation() {
  await guestActivation?.catch(() => {})
}

export async function afterLogin(userId, generation) {
  const { useAuthStore } = await import('../stores/auth')
  const auth = useAuthStore()
  const expected = generation ?? auth.sessionGeneration
  const assertSession = () => {
    if (auth.sessionGeneration !== expected || (auth.user && auth.user.id !== userId))
      throw new Error('登录状态已改变，请使用当前账号')
  }
  const adminOnly = auth.isSuperAdmin
  const { useSchoolsStore } = await import('../stores/schools')
  assertSession()
  useSchoolsStore().resetForAccount()
  await activateAccount(userId)
  const scope = localAccountScope()
  const check = () => {
    assertSession()
    scope.assertCurrent()
  }
  check()
  if (adminOnly) {
    const { useTimerStore } = await import('../stores/timer')
    check()
    useTimerStore().resetForAccount()
    const { resetSyncRuntime } = await import('./engine')
    check()
    resetSyncRuntime()
    auth.awaitingLocalAccount = false
    return
  }
  await initDb()
  await reloadLocal(scope, check)
  const { initSyncForUser, resetSyncRuntime } = await import('./engine')
  check()
  resetSyncRuntime()
  auth.awaitingLocalAccount = false
  await initSyncForUser()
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
  await reloadLocal(localAccountScope())
  const { resetSyncRuntime } = await import('./engine')
  resetSyncRuntime()
}

async function reloadLocal(scope, check = scope.assertCurrent) {
  check()
  const [s, t, k, m, settings, profile, nodes] = await Promise.all([
    import('../stores/subjects'),
    import('../stores/timer'),
    import('../stores/tasks'),
    import('../stores/mistakes'),
    import('../stores/learningSettings'),
    import('../stores/profile'),
    import('../stores/timeNodes'),
  ])
  check()
  const { subjects, sessions, tasks } = scope.db
  const [subjectRows, sessionRows, taskRows] = await Promise.all([
    subjects.toArray(),
    sessions.toArray(),
    tasks.toArray(),
  ])
  // Do not write an old read into shared Pinia stores after another login.
  check()
  const ss = s.useSubjectsStore()
  ss.list = subjectRows
  ss.loaded = true
  const tm = t.useTimerStore()
  tm.resetForAccount()
  tm.sessions = sessionRows
  tm.loaded = true
  const tk = k.useTasksStore()
  tk.list = taskRows
  tk.loaded = true
  await m.useMistakesStore().load(true)
  check()
  await settings.useLearningSettingsStore().load(true)
  check()
  await profile.useProfileStore().load(true)
  check()
  nodes.useTimeNodesStore().$reset()
  await nodes.useTimeNodesStore().load(true)
  check()
}
