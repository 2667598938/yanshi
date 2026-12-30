export function inboxLabel(item) {
  if (item.inbox_state === 'sent') return '站内信已处理'
  if (item.inbox_state === 'off') return '仅展示'
  if (item.inbox_state === 'legacy') return '历史发布，未补发'
  if (item.status !== 'published') return '未发送'
  if (item.ends_at && Date.parse(item.ends_at) <= Date.now()) return '已过期，未发送'
  return item.starts_at && Date.parse(item.starts_at) > Date.now() ? '已预约站内信' : '等待投递'
}

export function publicationResult(item) {
  return item.notified_users
    ? '已发布，写入站内消息 ' + item.notified_users + ' 人'
    : '已发布，' + inboxLabel(item)
}

export function localTime(value) {
  if (!value) return ''
  const d = new Date(value)
  if (!Number.isFinite(d.getTime())) return ''
  return new Date(+d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}

const positions = {
  top: '页面顶部',
  home: '首页',
  message: '消息中心',
  popup: '弹窗',
  activity: '活动中心',
  vip: '会员页',
  me: '我的',
  all: '全部位置',
}
const statuses = {
  draft: '草稿',
  published: '已发布',
  paused: '已暂停',
  ended: '已结束',
  archived: '已归档',
  withdrawn: '已撤回',
  revoked: '已撤销',
  active: '可用',
  unavailable: '待处理',
  expired: '已过期',
  used: '已使用',
  redeemed: '已兑换',
  cancelled: '已取消',
  disabled: '已停用',
  offline: '已下线',
  closed: '已结束',
  scheduled: '已预约',
}
export const positionLabel = (key) => positions[key] || '其他位置'
export const statusLabel = (key) => statuses[key] || '状态待确认'
export const optionLabel = (choices, key) => choices.find(([value]) => value === key)?.[1] || '其他'
export function timing(form) {
  return (
    (form.starts_at ? form.starts_at.replace('T', ' ') + ' 开始' : '发布后立即开始') +
    (form.ends_at ? '，' + form.ends_at.replace('T', ' ') + ' 结束' : '，不限结束时间')
  )
}

export function publicationPreview(row, audiences) {
  const audience = optionLabel(audiences, row.audience)
  const count = ['user', 'segment'].includes(row.audience)
    ? '（' + (row.audience_value?.length || 0) + (row.audience === 'user' ? ' 人' : ' 个组') + '）'
    : ''
  const when = timing({ starts_at: localTime(row.starts_at), ends_at: localTime(row.ends_at) })
  const where = row.placements?.length
    ? row.placements.map(positionLabel).join('、')
    : row.reward_type
      ? '活动中心'
      : '消息中心'
  const sends = ['sent', 'legacy'].includes(row.inbox_state)
    ? '不重复发站内信'
    : row.send_inbox === false
      ? '不发站内信'
      : '开始时会发站内信，撤回后已发的消息仍会保留'
  return (
    '「' +
    row.title +
    '」将展示给' +
    audience +
    count +
    (row.config?.condition?.vip_required ? '中的有效会员' : '') +
    '。' +
    when +
    '。显示在' +
    where +
    '。' +
    sends +
    '。'
  )
}
