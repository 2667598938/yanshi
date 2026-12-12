// Use only Vue Router's same-app back entry. Never rely on document.referrer or
// history.length, which include external tabs and sites.
export function hasAppBack(router) {
  const back = router.options?.history?.state?.back
  return (
    typeof back === 'string' &&
    back.startsWith('/') &&
    !back.startsWith('//') &&
    !back.includes('\\') &&
    router.resolve(back).matched.length > 0
  )
}
export function leaveCompanion(router, fallback) {
  return hasAppBack(router) ? router.back() : router.replace(fallback)
}
