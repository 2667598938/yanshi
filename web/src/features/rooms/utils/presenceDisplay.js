export function fmtSec(sec) {
  const m = Math.round((sec || 0) / 60)
  if (m >= 60) return `${(m / 60).toFixed(1)}h`
  return `${m}m`
}
export function fmtTime(iso) {
  try {
    const d = new Date(iso)
    return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
  } catch {
    return ''
  }
}

export function presenceText(m) {
  const p = m.presence || {}
  if (p.status === 'private') return { label: '隐私中', color: '#8d7fa3' }
  if (p.status === 'unshared') return { label: '未确认本房间共享', color: '#8d7fa3' }
  if (p.status === 'offline') return { label: '离线', color: '#b6bfcc' }
  if (m.online !== true) return { label: '待确认', color: '#8d8f96' }
  if (p.status === 'resting') return { label: '休息中', color: '#8b5cf6' }
  if (p.status === 'away') return { label: '暂离 · 后台', color: '#8d8f96' }
  if (p.status === 'idle') return { label: '空闲', color: '#f59e0b' }
  if (p.status === 'focusing') {
    return {
      label: `专注中 · ${p.subject_name || '学习'}${p.focus_sec ? ' ' + fmtSec(p.focus_sec) : ''}`,
      color: '#10b981',
    }
  }
  if (p.status === 'online') return { label: '在线', color: '#4f46e5' }
  return { label: '待确认', color: '#8d8f96' }
}
