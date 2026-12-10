// @vitest-environment happy-dom
// 首页 R3 动效层：homeMotion 工具 + 相册网格/详情/缩放 + dock 指示对齐。
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'

vi.mock('../src/components/BlobImage.vue', () => ({
  default: { props: ['src'], template: '<img class="blob-image" :src="src" />' },
}))

import { motion, moveIndicator, numberMotion } from '../src/utils/homeMotion.mjs'
import CampusAlbum from '../src/components/CampusAlbum.vue'

afterEach(() => {
  vi.restoreAllMocks()
  document.body.innerHTML = ''
})

describe('homeMotion', () => {
  it('motion 在 reduced-motion 时跳过动画', () => {
    vi.spyOn(window, 'matchMedia').mockReturnValue({ matches: true })
    const el = document.createElement('div')
    el.animate = vi.fn()
    expect(motion(el, [{ opacity: 0 }, { opacity: 1 }])).toBeNull()
    expect(el.animate).not.toHaveBeenCalled()
  })

  it('numberMotion 先写入真实值再动画，同值不动画', () => {
    vi.spyOn(window, 'matchMedia').mockReturnValue({ matches: false })
    const el = document.createElement('strong')
    el.animate = vi.fn(() => ({ finished: Promise.resolve(), cancel: vi.fn() }))
    numberMotion(el, 3, 5)
    expect(el.textContent).toBe('5')
    expect(el.animate).toHaveBeenCalledOnce()
    expect(numberMotion(el, 5, 5)).toBeNull()
  })

  it('moveIndicator 对齐目标宽度与位移，缺目标时返回 false', () => {
    const indicator = document.createElement('i')
    const target = document.createElement('a')
    const container = document.createElement('nav')
    target.getBoundingClientRect = () => ({ left: 120, width: 64 })
    container.getBoundingClientRect = () => ({ left: 20, width: 320 })
    expect(moveIndicator(indicator, target, container)).toBe(true)
    expect(indicator.style.width).toBe('64px')
    expect(indicator.style.transform).toBe('translateX(100px)')
    expect(moveIndicator(indicator, null, container)).toBe(false)
  })
})

describe('CampusAlbum R3 网格入口', () => {
  const school = {
    name: '复旦大学',
    city: '上海',
    logo: 'fu-logo',
    album: ['fu-1', 'fu-2', 'fu-3'],
  }

  it('grid 先看缩略图，点图进详情，可缩放并返回全部照片', async () => {
    const wrapper = mount(CampusAlbum, {
      attachTo: document.body,
      props: { school, image: 'fu-1', index: 0, initialView: 'grid' },
      global: { stubs: { Teleport: true } },
    })
    const thumbs = wrapper.findAll('.campus-thumb')
    expect(thumbs).toHaveLength(3)

    await thumbs[1].trigger('click')
    expect(wrapper.emitted('select')).toEqual([[1]])
    expect(wrapper.find('.campus-stage').exists()).toBe(true)
    // 详情缩放控件在非全屏也可用（R3 放大/缩小）
    expect(wrapper.find('button[aria-label="放大照片"]').exists()).toBe(true)

    await wrapper.get('.campus-all').trigger('click')
    expect(wrapper.findAll('.campus-thumb')).toHaveLength(3)
    wrapper.unmount()
  })

  it('默认仍是详情直达（梦校墙行为不变）', () => {
    const wrapper = mount(CampusAlbum, {
      attachTo: document.body,
      props: { school, image: 'fu-1', index: 0 },
      global: { stubs: { Teleport: true } },
    })
    expect(wrapper.find('.campus-stage').exists()).toBe(true)
    expect(wrapper.find('.campus-grid').exists()).toBe(false)
    wrapper.unmount()
  })
})
