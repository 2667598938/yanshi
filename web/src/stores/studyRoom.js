import { defineStore } from 'pinia'
import { presenceDeviceId } from '../utils/presence'

const key = (owner) => `yanshi:co-study:${owner}`
function forget(owner) {
  try {
    if (owner) sessionStorage.removeItem(key(owner))
  } catch {
    /* Persistence is optional. */
  }
}

export const useStudyRoomStore = defineStore('studyRoom', {
  state: () => ({
    owner: null,
    room: null,
    mirror: null,
    revision: 0,
    epoch: 0,
    intent: null,
    notice: '',
  }),
  actions: {
    load(owner, { newSession = false } = {}) {
      if (!newSession && owner === this.owner) return
      forget(this.owner)
      this.owner = owner || null
      this.revision += 1
      this.epoch = 0
      this.room = this.mirror = this.intent = null
      this.notice = ''
      if (!owner) return
      // A login inside an already reloaded document is not another reload.
      if (newSession) return forget(owner)
      try {
        const saved = JSON.parse(sessionStorage.getItem(key(owner)) || 'null')
        // A duplicated tab can inherit storage. Only a reload may restore the
        // previous document, subject to a matching controller and epoch.
        if (
          performance.getEntriesByType('navigation')[0]?.type === 'reload' &&
          Number.isSafeInteger(saved?.epoch) &&
          saved.epoch > 0 &&
          Number.isSafeInteger(saved.room?.id) &&
          saved.room.id > 0 &&
          saved.device
        ) {
          this.room = saved.room
          this.epoch = saved.epoch
          this.intent = { position_action: 'resume', previous_device_id: saved.device }
        }
      } catch {
        /* A new tab starts as an observer. */
      }
      forget(owner)
    },
    enter(room, owner) {
      this.load(owner)
      if (!owner || !Number.isSafeInteger(room?.id) || room.id <= 0) return
      forget(this.owner)
      this.room = { id: room.id, name: room.name || '自习室' }
      this.mirror = null
      this.intent = { position_action: 'enter', sharing_revision: room.sharing?.revision }
      this.notice = ''
      this.revision += 1
    },
    leave() {
      forget(this.owner)
      this.room = null
      this.intent = { position_action: 'leave' }
      this.notice = ''
      this.revision += 1
    },
    reconcile(result, revision) {
      if (!Number.isSafeInteger(result?.positionEpoch) || result.positionEpoch < this.epoch) return
      if (revision !== this.revision) {
        // Chain a newer local action only to our own accepted change. A lost
        // race must never be retried against another device's newer epoch.
        if (result.positionAccepted) this.epoch = result.positionEpoch
        return
      }
      this.epoch = result.positionEpoch
      const previous = this.room
      const intent = this.intent
      this.intent = null
      // A passive poll, including one after an account switch in this document,
      // cannot restore a visit without a matching local intent.
      this.room =
        previous && previous.id === result.roomId && result.currentRoom?.id === result.roomId
          ? result.currentRoom
          : null
      this.mirror = this.room ? null : result.currentRoom || null
      if (previous?.id !== this.room?.id && (previous || intent)) {
        this.notice = this.mirror
          ? '共学位置已更新，本设备已停止同步。'
          : '共学位置已失效，请确认房间和共享设置后重新进入。'
      }
      if (!this.room) return forget(this.owner)
      try {
        sessionStorage.setItem(
          key(this.owner),
          JSON.stringify({ room: this.room, epoch: this.epoch, device: presenceDeviceId() }),
        )
      } catch {
        /* Without storage a reload starts as an observer. */
      }
    },
  },
})
