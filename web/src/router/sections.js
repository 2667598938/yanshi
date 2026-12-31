// Secondary pages share a local index. Match path boundaries so detail pages keep their parent.
const groups = [
  [
    '个人设置',
    [
      ['/me/account', '账号与会员'],
      ['/me/phone', '手机绑定'],
      ['/me/learning', '学习设置'],
      ['/me/content', '收藏与记录'],
      ['/me/group', '小组与隐私'],
      ['/me/data', '数据与关于'],
    ],
  ],
  [
    '备考安排',
    [
      ['/settings/learning', '学习偏好'],
      ['/subjects', '科目管理'],
      ['/settings/time-nodes', '时间节点'],
      ['/error-types', '错因管理'],
      ['/admission', '复试调剂'],
    ],
  ],
  [
    '目标院校',
    [
      ['/dream-wall', '梦校墙'],
      ['/schools/manage', '院校管理'],
    ],
  ],
  [
    '权益与订单',
    [
      ['/vip/redeem', '兑换会员'],
      ['/vip', '我的会员'],
      ['/orders', '订单记录'],
      ['/manual-orders', '人工订单'],
      ['/activities', '活动中心'],
      ['/rewards', '星光兑换'],
    ],
  ],
  [
    '消息与帮助',
    [
      ['/messages', '消息中心'],
      ['/requests', '申请记录'],
      ['/support', '联系客服'],
      ['/help', '帮助中心'],
    ],
  ],
].map(([title, entries]) => ({ title, tabs: entries.map(([to, label]) => ({ to, label })) }))

export function sectionFor(path) {
  for (const group of groups) {
    const current = group.tabs.find(({ to }) => path === to || path.startsWith(to + '/'))
    if (current) return { ...group, current }
  }
  return null
}
