import { defineStore } from 'pinia'
import { publicApi } from '../api'

const CACHE_KEY = 'yanshi:site-appearance:v1'
export const DEFAULT_APPEARANCE = Object.freeze({
  brand_name: 'Unbound',
  tagline: '每一份坚持，都在靠近理想。',
  nav_subtitle: '沉潜一日，功不唐捐',
  hero_title: '沉潜一日，功不唐捐。',
  hero_subtitle: '把今天过成一块安静的石头，专注、记录、复盘，然后继续向前。',
  hero_image_url: '',
  hero_cta_label: '开始一次专注',
  hero_cta_path: '/focus',
  primary_color: '#2866d2',
  accent_color: '#8b5cf6',
  background_color: '#f5f7fb',
  wash_color: '#e7efff',
  footer_text: 'Unbound · 专注每一天',
  show_home_hero: false,
})

function merged(config) {
  const next = { ...DEFAULT_APPEARANCE }
  for (const key of Object.keys(next)) {
    if (config && typeof config[key] === typeof next[key]) next[key] = config[key]
  }
  return next
}

export const useAppearanceStore = defineStore('appearance', {
  state: () => ({
    config: { ...DEFAULT_APPEARANCE },
    version: 0,
    isDefault: true,
    loaded: false,
  }),
  getters: {
    brandInitial: (state) => state.config.brand_name === 'Unbound' ? '∞' : (state.config.brand_name || 'U').slice(0, 1),
  },
  actions: {
    apply(config) {
      const c = merged(config)
      this.config = c
      if (typeof document === 'undefined') return
      const root = document.documentElement
      root.style.setProperty('--brand-primary', c.primary_color)
      root.style.setProperty('--brand-accent', c.accent_color)
      root.style.setProperty('--brand-background', c.background_color)
      root.style.setProperty('--brand-wash', c.wash_color)
      root.style.setProperty('--primary', c.primary_color)
      root.style.setProperty('--purple', c.accent_color)
      root.style.setProperty(
        '--primary-grad',
        `linear-gradient(135deg, ${c.primary_color}, ${c.accent_color})`,
      )
      root.style.setProperty('--bg', c.background_color)
      root.dataset.siteAppearance = String(this.version || 0)
      document.title = `${c.brand_name} · 考研学习平台`
    },
    hydrate() {
      try {
        const cached = JSON.parse(localStorage.getItem(CACHE_KEY) || 'null')
        if (cached?.config) {
          this.version = Number(cached.version) || 0
          this.isDefault = !!cached.is_default
          this.apply(cached.config)
        }
      } catch {
        /* 缓存损坏时使用默认品牌 */
      }
    },
    async load() {
      const data = await publicApi.appearance()
      this.version = Number(data.version) || 0
      this.isDefault = !!data.is_default
      this.apply(data.config || {})
      this.loaded = true
      try {
        localStorage.setItem(
          CACHE_KEY,
          JSON.stringify({
            version: this.version,
            is_default: this.isDefault,
            config: this.config,
          }),
        )
      } catch {
        /* 隐私模式下不持久化 */
      }
      return data
    },
  },
})
