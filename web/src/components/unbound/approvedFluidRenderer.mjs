// Derived from owner-approved preview, archive commit 3d15e44356f62c2d874df5afdca2ac488083fae6
export function createFluidRenderer(g, canvas) {
  const T = Math.PI * 2
  const C = ['#75a9f4', '#a58be3', '#65cbb9', '#e7a2cb', '#edbe7c']
  let mode = 0,
    old = null
  function shape(pts, fill) {
    g.beginPath()
    pts.forEach((v, i) => (i ? g.lineTo(...v) : g.moveTo(...v)))
    g.closePath()
    g.fillStyle = fill
    g.fill()
  }
  function line(pts, col, w) {
    g.beginPath()
    pts.forEach((v, i) => (i ? g.lineTo(...v) : g.moveTo(...v)))
    g.strokeStyle = col
    g.lineWidth = w
    g.lineCap = 'round'
    g.stroke()
  }
  function glow(x, y, r, col) {
    let z = g.createRadialGradient(x, y, 0, x, y, r)
    z.addColorStop(0, col + '90')
    z.addColorStop(0.4, col + '30')
    z.addColorStop(1, col + '00')
    g.fillStyle = z
    g.fillRect(x - r, y - r, r * 2, r * 2)
  }
  function circle(x, y, r, col) {
    g.beginPath()
    g.arc(x, y, Math.max(0.1, r), 0, T)
    g.fillStyle = col
    g.fill()
  }
  function txt(s, x, y, size, col = '#577caf') {
    g.font = `500 ${size}px system-ui`
    g.textAlign = 'center'
    g.fillStyle = col
    g.fillText(s, x, y)
  }
  function dust(t, n, spread, colors = C) {
    for (let i = 0; i < n; i++) {
      let a = i * 2.399 + t * 0.06,
        r = spread * (0.3 + 0.7 * Math.abs(Math.sin(i * 87.4)))
      circle(
        360 + r * Math.cos(a),
        220 + r * 0.7 * Math.sin(a),
        0.7 + (i % 4) * 0.35,
        colors[i % colors.length] +
          Math.round(15 + 75 * Math.sin(i + t) ** 2)
            .toString(16)
            .padStart(2, '0'),
      )
    }
  }
  function ribbon(t) {
    for (let j = 0; j < 80; j++) {
      let u = j / 79 - 0.5,
        pts = []
      for (let i = 0; i <= 220; i++) {
        let a = (i / 220) * T
        pts.push([
          360 + 164 * Math.sin(a) + u * 56 * Math.sin(a + t * 0.2),
          220 + 79 * Math.sin(2 * a) + u * 86 * Math.cos(a + t * 0.25) + 6 * Math.sin(t),
        ])
      }
      line(pts, `hsla(${209 + j * 0.4},82%,${65 + j * 0.35}%,.12)`, 1.8)
    }
    dust(t, 95, 230, [C[0], C[1]])
    for (let i = 0; i < 4; i++) {
      let a = t * 0.6 + (i * T) / 4
      glow(360 + 164 * Math.sin(a), 220 + 79 * Math.sin(2 * a), 25, C[0])
    }
  }
  function ink(t, p, n = 6) {
    for (let j = 0; j < n; j++) {
      let a = (j * T) / n + t * 0.12,
        x = 360 + 75 * Math.cos(a),
        y = 220 + 50 * Math.sin(a),
        r = 100 + 16 * Math.sin(t * 0.8 + j),
        pts = []
      for (let i = 0; i < 150; i++) {
        let b = (i / 150) * T,
          d = r * (1 + 0.18 * Math.sin(3 * b + t * 0.6 + j) + 0.12 * Math.sin(5 * b - t * 0.4))
        pts.push([x + d * Math.cos(b), y + d * 0.72 * Math.sin(b)])
      }
      let z = g.createRadialGradient(x - 20, y - 30, 2, x, y, r * 1.4)
      z.addColorStop(0, '#ffffffa0')
      z.addColorStop(0.35, C[j % 5] + '70')
      z.addColorStop(0.75, C[j % 5] + '35')
      z.addColorStop(1, C[j % 5] + '05')
      shape(pts, z)
    }
    dust(t, 80, 240)
  }
  function petals(t, p, n = 9) {
    for (let j = 0; j < n; j++) {
      let a = (j * T) / n + t * 0.13,
        pts = [],
        length = 140 + 20 * Math.sin(t + j),
        w = 50 + 10 * Math.sin(t * 0.6 + j)
      for (let i = 0; i <= 80; i++) {
        let k = i / 80,
          r = 15 + length * k,
          d = w * Math.sin(Math.PI * k)
        pts.push([
          360 + r * Math.cos(a) - d * Math.sin(a),
          220 + r * Math.sin(a) * 0.8 + d * Math.cos(a),
        ])
      }
      for (let i = 80; i >= 0; i--) {
        let k = i / 80,
          r = 15 + length * k,
          d = w * Math.sin(Math.PI * k)
        pts.push([
          360 + r * Math.cos(a) + d * Math.sin(a),
          220 + r * Math.sin(a) * 0.8 - d * Math.cos(a),
        ])
      }
      let z = g.createLinearGradient(
        360,
        220,
        360 + length * Math.cos(a),
        220 + length * Math.sin(a),
      )
      z.addColorStop(0, '#ffffffb0')
      z.addColorStop(0.45, C[j % 5] + '95')
      z.addColorStop(1, C[j % 5] + '20')
      shape(pts, z)
    }
    glow(360, 220, 55, '#ffffff')
    dust(t, 60, 220)
  }
  function fragments(t, p, reverse = false) {
    for (let i = 0; i < 120; i++) {
      let a = i * 2.399 + t * 0.09,
        r =
          (45 + 155 * Math.abs(Math.sin(i * 7.3))) *
          (reverse ? Math.min(1.4, 0.3 + p * 0.4) : 1 - 0.45 * Math.min(1, p / 3))
      let x = 360 + r * Math.cos(a),
        y = 220 + r * 0.7 * Math.sin(a),
        s = 3 + (i % 6) * 2
      shape(
        [
          [x, y - s],
          [x + s, y],
          [x, y + s],
          [x - s, y],
        ],
        C[i % 5] + (i % 2 ? '70' : '35'),
      )
    }
    glow(360, 220, 75, C[mode % 5])
  }
  function glass(x, y, w, h, col) {
    g.save()
    g.shadowColor = '#6787c52b'
    g.shadowBlur = 22
    g.shadowOffsetY = 10
    let z = g.createLinearGradient(x, y, x + w, y + h)
    z.addColorStop(0, '#ffffff')
    z.addColorStop(1, col + '30')
    g.beginPath()
    g.roundRect(x, y, w, h, 13)
    g.fillStyle = z
    g.fill()
    g.shadowBlur = 0
    g.strokeStyle = '#ffffff'
    g.stroke()
    g.restore()
  }
  function doc(t, p) {
    for (let j = 2; j >= 0; j--) {
      let x = 265 + j * 18,
        y = 85 - j * 12
      glass(x, y, 175, 255, C[j])
      for (let i = 0; i < 8; i++) {
        g.fillStyle = C[j] + '50'
        g.fillRect(x + 20, y + 40 + i * 23, 125 - (i % 3) * 15, 5)
      }
    }
    let y = 100 + 220 * ((t * 0.4) % 1)
    glow(350, y, 80, C[2])
    g.fillStyle = '#72bce540'
    g.fillRect(265, y, 175, 12)
    for (let i = 0; i < 15; i++) {
      let k = (t * 0.5 + i / 15) % 1
      circle(265 - 110 * k, y + 20 * Math.sin(i), 2.5, C[i % 5])
    }
  }
  function media(t, p) {
    glass(155, 65, 410, 315, C[1])
    g.save()
    g.beginPath()
    g.roundRect(170, 80, 380, 285, 10)
    g.clip()
    let z = g.createLinearGradient(170, 80, 550, 365)
    z.addColorStop(0, '#a0c8f1')
    z.addColorStop(0.5, '#d7b9e6')
    z.addColorStop(1, '#f4d8b4')
    g.fillStyle = z
    g.fillRect(170, 80, 380, 285)
    circle(460, 140, 35, '#fff4db')
    for (let j = 0; j < 5; j++) {
      let pts = [[170, 365]]
      for (let i = 0; i <= 100; i++) {
        let k = i / 100
        pts.push([170 + k * 380, 190 + j * 32 + 34 * Math.sin(k * 8 + j * 1.4 + t * 0.1)])
      }
      pts.push([550, 365])
      shape(pts, ['#8c9ecb', '#a6b8d6', '#9bc5c4', '#bedbd3', '#e2ece3'][j])
    }
    if (mode === 9) {
      let k = Math.min(1, p / 4)
      g.fillStyle = '#f8faff'
      g.fillRect(170 + 380 * k, 80, 380 * (1 - k), 285)
      for (let i = 0; i < 12; i++) glow(170 + 380 * k, 90 + i * 24, 35, C[i % 5])
    }
    if (mode === 8) {
      g.strokeStyle = 'white'
      g.lineWidth = 2
      g.strokeRect(240 + 45 * Math.sin(t), 135, 115, 110)
    }
    g.restore()
    if (mode === 10) for (let i = 0; i < 7; i++) glass(170 + i * 55, 392, 48, 28, C[i % 5])
  }
  function audio(t) {
    for (let j = 0; j < 7; j++) {
      let pts = []
      for (let i = 0; i <= 180; i++) {
        let k = i / 180
        pts.push([
          100 + 520 * k,
          220 + Math.sin(k * 22 + t * 3 + j * 0.65) * Math.sin(k * Math.PI) * (22 + j * 12),
        ])
      }
      for (let i = 180; i >= 0; i--) {
        let k = i / 180
        pts.push([
          100 + 520 * k,
          220 +
            Math.sin(k * 22 + t * 3 + j * 0.65 + 0.5) * Math.sin(k * Math.PI) * (22 + j * 12) +
            15 * Math.sin(k * Math.PI),
        ])
      }
      let z = g.createLinearGradient(100, 0, 620, 0)
      z.addColorStop(0, C[j % 5] + '00')
      z.addColorStop(0.5, C[j % 5] + 'b0')
      z.addColorStop(1, C[(j + 1) % 5] + '00')
      shape(pts, z)
    }
    dust(t, 55, 240)
  }
  function content(t, p) {
    glass(135, 65, 450, 320, C[0])
    if (mode === 14) {
      g.fillStyle = '#23334b'
      g.beginPath()
      g.roundRect(150, 80, 420, 290, 10)
      g.fill()
      ;[
        'function solve(input) {',
        '  const result = input.map(x => x * 2);',
        '  return result;',
        '}',
      ].forEach((s, i) => {
        g.font = '15px monospace'
        g.textAlign = 'left'
        g.fillStyle = C[i]
        g.fillText(s.slice(0, Math.max(0, p * 25 - i * 20)), 170, 135 + i * 45)
      })
    } else
      for (let i = 0; i < 9; i++) {
        let w = Math.min(360, Math.max(0, p * 180 - i * 65))
        g.fillStyle = C[i % 5] + '60'
        g.fillRect(165, 100 + i * 29, w * (i % 3 === 2 ? 0.6 : 1), 7)
      }
  }
  function finish(t, p) {
    let col = [19, 21].includes(mode) ? '#e76c7c' : mode === 20 ? '#9aabc2' : '#65c8a9'
    for (let i = 0; i < 6; i++) {
      let k = (p * 0.35 + i / 6) % 1
      glow(
        360 + Math.cos((i * T) / 6) * k * 125,
        220 + Math.sin((i * T) / 6) * k * 95,
        70 * (1 - k) + 10,
        col,
      )
    }
    let q = Math.min(1, p / 1.6)
    txt(
      mode === 17
        ? Math.floor(2846 * q).toLocaleString()
        : mode === 20
          ? '■'
          : [19, 21].includes(mode)
            ? '!'
            : '✓',
      360,
      240,
      mode === 17 ? 48 : 75,
      col,
    )
    if (mode === 17) txt('Tokens', 360, 270, 15, col)
    dust(t, 100, 200, [col, ...C])
  }
  function scene(t, p) {
    g.clearRect(0, 0, 720, 480)
    glow(360, 220, 205, C[mode % 5])
    switch (mode) {
      case 0:
        ribbon(t)
        break
      case 1:
        fragments(t, p)
        break
      case 2:
        ink(t, p, 7)
        break
      case 3:
        petals(t, p, 5)
        break
      case 4:
        petals(t, p, 13)
        fragments(t, p)
        break
      case 5:
        ink(t, p, 5)
        fragments(t, p)
        break
      case 6:
        fragments(t, p)
        glass(300, 120, 120, 200, C[0])
        txt('↑', 360, 235, 50, C[0])
        break
      case 7:
        doc(t, p)
        break
      case 8:
      case 9:
      case 10:
        media(t, p)
        break
      case 11:
      case 12:
        audio(t)
        break
      case 13:
        audio(t * 0.25)
        txt('∫ f(x) dx', 360, 100, 28, C[1])
        break
      case 14:
      case 16:
        content(t, p)
        break
      case 15:
        fragments(t, p)
        petals(t, p, 4)
        break
      case 18:
        petals(t, p, 11)
        finish(t, p)
        break
      case 19:
        fragments(t, p, true)
        finish(t, p)
        break
      case 22:
        fragments(t, p)
        finish(t, p)
        break
      default:
        finish(t, p)
    }
    if (old && p < 0.65) {
      g.globalAlpha = 1 - p / 0.65
      g.drawImage(old, 0, 0)
      g.globalAlpha = 1
    }
  }

  return {
    setMode(next) {
      if (next === mode) return
      old = document.createElement('canvas')
      old.width = canvas.width
      old.height = canvas.height
      old.getContext('2d').drawImage(canvas, 0, 0)
      mode = next
    },
    render(time, elapsed) {
      scene(time, elapsed)
      if (elapsed >= 0.65) old = null
    },
    dispose() {
      old = null
    },
  }
}
