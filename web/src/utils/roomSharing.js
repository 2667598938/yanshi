export const ROOM_SHARING_NOTICE =
  '确认后，本房已确认的成员默认仅可见你的在线与学习状态。科目、当前任务标题、精确计时、个人统计、指定日期的时长汇总和排行需在本房单独选择。错题、题图和解析图不会因加入房间而共享。AI 密钥和聊天不共享。可随时开启隐私模式。确认继续？'

export function roomAccessDenied(status) {
  return status === 401 || status === 403 || status === 404
}
