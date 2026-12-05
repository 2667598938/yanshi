// 账号准入与页面离线能力分开：仅已登录账号可进入学习工作台。
import { shouldAutoShowOnboarding } from '../utils/onboarding'

export const PUBLIC_PAGES = new Set(['/login', '/disclaimer', '/owner/security'])

export function authorizeRoute(to, auth) {
  // Independent Owner page authenticates itself; neither learner nor legacy admin grants entry.
  if (to.path === '/owner/security') return true
  const adminOnly = auth.isLoggedIn && (auth.isSuperAdmin ?? auth.isAdmin)
  if (adminOnly && to.path !== '/disclaimer' && !to.meta.requiresAdmin) return { path: '/admin', replace: true }
  if (PUBLIC_PAGES.has(to.path)) return true
  if (!auth.isLoggedIn) return { path: '/login', query: { redirect: to.fullPath }, replace: true }
  if (to.meta.requiresAdmin && !auth.isAdmin) return { path: '/me', replace: true }
  // 新手引导：新用户首次进入先走引导，再进首页；每个账号自动弹出只有一次。
  if (to.path !== '/onboarding' && shouldAutoShowOnboarding(auth.user)) return { path: '/onboarding', replace: true }
  return true
}
