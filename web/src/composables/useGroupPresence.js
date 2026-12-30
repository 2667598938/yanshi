import { watch, onBeforeUnmount } from 'vue'
import { groupApi } from '../api'
import { useAuthStore } from '../stores/auth'
import { useTimerStore } from '../stores/timer'
import { useSubjectsStore } from '../stores/subjects'
import { presenceDeviceId } from '../utils/presence'
import { useStudyRoomStore } from '../stores/studyRoom'

const BASE_DELAY = 10000
const MAX_DELAY = 60000
// Shared by remounts in this document. Each new document has its own device ID.
let sequence = 0

export function useGroupPresence() {
  const auth = useAuthStore()
  const timer = useTimerStore()
  const subjects = useSubjectsStore()
  const studyRoom = useStudyRoomStore()

  let inFlight = false
  let pending = false
  let heartbeatTimer = null
  let delay = BASE_DELAY
  let stopped = false
  let pageHidden = false

  // Invalidate even when logging in again as the same user. A late request
  // must not release a newer beat, advance its epoch or change its backoff.
  watch(
    [() => auth.user?.id, () => auth.sessionGeneration],
    ([id], previous) => {
      clearHeartbeat()
      inFlight = pending = false
      delay = BASE_DELAY
      studyRoom.load(id, { newSession: previous.length > 0 })
    },
    { immediate: true, flush: 'sync' },
  )

  function payload() {
    const hidden = document.visibilityState !== 'visible'
    const current = timer.current
    const status = hidden
      ? 'away'
      : timer.isResting && !timer.rest?.finished
        ? 'resting'
        : current && !current.paused
          ? 'focusing'
          : 'idle'
    const roomId = studyRoom.room?.id || null
    return {
      device_id: presenceDeviceId(),
      position_epoch: studyRoom.epoch,
      position_seq: ++sequence,
      ...(studyRoom.intent || { position_action: 'heartbeat' }),
      room_id: roomId,
      status,
      focus_session_id: status === 'focusing' && roomId ? current.id || '' : '',
      task_client_id: status === 'focusing' && roomId ? current.taskId || '' : '',
      subject_client_id: current?.subjectId || '',
      subject_name: subjects.byId[current?.subjectId]?.name || '',
      mode: current?.mode || '',
      activity_type: current?.activityType || '',
      focus_started_at: status === 'focusing' ? current.startedAt : null,
      focus_elapsed_sec:
        status === 'focusing'
          ? Math.min(10800, Math.max(0, Math.floor(timer.elapsedSec || 0)))
          : null,
    }
  }

  function clearHeartbeat() {
    if (heartbeatTimer !== null) {
      clearTimeout(heartbeatTimer)
      heartbeatTimer = null
    }
  }

  function scheduleHeartbeat(nextDelay = delay) {
    if (stopped || pageHidden) return
    clearHeartbeat()
    heartbeatTimer = setTimeout(() => {
      beat()
    }, nextDelay)
  }

  async function beat() {
    if (stopped || pageHidden || auth.activatingAccount || !auth.isLoggedIn || auth.isSuperAdmin)
      return
    if (inFlight) {
      pending = true
      return
    }
    clearHeartbeat()
    pending = false
    const body = payload()
    const owner = auth.user?.id
    const generation = auth.sessionGeneration
    const current = () =>
      !stopped && owner === auth.user?.id && generation === auth.sessionGeneration
    const revision = studyRoom.revision
    inFlight = true
    try {
      const result = await groupApi.presence(body)
      if (!current() || pageHidden) return
      delay = BASE_DELAY
      if (Number.isSafeInteger(result?.positionEpoch)) {
        studyRoom.reconcile(result, revision)
      } else if (
        revision === studyRoom.revision &&
        studyRoom.room?.id === body.room_id &&
        result &&
        Object.hasOwn(result, 'roomId') &&
        result.roomId === null
      ) {
        studyRoom.leave()
      }
    } catch (error) {
      if (!current()) return
      delay =
        error?.status === 429
          ? Math.min(MAX_DELAY, delay * 2)
          : Math.min(30000, Math.max(15000, delay))
    } finally {
      if (current()) {
        inFlight = false
        if (pending && delay === BASE_DELAY) void beat()
        else scheduleHeartbeat()
      }
    }
  }

  function leave() {
    // pagehide may precede visibilitychange. The departing document must stay offline.
    pageHidden = true
    pending = false
    clearHeartbeat()
    if (!auth.accessToken || auth.isSuperAdmin) return
    fetch('/api/v1/group/presence', {
      method: 'POST',
      keepalive: true,
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${auth.accessToken}`,
      },
      body: JSON.stringify({
        device_id: presenceDeviceId(),
        status: 'offline',
        position_epoch: studyRoom.epoch,
        position_seq: ++sequence,
      }),
    }).catch(() => {})
  }

  function resume() {
    if (!pageHidden) return
    pageHidden = false
    beat()
  }

  watch(
    () => [
      auth.user?.id,
      auth.activatingAccount,
      timer.current?.startedAt,
      timer.isPaused,
      timer.isResting,
      timer.rest?.finished,
      studyRoom.revision,
    ],
    beat,
    { immediate: true },
  )

  document.addEventListener('visibilitychange', beat)
  window.addEventListener('pagehide', leave)
  window.addEventListener('pageshow', resume)
  window.addEventListener('yanshi:presence', beat)

  onBeforeUnmount(() => {
    stopped = true
    clearHeartbeat()
    document.removeEventListener('visibilitychange', beat)
    window.removeEventListener('pagehide', leave)
    window.removeEventListener('pageshow', resume)
    window.removeEventListener('yanshi:presence', beat)
  })
}
