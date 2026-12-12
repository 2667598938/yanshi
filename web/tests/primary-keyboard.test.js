// @vitest-environment happy-dom
import { afterEach, expect, it, vi } from 'vitest'
import { enterPrimaryPage } from '../src/router/primaryKeyboard'
function setup() {
  document.body.innerHTML =
    '<a id="origin" href="/review">复盘</a><main id="main-content" tabindex="-1"><button>内容</button></main>'
  const origin = document.getElementById('origin')
  origin.focus()
  return {
    origin,
    evt: { key: 'Enter', currentTarget: origin, preventDefault: vi.fn() },
    router: { push: vi.fn().mockResolvedValue(undefined) },
  }
}
afterEach(() => {
  document.body.innerHTML = ''
})
it('已完成路由的键盘激活进入正文，不执行二次点击', async () => {
  const { evt, router } = setup()
  await enterPrimaryPage(evt, router, '/review')
  expect(evt.preventDefault).toHaveBeenCalledOnce()
  expect(router.push).toHaveBeenCalledExactlyOnceWith('/review')
  expect(document.activeElement.id).toBe('main-content')
})
it('保留组合键和输入法，不劫持链接', async () => {
  const { evt, router, origin } = setup()
  for (const extra of [{ ctrlKey: true }, { isComposing: true }, { key: 'Tab' }])
    await enterPrimaryPage({ ...evt, ...extra }, router, '/review')
  expect(router.push).not.toHaveBeenCalled()
  expect(document.activeElement).toBe(origin)
})
it('路由加载期间若用户另选焦点，不抢回', async () => {
  const { evt, router } = setup()
  const dest = document.querySelector('button')
  router.push.mockImplementation(async () => dest.focus())
  await enterPrimaryPage(evt, router, '/review')
  expect(document.activeElement).toBe(dest)
})
