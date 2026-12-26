<script setup>
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'
import { ConnectionState, Room, RoomEvent, Track, VideoPresets } from 'livekit-client'
import { roomApi } from '../../../api'

const props = defineProps({ roomId: { type: Number, required: true } })
const active = ref(false)
const connecting = ref(false)
const error = ref('')
const connectionState = ref('disconnected')
const muted = ref(false)
const cameraOff = ref(true)
const needsAudio = ref(false)
const videos = ref([])
const selfVideo = ref(null)
const audioHost = ref(null)
const participantCount = ref(0)

let room = null
let alive = true
let generation = 0
let stopping = false
const remoteAudio = new Map()

const statusText = computed(() => {
  if (connectionState.value === ConnectionState.Connected)
    return `${participantCount.value} / 25 在线`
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
  if (!element || !row.track) return
  row.track.attach(element)
}

function clearRemote(row) {
  row.track?.detach()
}

async function refreshParticipants() {
  if (!room) return
  participantCount.value = room.participants.size + 1
  const rows = []
  for (const participant of room.participants.values()) {
    const publication = [...participant.videoTrackPublications.values()].find(
      (item) => item.track && !item.isMuted,
    )
    if (publication?.track) {
      rows.push({
        id: participant.identity,
        nickname: participantName(participant),
        track: publication.track,
      })
    }
  }
  videos.value = rows
  await nextTick()
}

function attachAudio(track, participant) {
  const element = track.attach()
  element.autoplay = true
  element.setAttribute('data-livekit-audio', participant.identity)
  audioHost.value?.appendChild(element)
  remoteAudio.set(participant.identity, element)
  element.play?.().catch(() => {
    needsAudio.value = true
  })
}

function detachAudio(identity) {
  const element = remoteAudio.get(identity)
  if (element) {
    element.remove()
    remoteAudio.delete(identity)
  }
}

async function playAudio() {
  for (const element of remoteAudio.values()) await element.play?.().catch(() => {})
  needsAudio.value = false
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
      adaptiveStream: true,
      dynacast: true,
      videoCaptureDefaults: { resolution: VideoPresets.h360.resolution },
      audioCaptureDefaults: { echoCancellation: true, noiseSuppression: true },
    })
    room = client
    client.on(RoomEvent.ConnectionStateChanged, (state) => {
      connectionState.value = state
      if (state === ConnectionState.Disconnected && active.value) {
        error.value ||= '音视频连接已断开，请重新加入'
        stop()
      }
    })
    client.on(RoomEvent.ParticipantConnected, () => refreshParticipants())
    client.on(RoomEvent.ParticipantDisconnected, (participant) => {
      detachAudio(participant.identity)
      refreshParticipants()
    })
    client.on(RoomEvent.TrackSubscribed, (track, _publication, participant) => {
      if (track.kind === Track.Kind.Video) refreshParticipants()
      else if (track.kind === Track.Kind.Audio) attachAudio(track, participant)
      else if (track.kind === Track.Kind.Stream) {
        for (const child of track.stream?.getTracks?.() || []) {
          if (child.kind === 'video') refreshParticipants()
        }
      }
    })
    client.on(RoomEvent.TrackUnsubscribed, (track, _publication, participant) => {
      if (track.kind === Track.Kind.Audio) detachAudio(participant.identity)
      refreshParticipants()
    })
    client.on(RoomEvent.LocalTrackPublished, async () => {
      await nextTick()
      bindSelf(selfVideo.value)
      refreshParticipants()
    })
    client.on(RoomEvent.LocalTrackUnpublished, async () => {
      await nextTick()
      bindSelf(selfVideo.value)
      refreshParticipants()
    })
    client.on(RoomEvent.ActiveSpeakersChanged, () => {})
    client.on(RoomEvent.MediaDevicesError, (event) => {
      error.value = event?.message || '无法访问摄像头或麦克风，请检查浏览器权限'
    })
    await client.connect(grant.url, grant.token, { autoSubscribe: true })
    if (!alive || seq !== generation) {
      await client.disconnect()
      return
    }
    await nextTick()
    if (selfVideo.value) bindSelf(selfVideo.value)
    try {
      await client.localParticipant.setMicrophoneEnabled(true)
      muted.value = false
    } catch {
      muted.value = true
      error.value = '麦克风未开启，可在浏览器允许权限后重新连接'
    }
    if (withCamera) {
      try {
        await client.localParticipant.setCameraEnabled(true)
        cameraOff.value = false
      } catch {
        error.value ||= '摄像头未开启，可仅用麦克风继续'
      }
    }
    cameraOff.value = !client.localParticipant.getTrackPublication(Track.Source.Camera)?.track
    active.value = true
    connecting.value = false
    connectionState.value = client.state
    await nextTick()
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
  connecting.value = false
}

async function toggleAudio() {
  if (!room) return
  try {
    const next = muted.value
    await room.localParticipant.setMicrophoneEnabled(next)
    muted.value = !next
  } catch {
    error.value = '麦克风切换失败，请检查浏览器权限'
  }
}

async function toggleVideo() {
  if (!room) return
  try {
    await room.localParticipant.setCameraEnabled(cameraOff.value)
    cameraOff.value = !cameraOff.value
    await nextTick()
    bindSelf(selfVideo.value)
    refreshParticipants()
  } catch {
    error.value = '摄像头切换失败，请检查浏览器权限'
  }
}

function stop() {
  if (stopping) return
  stopping = true
  generation += 1
  for (const row of videos.value) clearRemote(row)
  videos.value = []
  for (const identity of [...remoteAudio.keys()]) detachAudio(identity)
  const current = room
  room = null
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
    <div v-show="active || connecting" class="media-grid">
      <figure class="self-video">
        <video ref="selfVideo" autoplay muted playsinline aria-label="我的画面"></video>
        <span v-if="cameraOff" class="camera-placeholder">摄像头已关闭</span>
        <figcaption>我{{ muted ? ' · 已静音' : '' }}</figcaption>
      </figure>
      <figure v-for="user in videos" :key="user.id">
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
    <div class="media-actions">
      <template v-if="!active">
        <button class="btn btn-primary" :disabled="connecting" @click="connect(true)">
          {{ connecting ? '正在连接…' : '开启摄像头共学' }}
        </button>
        <button class="btn btn-outline" :disabled="connecting" @click="connect(false)">
          仅开麦
        </button>
      </template>
      <template v-else>
        <button class="btn btn-outline" @click="toggleAudio">
          {{ muted ? '取消静音' : '静音' }}
        </button>
        <button class="btn btn-outline" @click="toggleVideo">
          {{ cameraOff ? '打开画面' : '关闭画面' }}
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
