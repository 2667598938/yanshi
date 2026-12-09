// 品牌入口：替换名称、Logo、文案、颜色、时长与播放策略只需改这里。
export const BRAND = Object.freeze({
  name: 'Unbound',
  fallbackName: '考研学习平台',
  logoSrc: '/brand/unbound.svg',
  iconSrc: '/brand/unbound.svg',
  tagline: '每一份坚持，都在靠近理想。',
  supportingText: '专注当下 · 稳步向前',
  colors: {
    background: '#f5f7fb',
    wash: '#e7efff',
    primary: '#2866d2',
    title: '#111827',
    secondary: '#4b5563',
    accent: '#8b5cf6',
  },
  opening: {
    enabled: true,
    policy: 'session', // session：本次标签页访问一次；always：每次加载；off：关闭。
    storageKey: 'yanshi:brand-opening:v2',
    colors: {
      background: '#1e1b4b',
      wash: '#312e81',
      primary: '#818cf8',
      title: '#f3f0ff',
      secondary: '#c7c2f5',
      accent: '#a5b4fc',
    },
    durationMs: 3800,
    fadeOutMs: 700,
    skipFadeMs: 160,
    reducedDurationMs: 500,
    reducedFadeMs: 160,
    characterStepMs: 60,
    particleCount: 18,
  },
})

export function brandColorVars(brand = BRAND) {
  return Object.fromEntries(
    Object.entries(brand.colors).map(([key, value]) => [`--brand-${key}`, value]),
  )
}
