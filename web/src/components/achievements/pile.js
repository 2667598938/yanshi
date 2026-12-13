import Matter from 'matter-js'

const { Bodies, Body, Composite, Engine } = Matter
const STEP = 1000 / 60
const limit = (v, max) => Math.min(max, Math.max(-max, v))

// One small local world per profile. Vue owns the buttons; only their transforms change per frame.
export function createPile(width, height, count, hero, confetti = 0) {
  const engine = Engine.create({ positionIterations: 9 })
  engine.gravity.scale = 0.00135
  const r = Math.max(19, Math.min(width * 0.061, 30, Math.sqrt((width * height) / count) * 0.42))
  const big = Math.min(width * 0.145, height * 0.29)
  const columns = Math.max(1, Math.floor(width / (2 * r)))
  const walls = [
    Bodies.rectangle(width / 2, height + 40, width + 160, 80, { isStatic: true }),
    Bodies.rectangle(width / 2, -40, width + 160, 80, { isStatic: true }),
    Bodies.rectangle(-40, height / 2, 80, height, { isStatic: true }),
    Bodies.rectangle(width + 40, height / 2, 80, height, { isStatic: true }),
  ]
  let slot = 0
  const bodies = Array.from({ length: count }, (_, index) => {
    const featured = index === hero
    // Stagger the rows so the small stickers tumble into gaps instead of lining up.
    const radius = featured ? big : Math.max(17, r * (0.98 + 0.12 * Math.cos(index * 3)))
    const row = Math.floor(slot / columns)
    const x = featured ? width / 2 : (((slot % columns) + 0.5 + (row % 2) * 0.38) * width) / columns
    const y = featured ? big : height - (row * 2.2 + 1.28 + Math.sin(slot * 5) * 0.26) * r
    if (!featured) slot++
    const body = Bodies.circle(x, y, radius, {
      angle: featured ? 0 : Math.sin(index * 9) * 0.5,
      restitution: 0.38,
      friction: 0.16,
      frictionAir: 0.022,
    })
    if (featured) Body.setInertia(body, Infinity)
    return body
  })
  // Decorative pieces share the same collision world but never intercept a tap.
  for (let i = 0; i < confetti; i++) {
    const x = (width * (i + 0.5)) / confetti
    bodies.push(Bodies.circle(x, height * 0.43, 7, { restitution: 0.55, frictionAir: 0.03 }))
  }
  Composite.add(engine.world, [...walls, ...bodies])

  // A fast drag can squeeze a light piece through an edge in one solver step.
  // Keep both the render and the next simulation step inside the play area.
  function confine(body) {
    const { position, velocity, circleRadius: radius } = body
    const x = Math.max(radius, Math.min(width - radius, position.x))
    const y = Math.max(radius, Math.min(height - radius, position.y))
    const dx = x - position.x
    const dy = y - position.y
    if (Math.abs(dx) < 0.6 && Math.abs(dy) < 0.6) return
    Body.setPosition(body, { x, y })
    Body.setVelocity(body, {
      x: dx * velocity.x < 0 ? 0 : velocity.x,
      y: dy * velocity.y < 0 ? 0 : velocity.y,
    })
  }

  function update(held) {
    if (held) {
      const body = bodies[held.index]
      Body.setVelocity(body, {
        x: limit((held.x - body.position.x) * 0.64, r),
        y: limit((held.y - body.position.y) * 0.64, r),
      })
    }
    Engine.update(engine, STEP)
    bodies.forEach(confine)
  }

  function toss(strength = 1) {
    for (const body of bodies) {
      Body.setVelocity(body, {
        x: (Math.random() - 0.5) * 15 * strength,
        y: -(7 + Math.random() * 7) * strength,
      })
    }
  }

  return { bodies, update, toss, gravity: engine.gravity }
}

