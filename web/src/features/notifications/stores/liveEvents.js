import { defineStore } from 'pinia'
import { eventApi } from '../../../api'
import { useNotificationsStore } from './notifications'

let socket = null
let retryTimer = null
let stopped = true
let generation = 0

function clearRetry() {
  if (retryTimer) clearTimeout(retryTimer)
  retryTimer = null
}

export const useLiveEventsStore = defineStore('liveEvents', {
  state: () => ({
    connected: false,
    messagesSeq: 0,
    noticesSeq: 0,
    reconnectCount: 0,
    lastEventAt: 0,
  }),
  actions: {
    start() {
      this.stop()
      stopped = false
      this.connected = false
      this.reconnectCount = 0
      void this._connect()
    },
    async _connect() {
      if (stopped || typeof EventSource === 'undefined') return
      const mine = ++generation
      try {
        const ticket = await eventApi.ticket()
        if (stopped || mine !== generation) return
        const url = `/api/v1/events/stream?ticket=${encodeURIComponent(ticket.ticket)}`
        socket = new EventSource(url)
        socket.onopen = () => {
          if (stopped || mine !== generation) return
          this.connected = true
        }
        socket.addEventListener('ready', () => {
          if (stopped || mine !== generation) return
          this.connected = true
          this.lastEventAt = Date.now()
          // Each stream starts at the server's current cursor. Read both
          // resources again to cover changes made before this connection.
          this.messagesSeq += 1
          this.noticesSeq += 1
          void useNotificationsStore().refresh()
        })
        socket.addEventListener('message', () => {
          if (stopped || mine !== generation) return
          this.connected = true
          this.messagesSeq += 1
          this.lastEventAt = Date.now()
          void useNotificationsStore().refresh()
        })
        socket.addEventListener('expired', () => {
          this.stop()
        })
        socket.addEventListener('notice', () => {
          if (stopped || mine !== generation) return
          this.connected = true
          this.noticesSeq += 1
          this.lastEventAt = Date.now()
          void useNotificationsStore().refresh()
        })
        socket.onerror = () => {
          if (stopped || mine !== generation) return
          this.connected = false
          socket?.close()
          socket = null
          this.reconnectCount += 1
          clearRetry()
          retryTimer = setTimeout(() => {
            if (!stopped) void this._connect()
          }, 4000)
        }
      } catch {
        if (stopped || mine !== generation) return
        this.connected = false
        this.reconnectCount += 1
        clearRetry()
        retryTimer = setTimeout(() => {
          if (!stopped) void this._connect()
        }, 6000)
      }
    },
    stop() {
      stopped = true
      generation += 1
      clearRetry()
      if (socket) {
        socket.close()
        socket = null
      }
      this.connected = false
    },
  },
})
