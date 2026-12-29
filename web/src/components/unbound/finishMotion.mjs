/** Pure presentation, only mount after authoritative completion. No rewards, writes or session mutation. */
export const FINISH_MS = 3200
const modes = ['pomodoro', 'countdown', 'stopwatch', 'micro', 'mock', 'rest']
const clamp = (n) => Math.max(0, Math.min(1, n))
const ease = (n) => 1 - Math.pow(1 - clamp(n), 3)
const smooth = (n) => {
  n = clamp(n)
  return n * n * (3 - 2 * n)
}
const span = (t, a, b) => clamp((t - a) / (b - a))
const mix = (a, b, p) => a + (b - a) * p
export function finishState(mode, ms) {
  const t = clamp(ms / FINISH_MS)
  return {
    t,
    detach: span(t, 0.12, 0.25),
    fall: span(t, 0.28, 0.66),
    land: span(t, 0.66, 0.82),
    final: span(t, 0.82, 1),
    progress: mode === 'pomodoro' ? span(t, 0.28, 0.66) : t,
  }
}
let serial = 0
const tomato = (id) =>
  `<path d="M0 -22C-22 -38 -54 -25 -57 3C-63 39 -33 55 0 55C33 55 63 39 57 3C54 -25 22 -38 0 -22Z" fill="url(#${id}-fruit)"/><path d="M-43 0Q-38 -18 -18 -22" stroke="#fff3d9" stroke-width="6" stroke-linecap="round" opacity=".55" fill="none"/><g data-anim="leaf"><path d="M0 -23L-32 -43 -20 -22 -44 -12 -10 -13 0 0 10 -13 42 -12 20 -24 31 -43 4 -28 4 -49 -4 -49Z" fill="#49863f"/><path d="M-19 -32L0 -21 19 -32" stroke="#b7d58b" fill="none"/></g>`
