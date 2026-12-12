// 账号工作台保持独立，游客只可进入明确开放的本地页面。
import { shouldAutoShowOnboarding } from '../utils/onboarding'

export const GUEST_TASK_PATH = '/guest/tasks'
export const PUBLIC_PAGES = new Set(['/login', '/disclaimer', GUEST_TASK_PATH])

export const isPublicRoute = (to) => to.name === 'not-found' || PUBLIC_PAGES.has(to.path)

export function authorizeRoute(to, auth) {
  if (to.name === 'not-found') return true
  const adminOnly = auth.isLoggedIn && (auth.isSuperAdmin ?? auth.isAdmin)
  if (adminOnly && to.path !== '/disclaimer' && !to.meta.requiresAdmin)
    return { path: '/admin', replace: true }
  if (auth.isLoggedIn && to.path === GUEST_TASK_PATH) return { path: '/tasks', replace: true }
  if (PUBLIC_PAGES.has(to.path)) return true
  if (!auth.isLoggedIn) return { path: '/login', query: { redirect: to.fullPath }, replace: true }
  if (to.meta.requiresAdmin && !auth.isAdmin) return { path: '/me', replace: true }
  // 新手引导：新用户首次进入先走引导，再进首页；每个账号自动弹出只有一次。
  if (to.path !== '/onboarding' && shouldAutoShowOnboarding(auth.user))
    return { path: '/onboarding', replace: true }
  return true
}
