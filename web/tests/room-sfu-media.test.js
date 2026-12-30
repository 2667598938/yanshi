// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { beforeEach, afterEach, it, vi, expect } from 'vitest'
import {
  ConnectionState,
  RoomEvent,
  SubscriptionError,
  Track,
  TrackPublication,
} from 'livekit-client'
import RoomSfuMedia from '../src/components/RoomSfuMedia.vue'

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

async function subscriptionFixture(count) {
  const w = mount(RoomSfuMedia, { props: { roomId: 1 } })
  await w.findAll('button')[1].trigger('click')
  await flushPromises()
  const pubs = Array.from({ length: count }, (_, i) => ({
    trackSid: 'track-' + i,
    kind: Track.Kind.Video,
    isSubscribed: false,
    setSubscribed: vi.fn(),
    permissionStatus: TrackPublication.PermissionStatus.Allowed,
  }))
  const tracks = new Map(pubs.map((pub) => [pub.trackSid, pub]))
  const member = { identity: 'remote', trackPublications: tracks, videoTrackPublications: tracks }
  client.remoteParticipants.set(member.identity, member)
  vi.useFakeTimers()
  try {
    for (const pub of pubs) client.emit(RoomEvent.TrackPublished, pub, member)
    vi.advanceTimersByTime(1000)
    for (const pub of pubs) expect(pub.setSubscribed).toHaveBeenCalledExactlyOnceWith(true)
    return { w, pubs, member }
  } catch (error) {
    w.unmount()
    vi.useRealTimers()
    throw error
  }
}

it('重连仅重试暂时失败的订阅，成功、撤权、编码不支持或已撤回的轨道不会重发', async () => {
  const { w, pubs, member } = await subscriptionFixture(6)
  try {
    const [failed, playing, denied, unsupported, removed, missing] = pubs
    playing.isSubscribed = true
    for (const pub of [failed, denied, removed])
      client.emit(RoomEvent.TrackSubscriptionFailed, pub.trackSid, member)
    denied.permissionStatus = TrackPublication.PermissionStatus.NotAllowed
    client.emit(
      RoomEvent.TrackSubscriptionFailed,
      unsupported.trackSid,
      member,
      SubscriptionError.SE_CODEC_UNSUPPORTED,
    )
    client.emit(
      RoomEvent.TrackSubscriptionFailed,
      missing.trackSid,
      member,
      SubscriptionError.SE_TRACK_NOTFOUND,
    )
    member.trackPublications.delete(removed.trackSid)
    client.emit(RoomEvent.TrackUnpublished, removed, member)
    for (const state of [ConnectionState.SignalReconnecting, ConnectionState.Reconnecting]) {
      client.emit(RoomEvent.ConnectionStateChanged, state)
      await w.vm.$nextTick()
      expect(w.text()).toContain('正在重新连接')
    }
    client.emit(RoomEvent.ConnectionStateChanged, ConnectionState.Connected)
    client.emit(RoomEvent.Reconnected)
    client.emit(RoomEvent.Reconnected)
    vi.advanceTimersByTime(2000)
    expect(failed.setSubscribed).toHaveBeenCalledTimes(2)
    for (const pub of pubs.slice(1)) expect(pub.setSubscribed).toHaveBeenCalledTimes(1)
  } finally {
    w.unmount()
    vi.useRealTimers()
  }
})

it('研友轨道恢复或撤回时仅清理对应警告，不覆盖设备错误', async () => {
  const {
    w,
    pubs: [a, b],
    member,
  } = await subscriptionFixture(2)
  try {
    client.emit(RoomEvent.MediaDevicesError)
    for (const pub of [a, b]) client.emit(RoomEvent.TrackSubscriptionFailed, pub.trackSid, member)
    await w.vm.$nextTick()
    expect(w.text()).toContain('无法访问摄像头')
    expect(w.text()).toContain('暂时无法接收')
    a.isSubscribed = true
    client.emit(RoomEvent.TrackSubscribed, { kind: Track.Kind.Video }, a, member)
    await w.vm.$nextTick()
    expect(w.text()).toContain('暂时无法接收')
    member.trackPublications.delete(b.trackSid)
    client.emit(RoomEvent.TrackUnpublished, b, member)
    client.emit(RoomEvent.TrackSubscriptionFailed, b.trackSid, member)
    await w.vm.$nextTick()
    expect(w.text()).not.toContain('暂时无法接收')
    expect(w.text()).toContain('无法访问摄像头')
  } finally {
    w.unmount()
    vi.useRealTimers()
  }
})

