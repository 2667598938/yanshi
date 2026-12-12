import { afterEach, describe, expect, it, vi } from 'vitest'
import { createFluidRenderer } from '../src/components/unbound/approvedFluidRenderer.mjs'

afterEach(() => vi.unstubAllGlobals())

describe('owner-approved fluid motion renderer', () => {
  it('executes all 24 drawing modes at transition and steady-state times', () => {
    const gradient = { addColorStop() {} }
    const ctx = new Proxy(
      {
        createRadialGradient: () => gradient,
        createLinearGradient: () => gradient,
      },
      {
        get(target, key) {
          return key in target ? target[key] : () => {}
        },
        set(target, key, value) {
          target[key] = value
          return true
        },
      },
    )
    const copyFrame = vi.fn()
    vi.stubGlobal('document', {
      createElement: () => ({ getContext: () => ({ drawImage: copyFrame }) }),
    })
    const renderer = createFluidRenderer(ctx, { width: 720, height: 480 })
    for (let mode = 0; mode < 24; mode++) {
      renderer.setMode(mode)
      for (const elapsed of [0, 0.5, 2, 5]) {
        expect(() => renderer.render(12, elapsed)).not.toThrow()
      }
    }
    expect(copyFrame).toHaveBeenCalledTimes(23)
    renderer.dispose()
  })
})
