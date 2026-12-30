<script setup>
import { computed, nextTick, onBeforeUnmount, ref, shallowReactive, shallowRef, watch } from 'vue'
import {
  ConnectionState,
  Room,
  RoomEvent,
  SubscriptionError,
  Track,
  TrackPublication,
  VideoPresets,
} from 'livekit-client'
import { roomApi } from '../api'

const props = defineProps({ roomId: { type: Number, required: true } })
const active = ref(false)
const connecting = ref(false)
const error = ref('')
// A device warning and a remote subscription failure can coexist. Keep SDK
// publication identities intact so late events cannot clear a replacement.
const subscriptionFailures = shallowReactive(new Map())
const connectionState = ref('disconnected')
const reconnecting = computed(() =>
  [ConnectionState.SignalReconnecting, ConnectionState.Reconnecting].includes(
    connectionState.value,
  ),
)
const muted = ref(false)
const cameraOff = ref(true)
const needsAudio = ref(false)
const videos = shallowRef([])
const sharing = ref(false)
const changing = ref(false)
const microphones = ref([])
const cameras = ref([])
const microphoneId = ref('')
const cameraId = ref('')
const peers = ref([])
const volumes = ref({})
const capacity = ref(25)
const canShare = !!navigator.mediaDevices?.getDisplayMedia
const selfVideo = ref(null)
const audioHost = ref(null)
const participantCount = ref(0)

let room = null
let alive = true
let generation = 0
let stopping = false
const remoteAudio = new Map()
let subscriptionTimer = null

// Pace WebRTC renegotiations on entry. Subscribe to every track, audio first.
function subscriptions(client, current) {
  const pending = new Map()
  const requested = new WeakSet()
  function drain() {
    subscriptionTimer = null
    // During reconnect the SDK can still be rebuilding subscription state.
    // Leave unsent publications out of requested until the connection is back.
    if (!current() || reconnecting.value) return
    const batch = [...pending.values()]
      .sort((a, b) => Number(a.kind !== Track.Kind.Audio) - Number(b.kind !== Track.Kind.Audio))
      .slice(0, 2)
    for (const pub of batch) {
      pending.delete(pub.trackSid)
      if (
        pub.isSubscribed ||
        requested.has(pub) ||
        pub.permissionStatus === TrackPublication.PermissionStatus.NotAllowed
      )
        continue
      requested.add(pub)
      pub.setSubscribed(true)
    }
    if (pending.size) subscriptionTimer = setTimeout(drain, 300)
  }
  function enqueue(pub) {
    if (!pub.isSubscribed && !requested.has(pub)) pending.set(pub.trackSid, pub)
    if (!reconnecting.value && !subscriptionTimer && pending.size)
      subscriptionTimer = setTimeout(drain, 0)
  }
  function failed(sid, participant, reason) {
    if (!participant || client.remoteParticipants.get(participant.identity) !== participant) return
    const pub = participant.trackPublications.get(sid)
    if (!pub || pub.isSubscribed) return
    const retryable = reason == null || reason === SubscriptionError.SE_UNKNOWN
    if (!retryable) {
      // A definitive failure can arrive while a retry is waiting in the queue.
      pending.delete(sid)
      requested.add(pub)
    }
    subscriptionFailures.set(pub, retryable)
  }
  function remove(pub) {
    if (pending.get(pub.trackSid) === pub) pending.delete(pub.trackSid)
    subscriptionFailures.delete(pub)
    requested.delete(pub)
  }
  function sync(reconnected = false) {
    pending.clear()
    const gone = new Set(subscriptionFailures.keys())
    for (const participant of client.remoteParticipants.values()) {
      for (const pub of participant.trackPublications.values()) {
        gone.delete(pub)
        if (pub.isSubscribed) subscriptionFailures.delete(pub)
        if (reconnected && subscriptionFailures.get(pub)) {
          // One retry per transient failure, even if Reconnected fires twice.
          subscriptionFailures.set(pub, false)
          requested.delete(pub)
        }
        enqueue(pub)
      }
    }
    for (const pub of gone) remove(pub)
  }
  return { enqueue, sync, failed, remove }
}

