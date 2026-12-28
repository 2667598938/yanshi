import { BarChart3, Home, Sparkles, Timer, User, Users } from 'lucide-vue-next'

export const workspaces = {
  review: {
    title: '复盘与真题',
    sub: '查看学习进度，安排复习，追踪历次真题得分。',
    tabs: [
      { id: 'stats', to: '/stats', label: '学习统计', short: '统计' },
      { id: 'tasks', to: '/tasks', label: '任务计划', short: '任务' },
      { id: 'mistakes', to: '/mistakes', label: '错题本', short: '错题' },
      { id: 'cloze', to: '/cloze', label: '挖空背诵', short: '背诵' },
      { id: 'papers', to: '/papers', label: '真题套卷', short: '真题' },
      { id: 'retest', to: '/retest', label: '二刷重测', short: '重测' },
    ],
  },
  companion: {
    title: '伴学与资料',
    sub: '自习室、研友动态与资料库',
    tabs: [
      { id: 'rooms', to: '/rooms', label: '自习室' },
      { id: 'posts', to: '/posts', label: '动态' },
      { id: 'resources', to: '/resources', label: '资料库' },
    ],
  },
}

const home = { id: 'home', to: '/', label: '今日首页', icon: Home }
const focus = { id: 'focus', to: '/focus', label: '专注与模考', icon: Timer }
const review = { id: 'review', to: '/review', label: workspaces.review.title, icon: BarChart3 }
const companion = {
  id: 'companion',
  to: '/companion',
  label: workspaces.companion.title,
  icon: Users,
}
const me = { id: 'me', to: '/me', label: '我的与复试调剂', icon: User }

const ai = { id: 'ai', to: '/ai', label: 'AI 助教', icon: Sparkles }

export const desktopLinks = [home, focus, review, companion, ai, me]
export const mobileLinks = [
  { ...home, label: '今日' },
  { ...review, label: '复盘' },
  { ...focus, label: '专注' },
  { ...companion, label: '伴学' },
  { ...ai, label: 'AI' },
  { ...me, label: '我的' },
]

export function activeNavigation(route) {
  return route.meta.workspace || route.meta.navigation || route.path.split('/')[1] || 'home'
}
