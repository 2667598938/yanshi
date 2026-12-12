// @vitest-environment happy-dom
// 回归：手机端场景条必须换行，不能靠无提示横向滚动把最后一个场景裁掉。
import { readFileSync } from 'node:fs'
import { afterEach, expect, it } from 'vitest'

import { activeNavigation, desktopLinks, mobileLinks } from '../src/router/navigation'

const aiCSS = readFileSync('src/assets/styles/ai-neural.css', 'utf8')
let style
let host

afterEach(() => {
  host?.remove()
  style?.remove()
  host = null
  style = null
  window.happyDOM.setViewport({ width: 1024, height: 768 })
})

function renderSceneBar(width) {
  window.happyDOM.settings.disableComputedStyleRendering = false
  window.happyDOM.setViewport({ width, height: 844 })
  style = document.createElement('style')
  style.textContent = aiCSS
  document.head.append(style)
  host = document.createElement('div')
  host.className = 'ai-wrap neural state-idle'
  host.innerHTML =
    '<div class="scene-bar">' +
    '<button class="scene-chip on">考研答疑</button><button class="scene-chip">通用问答</button>' +
    '<button class="scene-chip">作文批改</button><button class="scene-chip">计划生成</button>' +
    '<button class="scene-chip">学习复盘</button></div>'
  document.body.append(host)
  return getComputedStyle(host.querySelector('.scene-bar'))
}

it.each([390, 430])('%ipx 手机宽度下场景条换行而不是隐藏最后一项', (width) => {
  const bar = renderSceneBar(width)
  expect(bar.flexWrap).toBe('wrap')
  expect(bar.overflowX).not.toBe('auto')
})

it.each([390, 960, 1280, 1440])(
  '%ipx 聊天工作区使用可收缩的输入栏，阅读内容在本地滚动',
  (width) => {
    renderSceneBar(width)
    host.className = 'ai-wrap ai-assistant'
    host.innerHTML =
      '<div class="ai-workspace"><div class="scene-bar"></div><div class="chat-scroll"></div>' +
      '<div class="composer-controls"><button>附件</button><button>自动选择</button><button>发送</button></div>' +
      '<div class="md"><div class="md-table"></div><div class="katex-display"></div><pre></pre></div>' +
      '<details class="ai-receipt-details"><summary>供应商明细</summary></details></div>'
    expect(getComputedStyle(host.querySelector('.scene-bar')).flexWrap).toBe('wrap')
    expect(getComputedStyle(host.querySelector('.composer-controls')).gridTemplateColumns).toBe(
      'auto minmax(0, 1fr) auto',
    )
    expect(getComputedStyle(host.querySelector('.chat-scroll')).overflow).toBe('auto')
    expect(getComputedStyle(host.querySelector('.ai-receipt-details')).overflowWrap).toBe(
      'anywhere',
    )
    for (const element of host.querySelector('.md').children)
      expect(getComputedStyle(element).overflowX).toBe('auto')
  },
)

it('移动端六项导航和桌面侧栏均将 AI 作为独立一级入口', () => {
  expect(mobileLinks.map((link) => link.id)).toEqual([
    'home',
    'review',
    'focus',
    'companion',
    'ai',
    'me',
  ])
  expect(desktopLinks.find((link) => link.id === 'ai')).toMatchObject({
    to: '/ai',
    label: 'AI 助教',
  })
  expect(activeNavigation({ path: '/ai/settings', meta: {} })).toBe('ai')
})

it.each([375, 1440])('%ipx 输入栏主操作在发送、停止时均保留完整触控面积', (width) => {
  renderSceneBar(width)
  host.className = 'ai-wrap ai-assistant'
  host.innerHTML =
    '<div class="composer-controls"><button class="composer-control attachment-trigger">附件</button><button class="composer-control model-trigger">当前模型</button><button class="send-btn">发送</button></div>'
  for (const button of host.querySelectorAll('button')) {
    expect(getComputedStyle(button).minWidth).toBe('44px')
    expect(getComputedStyle(button).minHeight).toBe('44px')
  }
  const send = host.querySelector('.send-btn')
  send.classList.add('stop')
  expect(getComputedStyle(send).minHeight).toBe('44px')
})