it('切房丢弃旧房间的失败记录和待重试订阅', async () => {
  const {
    w,
    pubs: [pub],
    member,
  } = await subscriptionFixture(1)
  try {
    const old = client
    old.emit(RoomEvent.TrackSubscriptionFailed, pub.trackSid, member)
    old.emit(RoomEvent.Reconnected)
    await w.setProps({ roomId: 2 })
    old.emit(RoomEvent.TrackSubscriptionFailed, pub.trackSid, member)
    vi.advanceTimersByTime(1000)
    expect(pub.setSubscribed).toHaveBeenCalledTimes(1)
    expect(w.text()).not.toContain('暂时无法接收')
  } finally {
    w.unmount()
    vi.useRealTimers()
  }
})

it('重连排队期间收到确定失败或研友离开时，取消重试和已失效的警告', async () => {
  const {
    w,
    pubs: [a, b],
    member,
  } = await subscriptionFixture(2)
  try {
    for (const pub of [a, b])
      client.emit(
        RoomEvent.TrackSubscriptionFailed,
        pub.trackSid,
        member,
        SubscriptionError.SE_UNKNOWN,
      )
    client.emit(RoomEvent.Reconnected)
    client.emit(
      RoomEvent.TrackSubscriptionFailed,
      a.trackSid,
      member,
      SubscriptionError.SE_CODEC_UNSUPPORTED,
    )
    vi.advanceTimersByTime(350)
    expect(a.setSubscribed).toHaveBeenCalledTimes(1)
    expect(b.setSubscribed).toHaveBeenCalledTimes(2)
    client.remoteParticipants.delete(member.identity)
    client.emit(RoomEvent.ParticipantDisconnected, member)
    client.emit(RoomEvent.TrackSubscriptionFailed, b.trackSid, member)
    await w.vm.$nextTick()
    expect(w.text()).not.toContain('暂时无法接收')
  } finally {
    w.unmount()
    vi.useRealTimers()
  }
})

it('25 人双轨排队期间暂停断线发送，重连后每人只请求其余 24 人的 48 路', async () => {
  const requests = new Set()
  for (let receiver = 1; receiver <= 25; receiver++) {
    const w = mount(RoomSfuMedia, { props: { roomId: 1 } })
    await w.findAll('button')[1].trigger('click')
    await flushPromises()
    vi.useFakeTimers()
    const calls = []
    try {
      for (let sender = 1; sender <= 25; sender++) {
        if (sender === receiver) continue
        const tracks = new Map()
        const member = {
          identity: String(sender),
          trackPublications: tracks,
          videoTrackPublications: new Map(),
        }
        client.remoteParticipants.set(member.identity, member)
        for (const kind of [Track.Kind.Video, Track.Kind.Audio]) {
          const trackSid = sender + '-' + kind
          const pub = { trackSid, kind, setSubscribed: () => calls.push(trackSid) }
          tracks.set(trackSid, pub)
          client.emit(RoomEvent.TrackPublished, pub, member)
        }
      }
      vi.advanceTimersByTime(1)
      expect(calls).toHaveLength(2)
      client.emit(RoomEvent.ConnectionStateChanged, ConnectionState.SignalReconnecting)
      vi.advanceTimersByTime(600)
      client.emit(RoomEvent.ConnectionStateChanged, ConnectionState.Reconnecting)
      vi.advanceTimersByTime(8000)
      expect(calls).toHaveLength(2)
      client.emit(RoomEvent.ConnectionStateChanged, ConnectionState.Connected)
      client.emit(RoomEvent.Reconnected)
      vi.advanceTimersByTime(7500)
      expect(calls).toHaveLength(48)
      for (const sid of calls) requests.add(receiver + '-' + sid)
    } finally {
      w.unmount()
      vi.useRealTimers()
    }
  }
  expect(requests.size).toBe(1200)
})

it('只恢复信令时按最新成员和权限补发，跳过断线时撤回和撤权的轨道', async () => {
  const { w, member } = await subscriptionFixture(1)
  try {
    client.emit(RoomEvent.ConnectionStateChanged, ConnectionState.SignalReconnecting)
    const added = ['withdrawn', 'denied', 'available'].map((trackSid) => {
      const pub = { trackSid, kind: Track.Kind.Video, setSubscribed: vi.fn() }
      member.trackPublications.set(trackSid, pub)
      client.emit(RoomEvent.TrackPublished, pub, member)
      return pub
    })
    vi.advanceTimersByTime(900)
    for (const pub of added) expect(pub.setSubscribed).not.toHaveBeenCalled()
    member.trackPublications.delete(added[0].trackSid)
    added[1].permissionStatus = TrackPublication.PermissionStatus.NotAllowed
    client.emit(RoomEvent.ConnectionStateChanged, ConnectionState.Connected)
    vi.advanceTimersByTime(900)
    expect(added[0].setSubscribed).not.toHaveBeenCalled()
    expect(added[1].setSubscribed).not.toHaveBeenCalled()
    expect(added[2].setSubscribed).toHaveBeenCalledExactlyOnceWith(true)
  } finally {
    w.unmount()
    vi.useRealTimers()
  }
})
