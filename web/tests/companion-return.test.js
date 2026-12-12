import { it, expect, vi } from 'vitest'
import { leaveCompanion } from '../src/utils/companionReturn'
it.each([
  [null, false],
  ['//other.invalid', false],
  ['/unknown', false],
  ['/rooms', true],
])('honors app history %s', (back, accepted) => {
  const router = {
    options: { history: { state: { back } } },
    resolve: (p) => ({ matched: p === '/rooms' ? [{}] : [] }),
    back: vi.fn(),
    replace: vi.fn(),
  }
  leaveCompanion(router, '/')
  if (accepted) expect(router.back).toHaveBeenCalledOnce()
  else expect(router.replace).toHaveBeenCalledWith('/')
})
