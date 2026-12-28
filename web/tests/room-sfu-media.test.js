// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { beforeEach, afterEach, it, vi, expect } from 'vitest'
import { RoomEvent, Track } from 'livekit-client'
import RoomSfuMedia from '../src/features/rooms/components/RoomSfuMedia.vue'

vi.mock('../src/api', () => ({
  roomApi: {
    sfuToken: vi.fn(async () => ({
      url: 'ws://127.0.0.1',
      token: 'fixture',
      max_participants: 25,
    })),
  },
}))
let client
beforeEach(() => {
  Object.defineProperty(navigator, 'mediaDevices', {
    configurable: true,
    value: { getUserMedia: vi.fn(), getDisplayMedia: vi.fn(), enumerateDevices: async () => [] },
  })
})
vi.mock('livekit-client', async (importOriginal) => {
  const real = await importOriginal()
  return {
    ...real,
    Room: class extends real.Room {
      constructor(opts) {
        super(opts)
        client = this
        this.connect = vi.fn(async () => {})
        this.disconnect = vi.fn(async () => {})
        this.localParticipant.setMicrophoneEnabled = vi.fn(async () => {})
        this.localParticipant.setCameraEnabled = vi.fn(async () => {})
        this.localParticipant.setScreenShareEnabled = vi.fn(async () => {})
      }
    },
  }
})
afterEach(() => vi.restoreAllMocks())
it('renders camera and screen for one remote participant and detaches on mute', async () => {
  const w = mount(RoomSfuMedia, { props: { roomId: 1 } })
  await w.findAll('button')[1].trigger('click')
  await flushPromises()
  expect(client.localParticipant.setMicrophoneEnabled).toHaveBeenCalledWith(true)
  const tracks = [Track.Source.Camera, Track.Source.ScreenShare].map((source, i) => ({
    source,
    trackSid: 'v' + i,
    track: { source, kind: Track.Kind.Video, attach: vi.fn(), detach: vi.fn() },
  }))
  const member = {
    identity: 'peer',
    name: '远端',
    videoTrackPublications: new Map(tracks.map((t) => [t.trackSid, t])),
  }
  client.remoteParticipants.set('peer', member)
  client.emit(RoomEvent.ParticipantConnected, member)
  await flushPromises()
  expect(w.findAll('video')).toHaveLength(3)
  tracks[0].isMuted = true
  client.emit(RoomEvent.TrackMuted, tracks[0], member)
  await flushPromises()
  expect(w.findAll('video')).toHaveLength(2)
  expect(tracks[0].track.detach).toHaveBeenCalled()
  const screen = tracks[1].track
  client.emit(RoomEvent.TrackUnsubscribed, screen, tracks[1], member)
  tracks[1].track = undefined
  await flushPromises()
  expect(w.findAll('video')).toHaveLength(1)
  expect(screen.detach).toHaveBeenCalled()
  w.unmount()
  expect(client.disconnect).toHaveBeenCalled()
})

it('drops callbacks from a previous room after navigation', async () => {
  const w = mount(RoomSfuMedia, { props: { roomId: 1 } })
  await w.findAll('button')[1].trigger('click')
  await flushPromises()
  const old = client
  await w.setProps({ roomId: 2 })
  await w.findAll('button')[1].trigger('click')
  await flushPromises()
  const track = { kind: Track.Kind.Audio, attach: vi.fn() }
  old.emit(RoomEvent.TrackSubscribed, track, {}, { identity: 'stale' })
  expect(track.attach).not.toHaveBeenCalled()
  expect(old.disconnect).toHaveBeenCalled()
  expect(client.disconnect).not.toHaveBeenCalled()
  w.unmount()
})
it('paces the initial subscription burst and drops unpublished tracks', async () => {
  const w = mount(RoomSfuMedia, { props: { roomId: 1 } })
  await w.findAll('button')[1].trigger('click')
  await flushPromises()
  const calls = []
  const publications = Array.from({ length: 6 }, (_, i) => ({
    kind: i === 4 ? Track.Kind.Audio : Track.Kind.Video,
    trackSid: String(i),
    setSubscribed: () => calls.push(i),
  }))
  vi.useFakeTimers()
  try {
    for (const pub of publications) client.emit(RoomEvent.TrackPublished, pub)
    client.emit(RoomEvent.TrackPublished, publications[1])
    client.emit(RoomEvent.TrackUnpublished, publications[3])
    vi.advanceTimersByTime(1)
    expect(calls).toEqual([4, 0])
    vi.advanceTimersByTime(800)
    expect(calls).toEqual([4, 0, 1, 2, 5])
  } finally {
    w.unmount()
    vi.useRealTimers()
  }
})
