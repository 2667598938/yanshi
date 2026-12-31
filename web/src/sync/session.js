import { localSessionScope } from '../stores/localSessionScope'

let switches = 0
export function pauseSessions() {
  switches++
}
export function resumeSessions() {
  switches = Math.max(0, switches - 1)
  return !switches
}

// 一轮同步始终使用同一账号、会话代次和库句柄。续期可以换令牌，不能换身份。
export function syncSession() {
  const { db, auth, current } = localSessionScope()
  const ready = () =>
    !switches &&
    auth.isLoggedIn &&
    Number.isSafeInteger(auth.user?.id) &&
    auth.user.id > 0 &&
    !auth.isSuperAdmin &&
    !auth.activatingAccount &&
    !auth.awaitingLocalAccount &&
    current()
  const isCurrent = () => ready() && !!auth.accessToken
  return {
    db,
    auth,
    ready,
    isCurrent,
    assertCurrent() {
      if (!isCurrent()) throw new Error('账号数据尚未就绪，请稍后重试')
    },
  }
}
