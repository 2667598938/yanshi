// 品牌入口：替换名称、Logo、文案、颜色、时长与播放策略只需改这里。
export const BRAND = Object.freeze({
  name: 'Unbound',
  fallbackName: '考研学习平台',
  logoSrc: '/brand/unbound.svg',
  iconSrc: '/brand/unbound.svg',
  tagline: '每一份坚持，都在靠近理想。',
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
      background: '#101729',
      wash: '#263a71',
      primary: '#8cadef',
      title: '#f1f6ff',
      secondary: '#c3d0eb',
      accent: '#bdbeff',
    },
    durationMs: 1500,
    fadeOutMs: 270,
    skipFadeMs: 160,
    reducedDurationMs: 500,
    reducedFadeMs: 160,
    characterStepMs: 38,
    particleCount: 28,
  },
})

export function brandColorVars(brand = BRAND) {
  return Object.fromEntries(
    Object.entries(brand.colors).map(([key, value]) => [`--brand-${key}`, value]),
  )
}