const statusText = computed(() => {
  if (connectionState.value === ConnectionState.Connected)
    return `${participantCount.value} / ${capacity.value} 在线`
  if (reconnecting.value) return '正在重新连接…'
  if (connecting.value) return '正在连接…'
  return '未连接'
})

function participantName(participant) {
  return participant?.name || participant?.identity || '研友'
}

function localVideoTrack() {
  return room?.localParticipant?.getTrackPublication(Track.Source.Camera)?.track || null
}

function bindSelf(element) {
  if (!element) return
  const track = localVideoTrack()
  if (track) track.attach(element)
}

function bindRemote(element, row) {
  if (element && !row.track.attachedElements?.includes(element)) row.track.attach(element)
}

function clearRemote(row) {
  row.track.detach()
}

function refreshParticipants() {
  if (!room) return
  participantCount.value = room.remoteParticipants.size + 1
  const rows = []
  const people = []
  for (const participant of room.remoteParticipants.values()) {
    people.push({ id: participant.identity, name: participantName(participant) })
    for (const pub of participant.videoTrackPublications.values()) {
      if (!pub.track || pub.isMuted) continue
      const screen = pub.source === Track.Source.ScreenShare
      rows.push({
        id: participant.identity + ':' + pub.trackSid,
        screen,
        nickname: participantName(participant) + (screen ? ' · 共享屏幕' : ''),
        track: pub.track,
      })
    }
  }
  const current = new Set(rows.map((r) => r.track))
  for (const old of videos.value) if (!current.has(old.track)) clearRemote(old)
  videos.value = rows.sort((a, b) => Number(b.screen) - Number(a.screen))
  peers.value = people
  sharing.value = room.localParticipant.isScreenShareEnabled
}

function setVolume(id, value) {
  volumes.value[id] = Number(value)
  room?.remoteParticipants.get(id)?.setVolume(Number(value) / 100)
}

function attachAudio(track, participant) {
  if (remoteAudio.has(track)) return
  const element = track.attach()
  element.autoplay = true
  element.setAttribute('data-livekit-audio', participant.identity)
  audioHost.value?.appendChild(element)
  remoteAudio.set(track, { element, id: participant.identity })
  if (volumes.value[participant.identity] != null)
    setVolume(participant.identity, volumes.value[participant.identity])
  element.play?.().catch(() => {
    if (remoteAudio.has(track)) needsAudio.value = true
  })
}

function detachAudio(track) {
  const attached = remoteAudio.get(track)
  if (!attached) return
  track.detach(attached.element)
  attached.element.remove()
  remoteAudio.delete(track)
}

async function playAudio() {
  const client = room
  try {
    await client.startAudio()
    await Promise.all([...remoteAudio.values()].map(({ element }) => element.play()))
    if (client === room) needsAudio.value = false
  } catch {
    if (client === room) needsAudio.value = true
  }
}

async function refreshDevices(client) {
  try {
    const devices = await navigator.mediaDevices.enumerateDevices()
    if (client !== room) return
    microphones.value = devices.filter((d) => d.kind === 'audioinput' && d.deviceId)
    cameras.value = devices.filter((d) => d.kind === 'videoinput' && d.deviceId)
    microphoneId.value = client.getActiveDevice('audioinput') || ''
    cameraId.value = client.getActiveDevice('videoinput') || ''
  } catch {
    /* 浏览器可限制设备枚举，仍可使用默认设备。 */
  }
}

async function changeMedia(fn) {
  if (!room || changing.value) return
  const client = room
  changing.value = true
  error.value = ''
  try {
    await fn(client)
    if (client !== room) return
    muted.value = !client.localParticipant.isMicrophoneEnabled
    cameraOff.value = !client.localParticipant.isCameraEnabled
    refreshParticipants()
    await nextTick()
    if (client === room) bindSelf(selfVideo.value)
  } catch (e) {
    if (client === room)
      error.value =
        e.name === 'NotAllowedError' ? '未获得设备或共享权限' : '设备切换失败，请检查权限和设备状态'
  } finally {
    if (client === room) {
      changing.value = false
      refreshDevices(client)
    }
  }
}

