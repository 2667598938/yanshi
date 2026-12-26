import { watch, onBeforeUnmount } from 'vue'
import { groupApi, roomApi } from '../../../api'
import { useAuthStore } from '../../account/stores/auth'
import { useTimerStore } from '../../study/stores/timer'
import { useSubjectsStore } from '../../study/stores/subjects'
import { presenceDeviceId } from '../utils/presence'
import { useStudyRoomStore } from '../stores/studyRoom'

const BASE_DELAY = 10000
const MAX_DELAY = 60000

export function useGroupPresence() {
  const auth = useAuthStore()
  const timer = useTimerStore()
  const subjects = useSubjectsStore()
  const studyRoom = useStudyRoomStore()

  watch(
    () => auth.user?.id,
    async (id) => {
      studyRoom.load(id)
      if (!id || auth.isSuperAdmin || studyRoom.room) return
      const revision = studyRoom.revision
      try {
        const rooms = await roomApi.list()
        if (auth.user?.id !== id || studyRoom.revision !== revision || studyRoom.room) return
        const joined = rooms.find((room) => room.joined || room.my_role === 'owner')
        if (joined) studyRoom.enter(joined, id)
      } catch {
        /* Keep the last confirmed membership when offline. */
      }
    },
    { immediate: true },
  )

  let inFlight = false
  let heartbeatTimer = null
  let delay = BASE_DELAY
  let stopped = false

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
      room_id: roomId,
      status,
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
    if (stopped) return
    clearHeartbeat()
    heartbeatTimer = setTimeout(() => {
      beat()
    }, nextDelay)
  }

  async function beat() {
    if (stopped || inFlight || !auth.isLoggedIn || auth.isSuperAdmin) return
    const body = payload()
    const owner = auth.user?.id
    inFlight = true
    try {
      const result = await groupApi.presence(body)
      delay = BASE_DELAY
      if (
        owner === auth.user?.id &&
        studyRoom.room?.id === body.room_id &&
        result &&
        Object.hasOwn(result, 'roomId') &&
        result.roomId === null
      ) {
        studyRoom.leave()
      }
    } catch (error) {
      delay =
        error?.status === 429
          ? Math.min(MAX_DELAY, delay * 2)
          : Math.min(30000, Math.max(15000, delay))
    } finally {
      inFlight = false
      scheduleHeartbeat()
    }
  }

  function leave() {
    if (!auth.accessToken) return
    fetch('/api/v1/group/presence', {
      method: 'POST',
      keepalive: true,
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${auth.accessToken}`,
      },
      body: JSON.stringify({ device_id: presenceDeviceId(), status: 'offline' }),
    }).catch(() => {})
  }

  watch(
    () => [
      auth.user?.id,
      timer.current?.startedAt,
      timer.isPaused,
      timer.isResting,
      timer.rest?.finished,
      studyRoom.room?.id,
    ],
    beat,
    { immediate: true },
  )

  document.addEventListener('visibilitychange', beat)
  window.addEventListener('pagehide', leave)
  window.addEventListener('yanshi:presence', beat)

  onBeforeUnmount(() => {
    stopped = true
    clearHeartbeat()
    document.removeEventListener('visibilitychange', beat)
    window.removeEventListener('pagehide', leave)
    window.removeEventListener('yanshi:presence', beat)
  })
}
