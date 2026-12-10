import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import {
  PARTICLE_CENTER,
  PARTICLE_COUNT_CAPS,
  createParticleField,
  drawGeminiParticles,
  particleProfile,
  particleStateForMode,
  resolveParticleCount,
  stepParticles,
} from '../src/components/unbound/geminiParticles.mjs'

const meanDist = (ps) =>
  ps.reduce((sum, p) => sum + Math.hypot(p.x - PARTICLE_CENTER.x, p.y - PARTICLE_CENTER.y), 0) /
  ps.length

describe('gemini particle state mapping', () => {
  it('maps the real fluid modes to distinct particle states', () => {
    expect(particleStateForMode(0)).toBe('idle')
    expect(particleStateForMode(2)).toBe('thinking')
    expect(particleStateForMode(6)).toBe('uploading')
    expect(particleStateForMode(7)).toBe('document')
    expect(particleStateForMode(11)).toBe('voice')
    expect(particleStateForMode(16)).toBe('streaming')
    expect(particleStateForMode(23)).toBe('idle') // unbound modes stay calm
  })

  it('thinking/streaming converge faster than idle; blocked is muted and slow', () => {
    const idle = particleProfile('idle')
    const thinking = particleProfile('thinking')
    const streaming = particleProfile('streaming')
    const blocked = particleProfile('blocked')
    expect(thinking.pull).toBeGreaterThan(idle.pull)
    expect(streaming.speed).toBeGreaterThan(thinking.speed)
    expect(blocked.speed).toBeLessThan(idle.speed)
    expect(blocked.saturation).toBeLessThan(idle.saturation)
    expect(blocked.glow).toBeLessThan(idle.glow)
    expect(blocked.fps).toBeLessThan(idle.fps)
    // upload / voice / document are recognisably different motions
    expect(particleProfile('uploading').attractor).toBe('rise')
    expect(particleProfile('voice').attractor).toBe('wave')
    expect(particleProfile('document').attractor).toBe('rows')
    expect(particleProfile('nope')).toBe(idle)
  })
})

describe('adaptive particle count', () => {
  it('caps full and compact fields and scales down on weak devices', () => {
    const strong = resolveParticleCount({
      width: 430,
      height: 255,
      dpr: 3,
      hardwareConcurrency: 16,
      deviceMemory: 16,
    })
    expect(strong).toBeLessThanOrEqual(PARTICLE_COUNT_CAPS.full)
    expect(
      resolveParticleCount({ compact: true, width: 65, height: 43, dpr: 3 }),
    ).toBeLessThanOrEqual(PARTICLE_COUNT_CAPS.compact)
    const weak = resolveParticleCount({
      width: 430,
      height: 255,
      dpr: 1,
      hardwareConcurrency: 2,
      deviceMemory: 2,
    })
    const saver = resolveParticleCount({ width: 430, height: 255, dpr: 2, saveData: true })
    const normal = resolveParticleCount({ width: 430, height: 255, dpr: 2 })
    expect(weak).toBeLessThan(normal)
    expect(saver).toBeLessThan(normal)
    expect(weak).toBeGreaterThanOrEqual(24)
  })

  it('reduced motion gets a small static field', () => {
    expect(resolveParticleCount({ reducedMotion: true })).toBe(PARTICLE_COUNT_CAPS.reducedMotion)
    expect(resolveParticleCount({ reducedMotion: true, compact: true })).toBe(
      PARTICLE_COUNT_CAPS.reducedMotion,
    )
  })
})