function switchDevice(kind, id) {
  return changeMedia(async (client) => {
    if (!(await client.switchActiveDevice(kind, id))) throw new Error()
  })
}

async function connect(withCamera = true) {
  if (active.value || connecting.value) return
  connecting.value = true
  error.value = ''
  const seq = ++generation
  try {
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error('当前浏览器不支持音视频，请使用 HTTPS 和较新的浏览器')
    }
    const grant = await roomApi.sfuToken(props.roomId)
    if (!alive || seq !== generation) return
    const client = new Room({
      singlePeerConnection: false,
      adaptiveStream: true,
      dynacast: true,
      videoCaptureDefaults: { resolution: VideoPresets.h360.resolution },
      audioCaptureDefaults: { echoCancellation: true, noiseSuppression: true },
    })
    room = client
    capacity.value = grant.max_participants || 25
    const current = () => alive && client === room && seq === generation
    const listen = (event, handler) =>
      client.on(event, (...args) => {
        if (current()) handler(...args)
      })
    const queue = subscriptions(client, current)
    listen(RoomEvent.ConnectionStateChanged, (state) => {
      const wasReconnecting = reconnecting.value
      connectionState.value = state
      if (wasReconnecting && state === ConnectionState.Connected) queue.sync()
      if (state === ConnectionState.Disconnected) {
        error.value ||= '音视频连接已断开，请重新加入'
        stop()
      }
    })
    listen(RoomEvent.TrackPublished, queue.enqueue)
    listen(RoomEvent.TrackSubscriptionFailed, queue.failed)
    listen(RoomEvent.TrackUnpublished, queue.remove)
    listen(RoomEvent.Reconnected, () => queue.sync(true))
    listen(RoomEvent.ParticipantConnected, refreshParticipants)
    listen(RoomEvent.ParticipantDisconnected, (participant) => {
      for (const [track, entry] of remoteAudio)
        if (entry.id === participant.identity) detachAudio(track)
      delete volumes.value[participant.identity]
      queue.sync()
      refreshParticipants()
    })
    listen(RoomEvent.TrackSubscribed, (track, publication, participant) => {
      subscriptionFailures.delete(publication)
      if (track.kind === Track.Kind.Audio) attachAudio(track, participant)
      refreshParticipants()
    })
    listen(RoomEvent.TrackUnsubscribed, (track) => {
      detachAudio(track)
      // SDK emits unsubscribe before clearing publication.track.
      queueMicrotask(() => {
        if (current()) refreshParticipants()
      })
    })
    for (const event of [
      RoomEvent.TrackUnpublished,
      RoomEvent.TrackMuted,
      RoomEvent.TrackUnmuted,
      RoomEvent.LocalTrackPublished,
      RoomEvent.LocalTrackUnpublished,
      RoomEvent.Reconnected,
    ]) {
      listen(event, () => {
        refreshParticipants()
        muted.value = !client.localParticipant.isMicrophoneEnabled
        cameraOff.value = !client.localParticipant.isCameraEnabled
        nextTick(() => {
          if (current()) bindSelf(selfVideo.value)
        })
      })
    }
    listen(RoomEvent.MediaDevicesChanged, () => refreshDevices(client))
    listen(RoomEvent.AudioPlaybackStatusChanged, () => {
      needsAudio.value = !client.canPlaybackAudio
    })
    listen(RoomEvent.MediaDevicesError, () => {
      error.value = '无法访问摄像头或麦克风，请检查浏览器权限'
    })
    await client.connect(grant.url, grant.token, { autoSubscribe: false })
    if (!alive || seq !== generation) {
      await client.disconnect()
      return
    }
    await nextTick()
    if (!current()) return
    queue.sync()
    if (selfVideo.value) bindSelf(selfVideo.value)
    try {
      await client.localParticipant.setMicrophoneEnabled(true)
      if (!current()) return
      muted.value = false
    } catch {
      if (!current()) return
      muted.value = true
      error.value = '麦克风未开启，可在浏览器允许权限后重新连接'
    }
    if (withCamera) {
      try {
        await client.localParticipant.setCameraEnabled(true)
        if (!current()) return
        cameraOff.value = false
      } catch {
        if (!current()) return
        error.value ||= '摄像头未开启，可仅用麦克风继续'
      }
    }
    cameraOff.value = !client.localParticipant.getTrackPublication(Track.Source.Camera)?.track
    if (!current()) return
    refreshDevices(client)
    active.value = true
    connecting.value = false
    connectionState.value = client.state
    await nextTick()
    if (!current()) return
    bindSelf(selfVideo.value)
    refreshParticipants()
  } catch (e) {
    if (seq === generation) {
      error.value =
        e.name === 'NotAllowedError'
          ? '未获得设备权限，请在浏览器的网站设置中允许后重试'
          : e.message || '无法连接音视频房'
      stop()
    }
  }
  if (seq === generation) connecting.value = false
}

