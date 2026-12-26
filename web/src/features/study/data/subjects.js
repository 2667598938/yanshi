// 默认科目（内置，首次启动写入 Dexie，用户可增删改）
export const DEFAULT_SUBJECTS = [
  { id: 'math', name: '数学', color: '#2563eb', icon: 'Calculator' },
  { id: 'cs408', name: '408', color: '#7c3aed', icon: 'Cpu' },
  { id: 'english', name: '英语', color: '#059669', icon: 'BookOpen' },
  { id: 'politics', name: '政治', color: '#dc2626', icon: 'Flag' },
  { id: 'algo', name: '算法刷题', color: '#0891b2', icon: 'Code2' },
  { id: 'project', name: '项目开发', color: '#ea580c', icon: 'Hammer' },
  { id: 'recite', name: '八股背诵', color: '#d97706', icon: 'GraduationCap' },
  { id: 'other', name: '其他', color: '#64748b', icon: 'MoreHorizontal' },
]

export const DEFAULT_MAJOR_TRACK = 'general'
export const MAJOR_TRACKS = {
  general: {
    label: '通用考研（全学科）',
    subjects: ['英语', '政治', '专业课一', '专业课二', '公共基础', '复试口语'],
  },
  stem: {
    label: '理工科（数一／数二）',
    subjects: ['高等数学', '线性代数', '概率论', '英语一', '政治', '专业课'],
  },
  econ: {
    label: '经管类（数三／396）',
    subjects: ['数学三/396', '西方经济学', '英语二', '政治', '专业课', '逻辑写作'],
  },
  cs408: {
    label: '计算机（408方向）',
    subjects: ['数学一', '408', '英语一', '政治', '算法刷题', '复试项目'],
  },
  edu_med: {
    label: '教育／医学／法硕',
    subjects: ['311/312/306', '专业基础', '英语', '政治', '案例分析', '背诵复盘'],
  },
}

// 自定义科目可选图标（lucide 名）
export const SUBJECT_ICONS = [
  'Calculator',
  'Cpu',
  'BookOpen',
  'Flag',
  'Code2',
  'Hammer',
  'GraduationCap',
  'MoreHorizontal',
  'Brain',
  'PenLine',
  'Sigma',
  'Binary',
  'Database',
  'Globe',
  'Beaker',
  'Language',
  'Palette',
  'Music',
  'Briefcase',
  'FlaskConical',
  'Dumbbell',
  'Camera',
]

// 自定义科目可选颜色
export const SUBJECT_COLORS = [
  '#2563eb',
  '#7c3aed',
  '#059669',
  '#dc2626',
  '#0891b2',
  '#ea580c',
  '#d97706',
  '#64748b',
  '#db2777',
  '#16a34a',
  '#0ea5e9',
  '#9333ea',
]

// 学习类型（用于区分听课 / 刷题 / 复盘 / 背诵，防止只听课不做题）
export const ACTIVITIES = [
  { id: 'listen', name: '听课', color: '#0ea5e9', icon: 'Headphones' },
  { id: 'practice', name: '刷题', color: '#4f46e5', icon: 'PenLine' },
  { id: 'review', name: '复盘', color: '#f59e0b', icon: 'RotateCcw' },
  { id: 'recite', name: '背诵', color: '#7c3aed', icon: 'BookMarked' },
]
export const ACTIVITY_MAP = Object.fromEntries(ACTIVITIES.map((a) => [a.id, a]))

// 可选倒计时时长（分钟）
export const DURATIONS = [25, 45, 50, 90]
export const MIN_DURATION = 5
export const MAX_DURATION = 180

// 复习阶段（艾宾浩斯 8 节点，单位：分钟）：5min / 30min / 12h / 1d / 2d / 4d / 7d / 15d
export const REVIEW_INTERVALS = [
  5,
  30,
  12 * 60,
  24 * 60,
  2 * 24 * 60,
  4 * 24 * 60,
  7 * 24 * 60,
  15 * 24 * 60,
]

export function intervalLabel(minutes) {
  if (minutes == null) return ''
  if (minutes < 60) return `${minutes} 分钟`
  if (minutes < 24 * 60) return `${Math.round(minutes / 60)} 小时`
  return `${Math.round(minutes / (24 * 60))} 天`
}

// 考研阶段（任务用）
export const PHASES = [
  { id: 'base', name: '基础', color: '#0ea5e9' },
  { id: 'intensive', name: '强化', color: '#7c3aed' },
  { id: 'pastpaper', name: '真题', color: '#f2705b' },
  { id: 'sprint', name: '冲刺', color: '#dc2626' },
  { id: 'custom', name: '日常', color: '#64748b' },
]
export const PHASE_MAP = Object.fromEntries(PHASES.map((p) => [p.id, p]))

// 错题错误原因
export const MISTAKE_REASONS = [
  { id: 'calc', name: '计算失误' },
  { id: 'concept', name: '概念不清' },
  { id: 'review', name: '审题错误' },
  { id: 'method', name: '思路/方法' },
  { id: 'careless', name: '粗心大意' },
  { id: 'other', name: '其他' },
]
export const REASON_MAP = Object.fromEntries(MISTAKE_REASONS.map((r) => [r.id, r]))
