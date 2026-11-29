// 品牌入口：替换名称、Logo、文案、颜色、时长与播放策略只需改这里。
export const BRAND = Object.freeze({
  name: '研时',
  fallbackName: '考研学习平台',
  logoSrc: '/brand/yanshi-symbol.svg',
  iconSrc: '/favicon.svg',
  tagline: '每一份坚持，都在靠近理想。',
  supportingText: '专注当下 · 稳步向前',
  colors: {
    background: '#F7F8FA', wash: '#F2E9E8', primary: '#7B2632',
    title: '#293241', secondary: '#7D8793', accent: '#D6B366',
  },
})

export function brandColorVars(brand = BRAND) {
  return Object.fromEntries(Object.entries(brand.colors).map(([key, value]) => [`--brand-${key}`, value]))
}