function stop() {
  if (stopping) return
  stopping = true
  generation += 1
  subscriptionFailures.clear()
  clearTimeout(subscriptionTimer)
  subscriptionTimer = null
  for (const row of videos.value) clearRemote(row)
  videos.value = []
  for (const identity of [...remoteAudio.keys()]) detachAudio(identity)
  const current = room
  room = null
  microphones.value = []
  cameras.value = []
  cameraId.value = ''
  microphoneId.value = ''
  peers.value = []
  volumes.value = {}
  sharing.value = false
  changing.value = false
  if (current) current.disconnect().catch(() => {})
  if (selfVideo.value) selfVideo.value.srcObject = null
  active.value = false
  connecting.value = false
  muted.value = false
  cameraOff.value = true
  needsAudio.value = false
  participantCount.value = 0
  connectionState.value = 'disconnected'
  stopping = false
}

watch(() => props.roomId, stop)
onBeforeUnmount(() => {
  alive = false
  stop()
})
</script>

<template>
  <section class="card room-media" aria-label="25 人 SFU 音视频共学">
    <header>
      <h2>和研友一起学</h2>
      <span>{{ statusText }}</span>
    </header>
    <p v-if="!active">25 人 SFU 房间按需开启摄像头或仅开麦，离开页面时自动关闭设备。</p>
    <p v-if="error" role="alert" class="media-error">{{ error }}</p>
    <p v-if="subscriptionFailures.size" role="status" class="media-error">
      部分研友的音视频暂时无法接收，若持续未恢复，请重新加入。
    </p>
    <div v-show="active || connecting" class="media-grid">
      <figure class="self-video">
        <video ref="selfVideo" autoplay muted playsinline aria-label="我的画面"></video>
        <span v-if="cameraOff" class="camera-placeholder">摄像头已关闭</span>
        <figcaption>我{{ muted ? ' · 已静音' : '' }}</figcaption>
      </figure>
      <figure v-for="user in videos" :key="user.id" :class="{ screen: user.screen }">
        <video
          :ref="(element) => bindRemote(element, user)"
          autoplay
          playsinline
          :aria-label="user.nickname + '的画面'"
        ></video>
        <figcaption>{{ user.nickname }}</figcaption>
      </figure>
    </div>
    <div ref="audioHost" class="audio-host" aria-hidden="true"></div>
    <button v-if="needsAudio" class="btn btn-outline btn-block" @click="playAudio">
      点击播放研友声音
    </button>
    <details v-if="active" class="media-config">
      <summary>设备与研友音量</summary>
      <label v-if="microphones.length"
        >麦克风
        <select
          :value="microphoneId"
          :disabled="changing"
          @change="switchDevice('audioinput', $event.target.value)"
        >
          <option disabled value="">系统默认</option>
          <option
            v-for="(device, i) in microphones"
            :key="device.deviceId"
            :value="device.deviceId"
          >
            {{ device.label || '麦克风 ' + (i + 1) }}
          </option>
        </select></label
      >
      <label v-if="cameras.length"
        >摄像头
        <select
          :value="cameraId"
          :disabled="changing"
          @change="switchDevice('videoinput', $event.target.value)"
        >
          <option disabled value="">系统默认</option>
          <option v-for="(device, i) in cameras" :key="device.deviceId" :value="device.deviceId">
            {{ device.label || '摄像头 ' + (i + 1) }}
          </option>
        </select></label
      >
      <label v-for="peer in peers" :key="peer.id"
        >{{ peer.name }}
        <input
          type="range"
          min="0"
          max="100"
          :value="volumes[peer.id] ?? 100"
          @input="setVolume(peer.id, $event.target.value)"
        />
        {{ volumes[peer.id] ?? 100 }}%
      </label>
    </details>
    <div class="media-actions">
      <template v-if="!active">
        <button v-if="connecting" class="btn btn-danger" @click="stop">取消连接</button>
        <button class="btn btn-primary" :disabled="connecting" @click="connect(true)">
          {{ connecting ? '正在连接…' : '开启摄像头共学' }}
        </button>
        <button class="btn btn-outline" :disabled="connecting" @click="connect(false)">
          仅开麦
        </button>
      </template>
      <template v-else>
        <button
          class="btn btn-outline"
          :disabled="changing"
          @click="changeMedia((c) => c.localParticipant.setMicrophoneEnabled(muted))"
        >
          {{ muted ? '取消静音' : '静音' }}
        </button>
        <button
          class="btn btn-outline"
          :disabled="changing"
          @click="changeMedia((c) => c.localParticipant.setCameraEnabled(cameraOff))"
        >
          {{ cameraOff ? '打开画面' : '关闭画面' }}
        </button>
        <button
          v-if="canShare"
          class="btn btn-outline"
          :disabled="changing"
          @click="
            changeMedia((c) => c.localParticipant.setScreenShareEnabled(!sharing, { audio: false }))
          "
        >
          {{ sharing ? '停止共享' : '共享屏幕' }}
        </button>
        <button class="btn btn-danger" @click="stop">关闭音视频</button>
      </template>
    </div>
  </section>