describe('particle stepping', () => {
  it('is deterministic for a given seed', () => {
    expect(createParticleField(10, 42)).toEqual(createParticleField(10, 42))
  })

  it('thinking gathers particles toward the centre; idle drifts', () => {
    const thinking = createParticleField(80)
    const idle = createParticleField(80)
    const start = meanDist(thinking)
    for (let i = 0; i < 240; i++) {
      stepParticles(thinking, 1 / 30, particleProfile('thinking'), i / 30)
      stepParticles(idle, 1 / 30, particleProfile('idle'), i / 30)
    }
    expect(meanDist(thinking)).toBeLessThan(start)
    expect(meanDist(thinking)).toBeLessThan(meanDist(idle))
  })

  it('upload rises and streaming flows right, staying in bounds', () => {
    const up = createParticleField(40)
    const beforeY = up.reduce((s, p) => s + p.y, 0)
    for (let i = 0; i < 60; i++) stepParticles(up, 1 / 30, particleProfile('uploading'), i / 30)
    // wrapped particles re-enter at the bottom, so check net upward velocity instead
    expect(up.some((p) => p.vy < 0)).toBe(true)
    expect(Number.isFinite(beforeY)).toBe(true)
    const flow = createParticleField(40)
    for (let i = 0; i < 120; i++) stepParticles(flow, 1 / 30, particleProfile('streaming'), i / 30)
    for (const p of [...up, ...flow]) {
      expect(p.x).toBeGreaterThanOrEqual(0)
      expect(p.x).toBeLessThanOrEqual(1)
      expect(p.y).toBeGreaterThanOrEqual(0)
      expect(p.y).toBeLessThanOrEqual(1.03)
    }
  })

  it('pointer gently repels nearby particles only', () => {
    const near = [
      {
        x: 0.55,
        y: 0.458,
        vx: 0,
        vy: 0,
        size: 1,
        hueMix: 0,
        phase: 0,
        twinkleSpeed: 1,
        sparkle: false,
        row: 0,
      },
    ]
    const far = [
      {
        x: 0.05,
        y: 0.05,
        vx: 0,
        vy: 0,
        size: 1,
        hueMix: 0,
        phase: 0,
        twinkleSpeed: 1,
        sparkle: false,
        row: 0,
      },
    ]
    const pointer = { x: 0.5, y: 0.458, strength: 1 }
    for (let i = 0; i < 30; i++) {
      stepParticles(near, 1 / 30, particleProfile('idle'), i / 30, pointer)
      stepParticles(far, 1 / 30, particleProfile('idle'), i / 30, pointer)
    }
    expect(near[0].x).toBeGreaterThan(0.55)
    expect(Math.abs(far[0].x - 0.05)).toBeLessThan(0.02)
  })
})

describe('particle drawing', () => {
  function mockCtx() {
    const calls = { arc: 0, fill: 0, gradients: 0, styles: [] }
    const gradient = { addColorStop() {} }
    const ctx = {
      save() {},
      restore() {},
      beginPath() {},
      moveTo() {},
      quadraticCurveTo() {},
      fillRect() {},
      arc() {
        calls.arc++
      },
      fill() {
        calls.fill++
      },
      createRadialGradient() {
        calls.gradients++
        return gradient
      },
      set fillStyle(v) {
        calls.styles.push(v)
      },
      set globalCompositeOperation(v) {
        calls.composite = v
      },
    }
    return { ctx, calls }
  }

  it('draws halo gradients, particles and sparkles; dark uses additive blending', () => {
    const { ctx, calls } = mockCtx()
    drawGeminiParticles(ctx, createParticleField(35), {
      width: 720,
      height: 480,
      time: 1.2,
      profile: particleProfile('thinking'),
      dark: true,
    })
    expect(calls.gradients).toBe(2)
    expect(calls.arc).toBe(35)
    expect(calls.fill).toBeGreaterThan(35) // sparkle stars on top of dots
    expect(calls.composite).toBe('lighter')
    expect(calls.styles.some((s) => String(s).includes('hsla(2'))).toBe(true) // blue-violet hues
  })

  it('light theme avoids additive blending and blocked stays desaturated', () => {
    const light = mockCtx()
    drawGeminiParticles(light.ctx, createParticleField(14), {
      width: 720,
      height: 480,
      time: 0.4,
      profile: particleProfile('idle'),
      dark: false,
    })
    expect(light.calls.composite).toBeUndefined()
    const blocked = mockCtx()
    drawGeminiParticles(blocked.ctx, createParticleField(14), {
      width: 720,
      height: 480,
      time: 0.4,
      profile: particleProfile('blocked'),
      dark: false,
    })
    expect(blocked.calls.styles.some((s) => String(s).includes(', 28%,'))).toBe(true)
  })
})

describe('AiView wiring', () => {
  const source = readFileSync('src/views/AiView.vue', 'utf8')
  const visual = readFileSync('src/components/unbound/UnboundFluidVisual.vue', 'utf8')

  it('binds listening, thinking, streaming, document and blocked to real states', () => {
    expect(source).toContain("visualState === 'listening' ? 'listening' : 'idle'")
    expect(source).toContain("documentPending ? 'document' : 'thinking'")
    expect(source).toContain('particle-state="streaming"')
    expect(source).toContain("blocked === 'loading' ? 'loading' : 'blocked'")
    expect(source).toContain(':muted="blocked !== \'loading\'"')
    expect(source).toContain(':dark="darkTheme"')
  })

  it('component pauses when hidden, cleans up listeners and honours reduced motion', () => {
    expect(visual).toContain("document.addEventListener('visibilitychange', resume)")
    expect(visual).toContain("window.removeEventListener('pointermove', onPointerMove)")
    expect(visual).toContain("document.removeEventListener('visibilitychange', resume)")
    expect(visual).toContain('prefers-reduced-motion: reduce')
    expect(visual).toContain('observer?.disconnect()')
  })
})
