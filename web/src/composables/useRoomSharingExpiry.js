import { onBeforeUnmount } from 'vue'
import { clockNow } from '../utils/clock'

// Use elapsed time from request start, including the round trip. Wall time
// covers sleep, and monotonic time prevents a clock rollback extending a grant.
export function startRoomRead() {
  const wall = Date.now()
  const monotonic = performance.now()
  return () => Math.max(0, Date.now() - wall, performance.now() - monotonic)
}

export function useRoomSharingExpiry({ room, members, ranking, owner }) {
  let projectionTimer
  let grantTimer
  let remainingGrant

  function discardProjection() {
    clearTimeout(projectionTimer)
    ranking.value = { today: [], week: [], all: [] }
    members.value = members.value.map((member) => {
      if (member.user_id === owner) return member
      const basic = { ...member, presence: { status: member.presence?.status } }
      for (const field of ['today_sec', 'week_sec', 'streak', 'history']) delete basic[field]
      return basic
    })
  }

  function clearOwnHistory() {
    const self = members.value.find((member) => member.user_id === owner)
    if (!self?.history) return
    const own = { ...self }
    delete own.history
    members.value = members.value.map((member) => (member === self ? own : member))
  }

  function invalidateGrant() {
    clearTimeout(grantTimer)
    remainingGrant = null
    room.value = { ...room.value, sharing: { pending: true } }
    clearOwnHistory()
    // Other members still have their own valid projection deadline.
    for (const period of Object.keys(ranking.value)) {
      ranking.value[period] = ranking.value[period].filter((entry) => entry.user_id !== owner)
    }
  }

  function checkGrant() {
    clearTimeout(grantTimer)
    if (!remainingGrant) return
    const remaining = remainingGrant()
    if (remaining > 0) {
      // Browser timeouts are signed 32-bit milliseconds. Grants can last a year.
      grantTimer = setTimeout(checkGrant, Math.min(Math.ceil(remaining), 2147483647))
      return
    }
    remainingGrant = null
    // The expired revision is not editable. Wait for the server's new revision.
    room.value = {
      ...room.value,
      sharing: { revision: room.value.sharing.revision, fields: [], expired: true },
    }
    clearOwnHistory()
  }

  function clear() {
    clearTimeout(projectionTimer)
    clearTimeout(grantTimer)
    remainingGrant = null
  }

  function apply(ttl, elapsed) {
    clear()
    // The shared snapshot is capped by the earliest grant and 15 seconds.
    // Neither deadline determines how long my own settings remain editable.
    const remaining = Number.isFinite(ttl) ? Math.min(ttl, 15000) - elapsed() : 0
    if (remaining > 0 && document.visibilityState === 'visible') {
      projectionTimer = setTimeout(discardProjection, remaining)
    } else discardProjection()

    const grant = room.value.sharing
    // A grant can also expire between building the member list and the form.
    if (!grant?.fields?.includes('history')) clearOwnHistory()
    if (!grant?.fields?.length) return
    // Older servers only provide the absolute expiry.
    const duration =
      grant.remaining_ms === undefined
        ? Date.parse(grant.until) - clockNow() + elapsed()
        : grant.remaining_ms
    remainingGrant = () => (Number.isFinite(duration) ? duration - elapsed() : 0)
    checkGrant()
  }

  function invalidate() {
    discardProjection()
    checkGrant()
  }

  onBeforeUnmount(clear)
  return { apply, invalidate, invalidateGrant, clear }
}