function svg(mode, id) {
  let art = ''
  const metal = `url(#${id}-metal)`
  if (mode === 'pomodoro')
    art = `<g data-anim="vine"><path d="M160 -7Q140 20 157 49" stroke="#52834c" stroke-width="6" fill="none" stroke-linecap="round"/><path d="M153 22Q98 -2 101 37Q134 50 153 22M153 17Q193 -12 218 12Q198 37 153 17" fill="#74a65c"/><path d="M153 22L119 23M153 17L197 12" stroke="#ccdfb2" fill="none"/></g><g data-anim="basket" opacity="0"><path d="M99 206Q100 140 160 140Q220 140 221 206" stroke="#b57942" stroke-width="9" fill="none"/><ellipse cx="160" cy="209" rx="85" ry="15" fill="#91603b"/></g><g data-anim="fruit">${tomato(id)}</g><g data-anim="basket-front" opacity="0"><path d="M75 209L91 269Q160 291 229 269L245 209Q160 226 75 209Z" fill="url(#${id}-basket)"/><g stroke="#9b633b" opacity=".48" fill="none">${Array.from({ length: 12 }, (_, i) => `<path d="M${80 + i * 14} 214L${96 + i * 11.6} 269"/>`).join('')}<path d="M80 230Q160 250 240 230M86 249Q160 267 234 249M91 265Q160 282 229 265" stroke-width="3"/></g><path d="M75 209Q160 229 245 209" stroke="#e7b980" stroke-width="8" fill="none" stroke-linecap="round"/></g>`
  if (mode === 'countdown')
    art = `<g data-anim="glass"><path d="M91 34H229C229 100 170 110 160 143C170 176 229 186 229 252H91C91 186 150 176 160 143C150 110 91 100 91 34Z" fill="#d8ebf6" fill-opacity=".6" stroke="#9ebcd1" stroke-width="2"/><path d="M99 244L160 184 221 244Z" fill="#cfa16a"/><path d="M99 244L160 200 221 244" fill="none" stroke="#edcb91" stroke-width="5"/><rect x="80" y="20" width="160" height="18" rx="8" fill="${metal}"/><rect x="80" y="250" width="160" height="18" rx="8" fill="${metal}"/><path d="M103 45Q105 87 131 111M102 224Q110 192 129 178" stroke="#fff" stroke-width="5" fill="none" opacity=".7"/></g><circle data-anim="grain" cx="160" cy="141" r="3" fill="#b68243"/><ellipse data-anim="sandring" cx="160" cy="192" rx="14" ry="5" fill="none" stroke="#d7a568" stroke-width="2"/>`
  if (mode === 'stopwatch')
    art = `<g data-anim="watch"><rect x="144" y="14" width="32" height="30" rx="7" fill="${metal}"/><circle cx="160" cy="153" r="111" fill="${metal}"/><circle cx="160" cy="153" r="98" fill="#fff3e4"/><circle data-anim="watcharc" cx="160" cy="153" r="87" stroke="#b98561" stroke-width="4" fill="none" stroke-dasharray="547" transform="rotate(-90 160 153)"/>${Array.from({ length: 60 }, (_, i) => `<path d="M160 59V${i % 5 === 0 ? 71 : 64}" stroke="#976955" stroke-width="${i % 5 === 0 ? 2 : 1}" transform="rotate(${i * 6} 160 153)"/>`).join('')}<g data-anim="hand"><path d="M160 170V70" stroke="#bb483b" stroke-width="4" stroke-linecap="round"/><circle cx="160" cy="153" r="6" fill="#bb483b"/></g><g data-anim="watchcheck" opacity="0"><circle cx="160" cy="153" r="30" fill="#fff3e4"/><path d="M146 153L157 164 177 141" stroke="#43826b" stroke-width="6" fill="none" stroke-linecap="round" stroke-linejoin="round"/></g></g>`
  if (mode === 'micro')
    art = `<g data-anim="candle"><ellipse cx="160" cy="256" rx="72" ry="12" fill="#b37751" opacity=".2"/><rect x="108" y="191" width="104" height="65" rx="14" fill="${metal}"/><ellipse cx="160" cy="191" rx="52" ry="12" fill="#ffdfb9"/><path d="M160 191V175" stroke="#76513d" stroke-width="3"/><circle data-anim="glow" cx="160" cy="139" r="64" fill="url(#${id}-glow)"/><g data-anim="flame"><path d="M160 85Q166 112 180 135Q195 169 160 178Q125 169 140 135Z" fill="#ed883a"/><path d="M160 130Q180 163 160 174Q140 163 160 130Z" fill="#ffefaf"/></g><g data-anim="smoke" fill="none" stroke="#9f9187" stroke-linecap="round" stroke-width="3" opacity="0"><path d="M160 176Q135 150 165 125T160 76"/><path d="M163 165Q189 142 167 118T181 77" opacity=".45"/></g></g>`
  if (mode === 'mock')
    art = `<g data-anim="exam"><rect x="23" y="76" width="274" height="159" rx="25" fill="${metal}"/><rect x="38" y="92" width="244" height="114" rx="13" fill="#342923"/><text x="160" y="149" text-anchor="middle" fill="#ffdfb0" font-family="monospace" font-size="41">00:00</text><text x="160" y="179" text-anchor="middle" font-size="10" letter-spacing="2" fill="#e1bd9d">EXAM COMPLETE</text><rect x="48" y="219" width="224" height="5" rx="2" fill="#f0c5a1"/><rect data-anim="examfill" x="48" y="219" width="0" height="5" rx="2" fill="#fff1c8"/><path data-anim="scan" d="M42 95H278" stroke="#fff0bb" stroke-width="2" opacity="0"/><g data-anim="stamp" opacity="0"><rect x="189" y="186" width="95" height="35" rx="6" fill="#f7ead7" stroke="#bb6e48" stroke-width="2"/><text x="236" y="208" text-anchor="middle" font-size="12" fill="#995a3e" font-weight="bold">计时结束</text></g></g>`
  if (mode === 'rest')
    art = `<g data-anim="cup"><ellipse cx="151" cy="256" rx="115" ry="13" fill="#e9cdb5"/><path d="M234 137C304 111 309 215 235 207" fill="none" stroke="#b97752" stroke-width="17"/><path d="M57 125H244L233 225Q218 252 150 252Q82 252 68 225Z" fill="${metal}"/><ellipse cx="150" cy="125" rx="94" ry="24" fill="#ffebcc"/><ellipse cx="150" cy="127" rx="83" ry="18" fill="#a66c46"/><path d="M118 127Q118 111 150 124Q182 111 182 127Q167 143 150 144Q133 143 118 127Z" fill="#f8d8b1"/><ellipse data-anim="coffee-ring" cx="150" cy="128" rx="31" ry="7" stroke="#f8d8b1" fill="none" opacity="0"/><g data-anim="steam" fill="none" stroke="#b29c8b" stroke-width="4" stroke-linecap="round">${[116, 150, 184].map((x) => `<path d="M${x} 97Q${x - 22} 73 ${x} 51T${x} 8"/>`).join('')}</g></g>`
  return `<svg viewBox="0 0 320 300" width="100%" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><defs><radialGradient id="${id}-fruit" cx="25%" cy="20%" r="85%"><stop stop-color="#ff9b7c"/><stop offset=".5" stop-color="#e74c39"/><stop offset="1" stop-color="#a6262d"/></radialGradient><linearGradient id="${id}-basket"><stop stop-color="#c9955b"/><stop offset=".5" stop-color="#e8c190"/><stop offset="1" stop-color="#a96d40"/></linearGradient><linearGradient id="${id}-metal"><stop stop-color="#b67651"/><stop offset=".45" stop-color="#ffd4aa"/><stop offset="1" stop-color="#bd7150"/></linearGradient><radialGradient id="${id}-glow"><stop stop-color="#ffd17e" stop-opacity=".7"/><stop offset="1" stop-color="#ffd17e" stop-opacity="0"/></radialGradient></defs><ellipse cx="160" cy="284" rx="83" ry="6" fill="#98614e" opacity=".12"/>${art}<g data-anim="sparkles" opacity="0" fill="#e1a75c">${Array.from({ length: 6 }, (_, i) => `<path d="M0 -6L1.5 -1.5 6 0 1.5 1.5 0 6 -1.5 1.5 -6 0 -1.5 -1.5Z" transform="translate(${48 + i * 44} ${i % 2 ? 56 : 86})"/>`).join('')}</g></svg>`
}
export function mountFinishMotion(host, mode, { duration = FINISH_MS, celebrate = true } = {}) {
  mode = modes.includes(mode) ? mode : 'pomodoro'
  const win = host.ownerDocument.defaultView,
    doc = host.ownerDocument,
    media = win.matchMedia('(prefers-reduced-motion: reduce)')
  host.innerHTML = svg(mode, 'finish-' + ++serial)
  host.dataset.finishMode = mode
  let raf = null,
    start = null,
    spent = 0,
    disposed = false
  const q = (n) => host.querySelector(`[data-anim="${n}"]`),
    set = (n, k, v) => q(n)?.setAttribute(k, String(v))
  function paint(ms) {
    let { t, detach, fall, land, final } = finishState(mode, (ms / duration) * FINISH_MS)
    if (mode === 'pomodoro') {
      let f = smooth(fall),
        y = 70 + 145 * f - 24 * Math.sin(Math.PI * f),
        x = 160 + 32 * Math.sin(Math.PI * f),
        scale = 1 - 0.22 * f + 0.035 * Math.sin(land * Math.PI * 2) * (1 - land)
      set(
        'fruit',
        'transform',
        `translate(${x} ${y}) rotate(${14 * Math.sin(f * Math.PI * 2) * (1 - land)}) scale(${scale})`,
      )
      set(
        'vine',
        'transform',
        `translate(0 ${-18 * ease(detach)}) rotate(${8 * Math.sin(detach * Math.PI)} 160 0)`,
      )
      set('leaf', 'transform', `rotate(${12 * Math.sin(detach * Math.PI)} 0 -22)`)
      for (const n of ['basket', 'basket-front']) {
        set(n, 'opacity', ease(span(t, 0.15, 0.31)))
        set(
          n,
          'transform',
          `translate(0 ${34 * (1 - ease(span(t, 0.15, 0.31))) + 4 * Math.sin(land * Math.PI * 2) * (1 - land)})`,
        )
      }
    }
    if (mode === 'countdown') {
      set('grain', 'cy', 141 + 51 * ease(span(t, 0.04, 0.41)))
      set('grain', 'opacity', 1 - span(t, 0.41, 0.48))
      set(
        'sandring',
        'transform',
        `translate(160 192) scale(${1 + 2 * span(t, 0.4, 0.75)}) translate(-160 -192)`,
      )
      set('sandring', 'opacity', Math.sin(Math.PI * span(t, 0.4, 0.75)))
      set('glass', 'transform', `translate(0 ${3 * Math.sin(span(t, 0.4, 0.8) * Math.PI * 2)})`)
    }
    if (mode === 'stopwatch') {
      set(
        'hand',
        'transform',
        `rotate(${6 * Math.sin(span(t, 0, 0.44) * Math.PI * 3) * (1 - span(t, 0, 0.44))} 160 153)`,
      )
      set('watcharc', 'stroke-dashoffset', 547 * (1 - ease(span(t, 0.16, 0.66))))
      set('watchcheck', 'opacity', ease(span(t, 0.62, 0.82)))
    }
    if (mode === 'micro') {
      let p = span(t, 0.12, 0.42)
      set('flame', 'transform', `translate(160 177) scale(${1 - p} ${1 - p}) translate(-160 -177)`)
      set('glow', 'opacity', 1 - p)
      let s = span(t, 0.35, 0.9)
      set('smoke', 'transform', `translate(${10 * Math.sin(s * 3)} ${-55 * s})`)
      set('smoke', 'opacity', Math.sin(s * Math.PI) * 0.85)
    }
    if (mode === 'mock') {
      set('examfill', 'width', 224 * ease(span(t, 0.05, 0.55)))
      let s = span(t, 0.1, 0.55)
      set('scan', 'transform', `translate(0 ${100 * s})`)
      set('scan', 'opacity', Math.sin(s * Math.PI) * 0.7)
      set('stamp', 'opacity', ease(span(t, 0.55, 0.75)))
      set(
        'stamp',
        'transform',
        `translate(236 202) rotate(-7) scale(${1 + 0.5 * (1 - ease(span(t, 0.55, 0.75)))}) translate(-236 -202)`,
      )
    }
    if (mode === 'rest') {
      let p = span(t, 0.1, 0.8)
      set('steam', 'opacity', 1 - p)
      set('steam', 'transform', `translate(0 ${-32 * p})`)
      set('coffee-ring', 'opacity', Math.sin(Math.PI * span(t, 0.1, 0.7)) * 0.6)
      set('coffee-ring', 'rx', 31 + 45 * span(t, 0.1, 0.7))
      set('cup', 'transform', `translate(0 ${-5 * Math.sin(Math.PI * span(t, 0.2, 0.75))})`)
    }
    set('sparkles', 'opacity', celebrate ? Math.sin(Math.PI * span(t, 0.68, 1)) * 0.85 : 0)
    host.dataset.finishProgress = t.toFixed(3)
  }
  function stop() {
    if (raf !== null) win.cancelAnimationFrame(raf)
    raf = null
    start = null
  }
  function tick(now) {
    raf = null
    if (disposed || doc.hidden) return
    if (start !== null) spent += Math.min(100, Math.max(0, now - start))
    start = now
    paint(Math.min(spent, duration))
    if (spent < duration) raf = win.requestAnimationFrame(tick)
  }
  function reconcile() {
    stop()
    if (disposed) return
    if (media.matches) {
      spent = duration
      paint(duration)
    } else if (!doc.hidden && spent < duration) raf = win.requestAnimationFrame(tick)
  }
  doc.addEventListener('visibilitychange', reconcile)
  media.addEventListener?.('change', reconcile)
  paint(0)
  reconcile()
  return {
    dispose() {
      disposed = true
      stop()
      doc.removeEventListener('visibilitychange', reconcile)
      media.removeEventListener?.('change', reconcile)
      host.replaceChildren()
    },
  }
}
