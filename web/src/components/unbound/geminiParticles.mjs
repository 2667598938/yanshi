// Gemini-style particle layer drawn on top of the approved fluid canvas.
// Pure helpers (profiles / counts / stepping) are exported for unit tests;
// drawing takes any Canvas2D-like context. No new dependencies.
//
// Coordinates are normalized to the fluid canvas (x: 0..1, y: 0..1); the
// fluid centre (360, 220) of the 720x480 backing store is (0.5, 0.458).

export const PARTICLE_CENTER = { x: 0.5, y: 0.458 }

// Per-state behaviour. `attractor`: how particles are pulled around.
//  drift  – slow wander, no pull (idle / blocked)
//  gather – spiral pull toward the centre (listening / thinking)
//  stream – gather plus a left-to-right flow (streaming output)
//  rise   – upward flow, wraps at the bottom (upload)
//  wave   – horizontal bands that undulate (voice transcription)
//  rows   – settle onto scan rows (document processing)
const PROFILES = {
  idle: {
    attractor: 'drift',
    speed: 0.35,
    pull: 0.0,
    swirl: 0.1,
    glow: 0.55,
    sparkle: 0.5,
    alpha: 0.75,
    saturation: 85,
    hue: [222, 268],
    fps: 30,
    pointer: 0.6,
  },
  listening: {
    attractor: 'gather',
    speed: 0.55,
    pull: 0.35,
    swirl: 0.25,
    glow: 0.75,
    sparkle: 0.7,
    alpha: 0.9,
    saturation: 88,
    hue: [218, 262],
    fps: 30,
    pointer: 0.8,
  },
  thinking: {
    attractor: 'gather',
    speed: 1.0,
    pull: 1.1,
    swirl: 0.85,
    glow: 1.0,
    sparkle: 1.0,
    alpha: 1.0,
    saturation: 90,
    hue: [224, 282],
    fps: 30,
    pointer: 0.7,
  },
  streaming: {
    attractor: 'stream',
    speed: 1.25,
    pull: 0.55,
    swirl: 0.45,
    glow: 1.0,
    sparkle: 1.0,
    alpha: 1.0,
    saturation: 90,
    hue: [205, 275],
    fps: 30,
    pointer: 0.5,
  },
  uploading: {
    attractor: 'rise',
    speed: 0.9,
    pull: 0.25,
    swirl: 0.15,
    glow: 0.8,
    sparkle: 0.7,
    alpha: 0.95,
    saturation: 88,
    hue: [195, 245],
    fps: 30,
    pointer: 0.6,
  },
  voice: {
    attractor: 'wave',
    speed: 0.8,
    pull: 0.5,
    swirl: 0.05,
    glow: 0.85,
    sparkle: 0.8,
    alpha: 0.95,
    saturation: 88,
    hue: [248, 318],
    fps: 30,
    pointer: 0.6,
  },
  document: {
    attractor: 'rows',
    speed: 0.7,
    pull: 0.8,
    swirl: 0.05,
    glow: 0.75,
    sparkle: 0.6,
    alpha: 0.9,
    saturation: 80,
    hue: [178, 232],
    fps: 30,
    pointer: 0.5,
  },
  loading: {
    attractor: 'gather',
    speed: 0.4,
    pull: 0.3,
    swirl: 0.2,
    glow: 0.5,
    sparkle: 0.4,
    alpha: 0.7,
    saturation: 70,
    hue: [220, 260],
    fps: 20,
    pointer: 0.4,
  },
  // Model unavailable: desaturated, dim, near-static. Must never read as
  // "ready to chat", so no bright glow and almost no motion.
  blocked: {
    attractor: 'drift',
    speed: 0.08,
    pull: 0.0,
    swirl: 0.02,
    glow: 0.18,
    sparkle: 0.12,
    alpha: 0.45,
    saturation: 28,
    hue: [218, 248],
    fps: 10,
    pointer: 0.15,
  },
}

// Fluid drawing modes (approvedFluidRenderer) that real business states use.
const MODE_STATES = {
  0: 'idle',
  2: 'thinking',
  6: 'uploading',
  7: 'document',
  11: 'voice',
  12: 'voice',
  16: 'streaming',
}

export function particleStateForMode(mode) {
  return MODE_STATES[mode] ?? 'idle'
}

export function particleProfile(state) {
  return PROFILES[state] ?? PROFILES.idle
}

export const PARTICLE_COUNT_CAPS = { full: 140, compact: 40, reducedMotion: 28 }

/**
 * Adaptive particle budget: scaled by rendered area and devicePixelRatio,
 * trimmed on low-core / low-memory / data-saver devices, hard-capped.
 */
