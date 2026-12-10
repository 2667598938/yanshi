// 首页 R3 动效工具（源自批准稿 home-v3 的 homeMotion.mjs）。
// 只做表现层动画：不改业务数据、不自建计时引擎；
// 系统要求减少动态效果时直接跳过，文本始终保持真实值。
const active = new WeakMap()

export const HOME_MOTION_EASE = 'cubic-bezier(.16,1,.3,1)'

export function prefersReducedMotion() {
  return (
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  )
}

export function motion(el, frames, options = {}) {
  if (!el || typeof el.animate !== 'function') return null
  active.get(el)?.cancel()
  if (prefersReducedMotion()) return null
  const animation = el.animate(frames, {
    duration: 280,
    easing: HOME_MOTION_EASE,
    ...options,
  })
  active.set(el, animation)
  animation.finished
    ?.catch(() => {})
    .finally(() => {
      if (active.get(el) === animation) active.delete(el)
    })
  return animation
}

// 数字变化时的呈现动效：先写入已提交的真实值，再做位移/透明度过渡。
export function numberMotion(el, from, to, format = String) {
  if (!el) return null
  active.get(el)?.cancel()
  el.textContent = format(to)
  if (from === to) return null
  return motion(
    el,
    [
      { opacity: 0.15, transform: `translateY(${to >= from ? 9 : -9}px)` },
      { opacity: 1, transform: 'none' },
    ],
    { duration: 360 },
  )
}

// dock 滑动指示：把指示块对齐到当前项（容器需 position:relative）。
export function moveIndicator(indicator, target, container) {
  if (!indicator || !target || !container) return false
  const rect = target.getBoundingClientRect()
  const box = container.getBoundingClientRect()
  if (!rect.width || !box.width) return false
  indicator.style.width = `${rect.width}px`
  indicator.style.transform = `translateX(${rect.left - box.left + container.scrollLeft}px)`
  return true
}
