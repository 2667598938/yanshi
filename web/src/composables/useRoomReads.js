import { onBeforeUnmount, onMounted, ref } from 'vue'

// Polls and ordinary refreshes share one request and at most one queued read.
// A visibility or permission change makes the previous request unusable.
export function useRoomReads({ isCurrent, read, onVisibility, onOffline }) {
  const loading = ref(false)
  let active = null
  let pageHidden = false
  let pollTimer

  function invalidate() {
    active = null
    loading.value = false
  }

  function fetchRoom() {
    if (!isCurrent() || pageHidden || document.visibilityState === 'hidden')
      return Promise.resolve()
    if (active) {
      active.again = true
      return active.promise
    }
    const request = { again: false }
    const current = () => active === request && isCurrent()
    active = request
    loading.value = true
    request.promise = (async () => {
      try {
        do {
          request.again = false
          await read(current)
        } while (current() && request.again)
      } finally {
        if (active === request) invalidate()
      }
    })()
    return request.promise
  }

  function refreshRoom() {
    invalidate()
    return fetchRoom()
  }

  // Network events are hints. Fence pre-disconnect responses immediately, but
  // keep polling in case the browser misses the subsequent online event.
  function disconnected() {
    invalidate()
    if (isCurrent()) onOffline?.()
  }

  function visibilityChanged() {
    invalidate()
    if (!isCurrent()) return
    onVisibility(pageHidden)
    if (document.visibilityState === 'visible') void fetchRoom()
  }

  function hide() {
    pageHidden = true
    visibilityChanged()
  }

  function show(event) {
    if (!event.persisted) return
    pageHidden = false
    visibilityChanged()
  }

  onMounted(() => {
    document.addEventListener('visibilitychange', visibilityChanged)
    window.addEventListener('pagehide', hide)
    window.addEventListener('pageshow', show)
    window.addEventListener('offline', disconnected)
    window.addEventListener('online', refreshRoom)
    pollTimer = setInterval(fetchRoom, 5000)
    void fetchRoom()
  })

  onBeforeUnmount(() => {
    invalidate()
    clearInterval(pollTimer)
    document.removeEventListener('visibilitychange', visibilityChanged)
    window.removeEventListener('pagehide', hide)
    window.removeEventListener('pageshow', show)
    window.removeEventListener('offline', disconnected)
    window.removeEventListener('online', refreshRoom)
  })

  return { fetchRoom, refreshRoom, loading }
}
