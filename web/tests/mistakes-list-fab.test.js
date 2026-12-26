// @vitest-environment happy-dom
// W2：错题本列表浮动“记错题”按钮不得盖住最后一条卡片。
// 根因：.fab-add 固定在视口右下角（手机端底边在底栏上方 18px，顶边在
// 视口底 136px 处；桌面端顶边在 74px 处），而页面底部留白只有
// 94px / 36px，只够让开底栏。修法是给列表容器 .mk-list 补
// padding-bottom（按钮高 + 间距 + 安全区），按钮位置与样式不动。
// 像素级验证另见 Playwright 真机截图（390px 滚动到底 + 桌面 1919px）。
import { readFileSync } from 'node:fs'
import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { getActivePinia } from 'pinia'

const mocks = vi.hoisted(() => ({ push: vi.fn(), back: vi.fn(), toast: vi.fn() }))
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: mocks.push, back: mocks.back }),
  useRoute: () => ({ query: {} }),
}))
vi.mock('../src/shared/composables/useToast', () => ({ useToast: () => ({ toast: mocks.toast }) }))
vi.mock('../src/platform/sync/engine', () => ({ enqueueRecord: vi.fn(), enqueueDelete: vi.fn() }))

import MistakesView from '../src/features/study/pages/MistakesView.vue'
import { useSubjectsStore } from '../src/features/study/stores/subjects'
import { useMistakesStore } from '../src/features/study/stores/mistakes'

let wrapper
beforeEach(async () => {
  useSubjectsStore().list = [
    { id: 'math', name: '数学', color: '#2563eb', icon: 'sigma', archived: 0, order: 0 },
  ]
  useMistakesStore().list = [
    {
      id: 'm1',
      subjectId: 'math',
      chapter: '极限',
      reason: 'concept',
      tags: ['高频'],
      content: '第一道错题内容',
      stage: 0,
      mastered: 0,
      nextReviewAt: Date.now() + 3600000,
      images: [],
    },
    {
      id: 'm2',
      subjectId: 'math',
      chapter: '积分',
      reason: 'concept',
      tags: [],
      content: '第二道错题内容',
      stage: 0,
      mastered: 0,
      nextReviewAt: Date.now() + 3600000,
      images: [],
    },
    {
      id: 'm3',
      subjectId: 'math',
      chapter: '级数',
      reason: 'careless',
      tags: [],
      content: '最后一条错题内容',
      stage: 0,
      mastered: 0,
      nextReviewAt: Date.now() + 3600000,
      images: [],
    },
  ]
})
afterEach(() => {
  wrapper?.unmount()
})

it('列表容器底部留白盖过浮动按钮高度，最后一条卡片能滑到按钮上方', async () => {
  wrapper = mount(MistakesView, {
    global: { plugins: [getActivePinia()], stubs: { BlobImage: true, SubjectIcon: true } },
  })
  await flushPromises()
  expect(wrapper.findAll('.mk-card')).toHaveLength(3)
  expect(wrapper.findAll('.mk-card')[2].text()).toContain('最后一条错题内容')
  // 按钮位置与样式不动：仍是右下角固定浮动按钮
  const fab = wrapper.get('.fab-add')
  expect(fab.attributes('aria-label')).toBe('记一道错题')
  // 本仓库的 vitest 环境不注入 SFC <style>（document.styleSheets 为空），
  // 无法用 getComputedStyle 断言；按 ai-responsive.test.js 的先例，
  // 直接断言组件源码里的 .mk-list 规则。像素级验证另见 Playwright 真机截图。
  // 留白 ≥ 按钮高 50px + 底边距 20px + 间距，覆盖手机端按钮顶边
  // （视口底 136px）与桌面端（74px）
  const source = readFileSync('src/features/study/pages/MistakesView.vue', 'utf8')
  const mkListRule = source.match(/\.mk-list\s*\{[^}]*\}/)?.[0] || ''
  expect(mkListRule).toContain('padding-bottom: calc(96px + env(safe-area-inset-bottom))')
  // 按钮本身的规则未被改动
  expect(source).toContain('bottom: calc(20px + env(safe-area-inset-bottom))')
})

it('点浮动按钮进记错题页', async () => {
  wrapper = mount(MistakesView, {
    global: { plugins: [getActivePinia()], stubs: { BlobImage: true, SubjectIcon: true } },
  })
  await flushPromises()
  await wrapper.get('.fab-add').trigger('click')
  expect(mocks.push).toHaveBeenCalledWith('/mistake/edit')
})
