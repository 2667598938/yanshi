// @vitest-environment happy-dom
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { publicApi } from '../../../api'
import { DEFAULT_APPEARANCE, useAppearanceStore } from './appearance'

vi.mock('../../../api', () => ({ publicApi: { appearance: vi.fn() } }))

describe('site appearance store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    document.title = '研时'
  })

  it('applies validated colors, brand and derived gradient to the document', () => {
    const store = useAppearanceStore()
    store.apply({
      ...DEFAULT_APPEARANCE,
      brand_name: '研时蓝',
      primary_color: '#2563eb',
      accent_color: '#0ea5e9',
      background_color: '#eff6ff',
      wash_color: '#dbeafe',
    })
    expect(store.brandInitial).toBe('研')
    expect(document.title).toBe('研时蓝 · 考研学习平台')
    expect(document.documentElement.style.getPropertyValue('--brand-primary')).toBe('#2563eb')
    expect(document.documentElement.style.getPropertyValue('--primary-grad')).toContain('#0ea5e9')
    expect(store.config.nav_subtitle).toBe(DEFAULT_APPEARANCE.nav_subtitle)
  })

  it('ignores unknown and wrong-typed cache fields', () => {
    localStorage.setItem(
      'yanshi:site-appearance:v1',
      JSON.stringify({
        version: 7,
        is_default: false,
        config: { ...DEFAULT_APPEARANCE, brand_name: '缓存站点', show_home_hero: 'yes', evil: 'x' },
      }),
    )
    const store = useAppearanceStore()
    store.hydrate()
    expect(store.version).toBe(7)
    expect(store.config.brand_name).toBe('缓存站点')
    expect(store.config.show_home_hero).toBe(false)
    expect(store.config.evil).toBeUndefined()
  })

  it('loads the published version and persists it for the next boot', async () => {
    publicApi.appearance.mockResolvedValue({
      version: 4,
      is_default: false,
      config: { ...DEFAULT_APPEARANCE, brand_name: '线上站', footer_text: '今天也要专注' },
    })
    const store = useAppearanceStore()
    await store.load()
    expect(store.version).toBe(4)
    expect(store.config.brand_name).toBe('线上站')
    expect(store.loaded).toBe(true)
    const cached = JSON.parse(localStorage.getItem('yanshi:site-appearance:v1'))
    expect(cached.version).toBe(4)
    expect(cached.config.footer_text).toBe('今天也要专注')
  })
})
