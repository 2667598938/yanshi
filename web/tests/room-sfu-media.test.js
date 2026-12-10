// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

const rooms = []
vi.mock('livekit-client', () => {
  class Room {
    constructor() {
      // livekit-client v2: 远端成员在 remoteParticipants，没有 participants 属性
      this.remoteParticipants = new Map()
      this.handlers = {}
      this.state = 'connected'
      this.localParticipant = {
        getTrackPublication: () => null,
        setMicrophoneEnabled: vi.fn().mockResolvedValue(),
        setCameraEnabled: vi.fn().mockResolvedValue(),
      }
      rooms.push(this)
    }
    on(event, handler) {
      this.handlers[event] = handler
    }
    async connect() {}
    async disconnect() {}
  }
  return {
    Room,
    ConnectionState: { Connected: 'connected', Disconnected: 'disconnected' },
    RoomEvent: {
      ConnectionStateChanged: 'connectionStateChanged',
      ParticipantConnected: 'participantConnected',
      ParticipantDisconnected: 'participantDisconnected',
      TrackSubscribed: 'trackSubscribed',
      TrackUnsubscribed: 'trackUnsubscribed',
      LocalTrackPublished: 'localTrackPublished',
      LocalTrackUnpublished: 'localTrackUnpublished',
      ActiveSpeakersChanged: 'activeSpeakersChanged',
      MediaDevicesError: 'mediaDevicesError',
    },
    Track: {
      Kind: { Audio: 'audio', Video: 'video', Unknown: 'unknown' },
      Source: { Camera: 'camera', Microphone: 'microphone' },
    },
    VideoPresets: { h360: { resolution: { width: 640, height: 360 } } },
  }
})
vi.mock('../src/api', () => ({
  roomApi: { sfuToken: vi.fn().mockResolvedValue({ url: 'wss://example.invalid', token: 't' }) },
}))

import RoomSfuMedia from '../src/components/RoomSfuMedia.vue'

let wrapper
beforeEach(() => {
  rooms.length = 0
  vi.stubGlobal('navigator', { mediaDevices: { getUserMedia: vi.fn() } })
  wrapper = mount(RoomSfuMedia, { props: { roomId: 9 } })
})
afterEach(() => {
  wrapper?.unmount()
  vi.restoreAllMocks()
})

it('SFU 远端视频按 remoteParticipants 渲染并计人数', async () => {
  await wrapper.get('.ub-btn--primary').trigger('click')
  await flushPromises()
  const room = rooms[0]
  expect(room.participants).toBeUndefined()
  const track = { attach: vi.fn(), detach: vi.fn() }
  room.remoteParticipants.set('u2', {
    identity: 'u2',
    name: '研友乙',
    videoTrackPublications: new Map([['cam', { track, isMuted: false }]]),
  })
  room.handlers.trackSubscribed({ kind: 'video' }, {}, room.remoteParticipants.get('u2'))
  await flushPromises()
  expect(wrapper.text()).toContain('研友乙')
  expect(wrapper.text()).toContain('2 / 25 在线')
  expect(track.attach).toHaveBeenCalled()
})

it('远端离开后视频与人数同步移除', async () => {
  await wrapper.get('.ub-btn--primary').trigger('click')
  await flushPromises()
  const room = rooms[0]
  const participant = {
    identity: 'u3',
    name: '研友丙',
    videoTrackPublications: new Map([
      ['cam', { track: { attach: vi.fn(), detach: vi.fn() }, isMuted: false }],
    ]),
  }
  room.remoteParticipants.set('u3', participant)
  room.handlers.participantConnected(participant)
  await flushPromises()
  expect(wrapper.text()).toContain('研友丙')
  room.remoteParticipants.delete('u3')
  room.handlers.participantDisconnected(participant)
  await flushPromises()
  expect(wrapper.text()).not.toContain('研友丙')
  expect(wrapper.text()).toContain('1 / 25 在线')
})
