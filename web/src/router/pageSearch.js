import { authorizeRoute } from './access'

const aliases = {
  '/admin': '用户管理 运营 后台 dashboard',
  '/admin/ai': '模型 服务商 预算 日志 ai',
  '/admin/operations': '设置 日志 审计 运营 客服 接单 回复时间 暂停 邮件 自动对账',
  '/admin/notices': '通知 公告 消息 预约 站内信',
  '/admin/marketing': '营销 活动 发奖 领券',
  '/admin/cockpit': '运营 驾驶舱',
  '/admission': '复试 调剂',
  '/ai': 'Unbound AI 助教 对话 chat',
  '/focus': '番茄钟 沙漏 正计时 模考 专注 计时器',
  '/messages': '消息 通知 公告',
  '/orders': '订单 支付',
  '/posts': '社区 研友动态',
  '/rewards': '奖励 星光 签到',
  '/rooms': '一起学 自习室 学习搭子',
  '/stats': '学习统计 热力图 学习时间轴',
  '/tasks': '任务 计划 日历 排期 todo',
  '/vip': '会员 VIP 权益 额度',
}

const titles = {
  '/admin/operations': '日常运营 · 设置与日志',
  '/admin/resources': '资料审核',
  '/settings/time-nodes': '重要时间节点',
  '/schools/manage': '管理院校',
  '/rooms': '自习室',
}

const pinned = [
  '/',
  '/focus',
  '/tasks',
  '/stats',
  '/mistakes',
  '/messages',
  '/admin',
  '/admin/cockpit',
  '/admin/operations',
  '/admin/appearance',
  '/admin/ai',
]

const blocked = new Set(['/login', '/onboarding', '/guest/tasks'])
const scoreOrder = new Map(pinned.map((path, index) => [path, index]))

export function searchablePages(router, auth) {
  if (!auth.isLoggedIn) return []
  return router
    .getRoutes()
    .filter(
      ({ path, redirect, aliasOf }) =>
        !redirect && !aliasOf && !path.includes(':') && !blocked.has(path),
    )
    .map(({ path, meta }) => ({
      path,
      title: titles[path] || meta.title,
      keywords: aliases[path] || '',
    }))
    .filter(({ path, title }) => title && authorizeRoute(router.resolve(path), auth) === true)
    .sort(
      (a, b) =>
        (scoreOrder.get(a.path) ?? pinned.length) - (scoreOrder.get(b.path) ?? pinned.length),
    )
}

export function pageMatches(pages, input) {
  const terms = input.trim().toLowerCase().split(/\s+/).filter(Boolean)
  if (!terms.length) return pages.slice(0, 6)
  return pages
    .map((page) => {
      const title = page.title.toLowerCase()
      const searchable = `${title} ${page.keywords.toLowerCase()} ${page.path}`
      if (!terms.every((term) => searchable.includes(term))) return null
      return { page, score: terms.filter((term) => title.includes(term)).length }
    })
    .filter(Boolean)
    .sort((a, b) => b.score - a.score)
    .map(({ page }) => page)
}
