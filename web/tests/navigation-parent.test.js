// @vitest-environment happy-dom
import { expect, it } from 'vitest'
import router from '../src/router'
import { activeNavigation, desktopLinks, mobileLinks } from '../src/router/navigation'

it.each([
  ['/overview', 'home'],
  ['/activities', 'me'],
])('%s keeps its section highlighted', (path, section) => {
  const selected = activeNavigation(router.resolve(path))
  expect(selected).toBe(section)
  for (const links of [desktopLinks, mobileLinks]) {
    expect(links.filter((link) => link.id === selected)).toHaveLength(1)
  }
})
