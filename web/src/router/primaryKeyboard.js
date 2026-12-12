import { nextTick } from 'vue'
import { isNavigationFailure, NavigationFailureType } from 'vue-router'

// A keyboard activation enters the destination. Pointer clicks and modified-link
// shortcuts keep native RouterLink behavior. Never steal focus after another action.
export async function enterPrimaryPage(event, router, to) {
  if (
    event.key !== 'Enter' ||
    event.isComposing ||
    event.defaultPrevented ||
    event.altKey ||
    event.ctrlKey ||
    event.metaKey ||
    event.shiftKey
  )
    return
  const origin = event.currentTarget
  event.preventDefault()
  const failure = await router.push(to)
  if (failure && !isNavigationFailure(failure, NavigationFailureType.duplicated)) return
  await nextTick()
  if (document.activeElement === origin) {
    document.getElementById('main-content')?.focus({ preventScroll: true })
  }
}
