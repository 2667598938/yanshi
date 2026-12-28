import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'

// This gate only controls rendering. Business clocks and network work stay with their stores.
export function useVisualMotion(target, requested) {
  const visible = ref(true)
  const intersecting = ref(false)
  const reduced = ref(false)
  let observer
  let media

  const updateVisibility = () => (visible.value = document.visibilityState !== 'hidden')
  const updatePreference = () => (reduced.value = media?.matches ?? false)
  onMounted(() => {
    media = window.matchMedia?.('(prefers-reduced-motion: reduce)')
    updateVisibility()
    updatePreference()
    media?.addEventListener?.('change', updatePreference)
    document.addEventListener('visibilitychange', updateVisibility)
    if (!window.IntersectionObserver) {
      intersecting.value = true
      return
    }
    observer = new IntersectionObserver(([entry]) => {
      intersecting.value = entry?.isIntersecting ?? false
    })
    if (target.value) observer.observe(target.value)
  })
  watch(target, (current, previous) => {
    if (!observer) return
    if (previous) observer.unobserve(previous)
    if (current) observer.observe(current)
  })
  onBeforeUnmount(() => {
    observer?.disconnect()
    media?.removeEventListener?.('change', updatePreference)
    document.removeEventListener('visibilitychange', updateVisibility)
  })
  return computed(() => requested() && visible.value && intersecting.value && !reduced.value)
}
