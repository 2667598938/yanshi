import { BarChart3, Home, Sparkles, Timer, User, Users } from 'lucide-vue-next'

export const workspaces = {
  review: {
    title: '复盘与计划',
    sub: '数据统计、任务清单与错题本收拢在同一视图',
    tabs: [
      { id: 'stats', to: '/stats', label: '学习统计' },
      { id: 'tasks', to: '/tasks', label: '任务计划' },
      { id: 'mistakes', to: '/mistakes', label: '错题本' },
    ],
  },
  companion: {
    title: '伴学与资料',
    sub: '自习室、研友动态、励志墙与资料库',
    tabs: [
      { id: 'rooms', to: '/rooms', label: '自习室' },
      { id: 'posts', to: '/posts', label: '动态' },
      { id: 'inspirations', to: '/inspirations', label: '励志区' },
      { id: 'resources', to: '/resources', label: '资料库' },
    ],
  },
}

const home = { id: 'home', to: '/', label: '今日', icon: Home }
const focus = { id: 'focus', to: '/focus', label: '专注', icon: Timer }
const review = { id: 'review', to: '/review', label: workspaces.review.title, icon: BarChart3 }
const companion = { id: 'companion', to: '/companion', label: workspaces.companion.title, icon: Users }
const ai = { id: 'ai', to: '/ai', label: 'AI 助教', icon: Sparkles }
const me = { id: 'me', to: '/me', label: '我的', icon: User }

export const desktopLinks = [home, focus, review, companion, ai, me]
export const mobileLinks = [home, { ...review, label: '复盘' }, focus, { ...companion, label: '伴学' }, me]

export function activeNavigation(route) {
  return route.meta.workspace || route.meta.navigation || route.path.split('/')[1] || 'home'
}