export function resolveParticleCount({
  width = 430,
  height = 255,
  dpr = 1,
  compact = false,
  hardwareConcurrency = 8,
  deviceMemory = 8,
  saveData = false,
  reducedMotion = false,
} = {}) {
  if (reducedMotion) return PARTICLE_COUNT_CAPS.reducedMotion
  const areaScale = Math.min(1, Math.max(0.35, (width * height) / (430 * 255)))
  const dprScale = Math.min(1.25, Math.max(0.7, dpr / 2 + 0.5))
  let count = (compact ? 44 : 150) * areaScale * dprScale
  if (hardwareConcurrency <= 4) count *= 0.65
  if (hardwareConcurrency <= 2) count *= 0.7
  if (deviceMemory && deviceMemory <= 2) count *= 0.6
  else if (deviceMemory && deviceMemory <= 4) count *= 0.8
  if (saveData) count *= 0.5
  const cap = compact ? PARTICLE_COUNT_CAPS.compact : PARTICLE_COUNT_CAPS.full
  return Math.max(compact ? 12 : 24, Math.min(cap, Math.round(count)))
}

// Deterministic RNG so the field is stable across re-renders and testable.
export function mulberry32(seed) {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

export function createParticleField(count, seed = 20261209) {
  const rand = mulberry32(seed)
  return Array.from({ length: count }, (_, i) => {
    // Golden-angle disc around the centre, like the fluid's own dust.
    const angle = i * 2.399963 + rand() * 0.6
    const radius = 0.08 + 0.4 * Math.sqrt(rand())
    return {
      x: PARTICLE_CENTER.x + radius * Math.cos(angle),
      y: PARTICLE_CENTER.y + radius * 0.72 * Math.sin(angle),
      vx: 0,
      vy: 0,
      size: 0.7 + rand() * 1.9,
      hueMix: rand(),
      phase: rand() * Math.PI * 2,
      twinkleSpeed: 0.6 + rand() * 1.8,
      sparkle: i % 7 === 0,
      row: i % 6,
    }
  })
}

const clampSpeed = (p, max) => {
  const v = Math.hypot(p.vx, p.vy)
  if (v > max) {
    p.vx = (p.vx / v) * max
    p.vy = (p.vy / v) * max
  }
}

/**
 * Advance particles by dt seconds. `pointer` is {x, y, strength} in
 * normalized coords or null; nearby particles are gently repelled and
 * brightened (brightness handled at draw time via the same distance).
 */
export function stepParticles(particles, dt, profile, time = 0, pointer = null) {
  const step = Math.min(dt, 0.05) // tab-switch / jank guard
  const maxSpeed = 0.16 * profile.speed + 0.01
  for (const p of particles) {
    const dx = PARTICLE_CENTER.x - p.x
    const dy = PARTICLE_CENTER.y - p.y
    const dist = Math.hypot(dx, dy) || 1e-4
    // Keep a breathing orbit instead of collapsing onto the centre point.
    const orbit = 0.16 + 0.1 * Math.sin(time * 0.5 + p.phase)
    const radial = (dist - orbit) * profile.pull
    p.vx += (dx / dist) * radial * step
    p.vy += (dy / dist) * radial * step
    // Tangential swirl.
    p.vx += (-dy / dist) * profile.swirl * 0.05 * step
    p.vy += (dx / dist) * profile.swirl * 0.05 * step
    // Gentle wander so idle never looks frozen.
    p.vx += Math.sin(time * 0.7 + p.phase) * 0.008 * profile.speed * step * 10
    p.vy += Math.cos(time * 0.6 + p.phase * 1.3) * 0.008 * profile.speed * step * 10

    if (profile.attractor === 'rise') p.vy -= 0.09 * step
    if (profile.attractor === 'stream') p.vx += 0.07 * step
    if (profile.attractor === 'wave') {
      const bandY = 0.24 + (p.row % 4) * 0.15 + 0.05 * Math.sin(time * 2.2 + p.x * 9 + p.phase)
      p.vy += (bandY - p.y) * profile.pull * 2.2 * step
      p.vx += 0.02 * step
    }
    if (profile.attractor === 'rows') {
      const rowY = 0.18 + p.row * 0.115
      p.vy += (rowY - p.y) * profile.pull * 2.4 * step
      p.vx += Math.sin(time * 1.4 + p.phase) * 0.02 * step
    }

    if (pointer && pointer.strength > 0) {
      const px = p.x - pointer.x
      const py = p.y - pointer.y
      const pd = Math.hypot(px, py)
      const radius = 0.26
      if (pd > 1e-4 && pd < radius) {
        const force = (1 - pd / radius) * 0.55 * profile.pointer * pointer.strength
        p.vx += (px / pd) * force * step
        p.vy += (py / pd) * force * step
      }
    }

    p.vx *= 0.92
    p.vy *= 0.92
    clampSpeed(p, maxSpeed)
    p.x += p.vx * step * 3
    p.y += p.vy * step * 3

    // Wrap flows; soft-bounce everything else inside the canvas.
    if (profile.attractor === 'rise' && p.y < -0.03) {
      p.y = 1.03
      p.vy = 0
    }
    if (profile.attractor === 'stream' && p.x > 1.03) {
      p.x = -0.03
      p.vx = 0
    }
    if (p.x < 0.01) {
      p.x = 0.01
      p.vx = Math.abs(p.vx)
    }
    if (p.x > 0.99) {
      p.x = 0.99
      p.vx = -Math.abs(p.vx)
    }
    if (p.y < 0.01) {
      p.y = 0.01
      p.vy = Math.abs(p.vy)
    }
    if (p.y > 0.99) {
      p.y = 0.99
      p.vy = -Math.abs(p.vy)
    }
  }
  return particles
}

function star(g, x, y, r, fill) {
  g.beginPath()
  g.moveTo(x, y - r)
  g.quadraticCurveTo(x, y, x + r, y)
  g.quadraticCurveTo(x, y, x, y + r)
  g.quadraticCurveTo(x, y, x - r, y)
  g.quadraticCurveTo(x, y, x, y - r)
  g.fillStyle = fill
  g.fill()
}

/**
 * Draw the blue-violet halo, particles and star sparkles.
 * `dark` switches to additive blending + lighter hues; light theme uses
 * deeper hues at lower alpha so it stays visible without washing out text.
 */
export function drawGeminiParticles(
  g,
  particles,
  { width, height, time = 0, profile, dark = false, pointer = null },
) {
  const [hueA, hueB] = profile.hue
  const cx = PARTICLE_CENTER.x * width
  const cy = PARTICLE_CENTER.y * height
  g.save()
  if (dark) g.globalCompositeOperation = 'lighter'

  // Layered halo: violet core offset against a blue wash (Gemini gradient).
  const haloAlpha = (dark ? 0.34 : 0.2) * profile.glow
  for (const [hx, hy, r, hue] of [
    [cx - width * 0.1, cy, width * 0.42, hueA],
    [cx + width * 0.12, cy - height * 0.06, width * 0.38, hueB],
  ]) {
    const grad = g.createRadialGradient(hx, hy, 0, hx, hy, r)
    grad.addColorStop(0, `hsla(${hue}, ${profile.saturation}%, ${dark ? 68 : 62}%, ${haloAlpha})`)
    grad.addColorStop(
      0.55,
      `hsla(${hue}, ${profile.saturation}%, ${dark ? 62 : 58}%, ${haloAlpha * 0.35})`,
    )
    grad.addColorStop(1, `hsla(${hue}, ${profile.saturation}%, 60%, 0)`)
    g.fillStyle = grad
    g.fillRect(hx - r, hy - r, r * 2, r * 2)
  }

  for (const p of particles) {
    const twinkle = 0.55 + 0.45 * Math.sin(time * p.twinkleSpeed + p.phase) ** 2
    let boost = 1
    if (pointer && pointer.strength > 0) {
      const pd = Math.hypot(p.x - pointer.x, p.y - pointer.y)
      if (pd < 0.26) boost = 1 + (1 - pd / 0.26) * 0.9 * pointer.strength
    }
    const hue = hueA + (hueB - hueA) * p.hueMix
    const alpha = Math.min(1, profile.alpha * twinkle * boost * (dark ? 0.95 : 0.8))
    const x = p.x * width
    const y = p.y * height
    const r = p.size * (width / 720) * (0.8 + 0.4 * twinkle) * Math.min(1.5, boost)
    g.beginPath()
    g.arc(x, y, Math.max(0.4, r), 0, Math.PI * 2)
    g.fillStyle = `hsla(${hue}, ${profile.saturation}%, ${dark ? 76 : 58}%, ${alpha})`
    g.fill()
    if (p.sparkle && profile.sparkle > 0) {
      const flare = Math.max(0, Math.sin(time * p.twinkleSpeed * 0.7 + p.phase)) ** 3
      const sr = (4 + 9 * flare) * (width / 720) * profile.sparkle * Math.min(1.4, boost)
      if (sr > 1.2) {
        star(
          g,
          x,
          y,
          sr,
          `hsla(${hue}, ${Math.min(100, profile.saturation + 5)}%, ${dark ? 88 : 66}%, ${Math.min(1, alpha * flare * 1.4)})`,
        )
      }
    }
  }
  g.restore()
}