// A click is delivered after pointerup. Wait for it before opening a dialog, so an iOS tap
// cannot land a second time on the new backdrop.
export function mountPile(stage, hero, animated) {
  const buttons = Array.from(stage.querySelectorAll('[data-sticker]'))
  const pieces = [...buttons, ...stage.querySelectorAll('[data-confetti]')]
  let world,
    frame,
    last,
    carry,
    quiet,
    steps,
    gesture,
    dragged = false
  let playing = animated
  let firstPlay = true
  const draw = () => {
    world.bodies.forEach(({ position, angle, circleRadius }, i) => {
      const x = (position.x - circleRadius).toFixed(2)
      const y = (position.y - circleRadius).toFixed(2)
      const rotation = i === hero ? 0 : Math.sin(angle) * 0.76
      pieces[i].style.transform =
        'translate3d(' + x + 'px,' + y + 'px,0) rotate(' + rotation + 'rad)'
    })
  }
  function stop() {
    if (frame) cancelAnimationFrame(frame)
    frame = null
    last = 0
    carry = 0
  }
  function tick(now) {
    frame = null
    carry += last ? Math.min(now - last, STEP * 3) : STEP
    last = now
    while (carry >= STEP) {
      world.update(dragged && gesture)
      carry -= STEP
      steps++
      const moving = world.bodies.some(
        (b, i) => i < buttons.length && (b.speed > 0.14 || b.angularSpeed > 0.022),
      )
      quiet = moving ? 0 : quiet + 1
    }
    draw()
    // A wedged piece can keep vibrating. Bound idle work to five seconds per interaction.
    if ((quiet < 18 && steps < 300) || gesture) frame = requestAnimationFrame(tick)
    else stop()
  }

  function wake() {
    steps = 0
    quiet = 0
    if (!frame && playing && world) {
      if (firstPlay) {
        world.toss(0.56)
        firstPlay = false
      }
      frame = requestAnimationFrame(tick)
    }
  }
  function cancel() {
    if (!gesture) return
    const button = buttons[gesture.index]
    button.classList.remove('held')
    if (button.hasPointerCapture?.(gesture.id)) button.releasePointerCapture(gesture.id)
    gesture = null
  }
  let width, height
  function layout() {
    const w = stage.clientWidth,
      h = stage.clientHeight
    if (!w || !h || (width === w && height === h)) return
    stop()
    cancel()
    width = w
    height = h
    world = createPile(w, h, buttons.length, hero, pieces.length - buttons.length)
    world.bodies.forEach((b, i) =>
      pieces[i].style.setProperty('--diameter', 2 * b.circleRadius + 'px'),
    )
    // Render a settled, usable collection even with reduced motion or before intersection.
    for (let i = 0; i < 74; i++) world.update()
    draw()
    wake()
  }

  function start(e, index) {
    if (gesture || !e.isPrimary || e.button !== 0 || !world) return
    dragged = false
    if (!playing) return
    const { x, y } = world.bodies[index].position
    gesture = {
      id: e.pointerId,
      index,
      x,
      y,
      sx: e.clientX,
      sy: e.clientY,
      ox: x,
      oy: y,
      time: e.timeStamp,
      vx: 0,
      vy: 0,
    }
    buttons[index].setPointerCapture(e.pointerId)
  }
  function move(e) {
    if (!gesture || gesture.id !== e.pointerId) return
    const dx = e.clientX - gesture.sx,
      dy = e.clientY - gesture.sy
    if (!dragged && Math.hypot(dx, dy) < 6) return
    dragged = true
    const r = world.bodies[gesture.index].circleRadius
    buttons[gesture.index].classList.add('held')
    const x = Math.max(r, Math.min(width - r, gesture.ox + dx))
    const y = Math.max(r, Math.min(height - r, gesture.oy + dy))
    const scale = STEP / Math.max(8, e.timeStamp - gesture.time)
    gesture.vx = 0.4 * gesture.vx + 0.6 * (x - gesture.x) * scale
    gesture.vy = 0.4 * gesture.vy + 0.6 * (y - gesture.y) * scale
    Object.assign(gesture, { x, y, time: e.timeStamp })
    wake()
  }
  function end(e) {
    if (!gesture || gesture.id !== e.pointerId) return
    if (e.type !== 'pointerup') dragged = true
    if (dragged) {
      const strength =
        e.type === 'pointerup' ? Math.max(0, 1 - (e.timeStamp - gesture.time) / 90) : 0
      Body.setVelocity(world.bodies[gesture.index], {
        x: limit(gesture.vx * strength, 15),
        y: limit(gesture.vy * strength, 15),
      })
    }
    cancel()
    wake()
  }
  stop()
  layout()
  const observer = new ResizeObserver(layout)
  observer.observe(stage)

  return {
    start,
    move,
    end,
    allowClick: (event) => event.detail === 0 || !dragged,
    setSlope(value) {
      if (world) world.gravity.x = value
      wake()
    },
    toss() {
      if (world && playing) {
        world.toss()
        wake()
      }
    },
    setPlaying(value) {
      playing = value
      if (value) wake()
      else {
        stop()
        cancel()
      }
    },
    destroy() {
      playing = false
      observer.disconnect()
      stop()
      cancel()
    },
  }
}
