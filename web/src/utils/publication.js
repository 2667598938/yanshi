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