</template>

<style scoped>
.room-media {
  margin-top: 16px;
  grid-column: 1/-1;
}
header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  margin-bottom: 8px;
}
header h2 {
  margin: 0;
  font-size: 15px;
}
header span {
  font-size: 12px;
  color: var(--muted, #6b7280);
}
.media-error {
  color: #b42318;
  font-size: 12px;
  margin: 6px 0;
}
.media-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 8px;
  margin: 10px 0;
}
figure {
  margin: 0;
  position: relative;
  overflow: hidden;
  border-radius: 12px;
  background: #1f2923;
  aspect-ratio: 16/10;
}
video {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.camera-placeholder {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  color: #d7ded8;
  font-size: 12px;
}
figcaption {
  position: absolute;
  left: 8px;
  bottom: 8px;
  padding: 2px 7px;
  border-radius: 999px;
  background: rgba(0, 0, 0, 0.55);
  color: #fff;
  font-size: 11px;
}
.screen {
  grid-column: 1/-1;
  aspect-ratio: 16/9;
}
.screen video {
  object-fit: contain;
}
.media-config {
  font-size: 0.86rem;
  margin: 0.6rem 0;
}
.media-config summary {
  cursor: pointer;
}
.media-config label {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  overflow-wrap: anywhere;
  flex-wrap: wrap;
  margin-top: 0.6rem;
}
.media-config select {
  max-width: 100%;
  min-width: 0;
}
.audio-host {
  display: none;
}
.media-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
}
.btn {
  border-radius: 10px;
  padding: 8px 12px;
  font-size: 13px;
  cursor: pointer;
}
.btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.btn-primary {
  background: #2f6b4f;
  color: #fff;
  border: 1px solid #2f6b4f;
}
.btn-outline {
  background: #fff;
  color: #2f6b4f;
  border: 1px solid #b9cabd;
}
.btn-danger {
  background: #fff;
  color: #b42318;
  border: 1px solid #e4b4ae;
}
.btn-block {
  width: 100%;
}
</style>
