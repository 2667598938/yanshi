<script setup>
import { ref, computed, onMounted, onBeforeUnmount, nextTick, defineAsyncComponent } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Lock,
  Users,
  Send,
  Trash2,
  Flag,
  Trophy,
  Flame,
  ArrowLeft,
  Copy,
  LogIn,
  Settings,
  UserMinus,
  Check,
  X,
  RefreshCw,
  ArrowDown,
} from 'lucide-vue-next'
import { useTimerStore } from '../stores/timer'
import { useAuthStore } from '../stores/auth'
import { useSchoolsStore } from '../stores/schools'
import { roomApi, publicApi } from '../api'
import { ROOM_SHARING_NOTICE } from '../utils/roomSharing'
import BlobImage from '../components/BlobImage.vue'
import RoomMedia from '../components/RoomMedia.vue'
const RoomSfuMedia = defineAsyncComponent(() => import('../components/RoomSfuMedia.vue'))
import { useToast } from '../composables/useToast'
import { askConfirm } from '../composables/useConfirm'
import { useClipboard } from '../composables/useClipboard'
import CopyFallback from '../components/CopyFallback.vue'
import { useSubjectsStore } from '../stores/subjects'
import { useLearningSettingsStore } from '../stores/learningSettings'
import { fmtClock } from '../utils/date'
import { useStudyRoomStore } from '../stores/studyRoom'
import { FIGURES, FIGURE_MAP } from '../data/figures'

const timer = useTimerStore()
const auth = useAuthStore()
const studyRoom = useStudyRoomStore()
const subjects = useSubjectsStore(),
  learningSettings = useLearningSettingsStore()
const features = ref([])
const focusSubjectId = ref(''),
  focusStarting = ref(false)
const focusSubject = computed(
  () => focusSubjectId.value || timer.current?.subjectId || subjects.active?.[0]?.id || '',
)
async function startRoomFocus() {
  if (focusStarting.value) return
  studyRoom.enter(room.value, auth.user?.id)
  if (timer.current) return
  if (!focusSubject.value) return toast('请先添加学习科目')
  if (timer.rest) return toast('本轮正在休息，休息结束后再开始')
  focusStarting.value = true
  try {
    const started = await timer.start({
      subjectId: focusSubject.value,
      mode: 'timer',
      plannedMin: learningSettings.value.focusMin || 25,
    })
    if (!started) toast(timer.startError || '暂时无法开始，请稍后重试')
  } catch (error) {
    toast(error.message || '暂时无法开始')
  } finally {
    focusStarting.value = false
  }
}
function pauseRoomFocus() {
  try {
    timer.isPaused ? timer.resume() : timer.pause()
  } catch (error) {
    toast(error.message)
  }
}
async function finishRoomFocus() {
  try {
    const saved = await timer.finish(false)
    if (!saved) return
    activePanel.value = 'ranking'
    const { syncNow } = await import('../sync/engine')
    await syncNow().catch(() => {})
    await fetchRoom()
    toast('本次专注已保存')
  } catch (error) {
    toast(error.message || '记录未保存，请重试')
  }
}
let presenceInitialized = false
const schools = useSchoolsStore()
const { toast } = useToast()
const { copy: copyToClipboard, manualCopy } = useClipboard(toast)
const route = useRoute()
const router = useRouter()
const roomId = computed(() => (route.params.id ? Number(route.params.id) : null))

let alive = true
const room = ref(null)
const joined = ref(true)
const joining = ref(false)
const leaving = ref(false)
const members = ref([])
const ranking = ref({ today: [], week: [], all: [] })
const messages = ref([])
const rankTab = ref('today')
const loading = ref(false)
const loadError = ref('')
const msgInput = ref('')
const msgListEl = ref(null)
const msgSending = ref(false)
const pendingMsgs = ref([])
const messageReceipts = new Map()
const pendingDeletes = ref(new Set())
const removedMessageIds = ref(new Set())
const unread = ref(0)
const atMsgBottom = ref(true)
const displayMessages = computed(() => [
  ...messages.value.filter(
    (m) => !pendingDeletes.value.has(m.id) && !removedMessageIds.value.has(m.id),
  ),
  ...pendingMsgs.value,
])
const showGoal = ref(false)
const goalDraft = ref({ target_school: '', target_score: '', words: '' })
const showManage = ref(false)
const manageForm = ref({ name: '', intro: '', visibility: 'public' })
const manageSaving = ref(false)
const dissolving = ref(false)
const isOwner = computed(() => room.value?.my_role === 'owner')
const preview = ref(null)
const joinCode = ref('')
const applyDraft = ref('')
const applying = ref(false)
const applies = ref([])
const applyBusyId = ref(0)
const joinRequired = computed(() => !!preview.value?.join_required)
const myApply = computed(() => preview.value?.apply || null)

function schoolLogo(key) {
  return schools.logoFor(key)
}
function schoolName(key) {
  return schools.shortFor(key) || '未填写'
}
function fmtSec(sec) {
  const m = Math.round((sec || 0) / 60)
  if (m >= 60) return `${(m / 60).toFixed(1)}h`
  return `${m}m`
}
function fmtTime(iso) {
  try {
    const d = new Date(iso)
    return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
  } catch {
    return ''
  }
}

function presenceText(m) {
  const p = m.presence || {}
  if (p.status === 'private') return { label: '隐私中', color: 'var(--ub-faint)' }
  if (p.status === 'unshared') return { label: '未确认本房间共享', color: 'var(--ub-faint)' }
  if (p.status === 'offline') return { label: '离线', color: 'var(--ub-border-strong)' }
  if (m.online !== true) return { label: '待确认', color: 'var(--ub-faint)' }
  if (p.status === 'resting') return { label: '休息中', color: 'var(--ub-link)' }
  if (p.status === 'away') return { label: '暂离 · 后台', color: 'var(--ub-faint)' }
  if (p.status === 'idle') return { label: '空闲', color: 'var(--ub-warning)' }
  if (p.status === 'focusing') {
    return {
      label: `专注中 · ${p.subject_name || '学习'}${p.focus_sec ? ' ' + fmtSec(p.focus_sec) : ''}`,
      color: 'var(--ub-success)',
    }
  }
  if (p.status === 'online') return { label: '在线', color: 'var(--ub-blue)' }
  return { label: '待确认', color: 'var(--ub-faint)' }
}

const showAllMembers = ref(false)
const activePanel = ref('messages')
// 席位按成员加入顺序展示：后端 members 已按加入顺序返回，seat 为 1 起的席号；
// 在线状态只作徽标显示，不参与排序（在线的人不再顶到前面）。
const orderedMembers = computed(() => [...members.value])
// Keep the first screen compact; the full member list remains available on demand.
const seats = computed(() => {
  const filled = (
    showAllMembers.value ? orderedMembers.value : orderedMembers.value.slice(0, 6)
  ).map((m, i) => ({ ...m, empty: false, seat: m.seat ?? i + 1 }))
  const empties =
    room.value?.capacity > 0 ? Math.max(0, room.value.capacity - members.value.length) : 1
  return [...filled, ...Array.from({ length: Math.min(empties, 1) }, () => ({ empty: true }))]
})

const todayTotal = computed(() => members.value.reduce((a, m) => a + (m.today_sec || 0), 0))
const onlineCount = computed(() => room.value?.online_count || 0)
const isFull = computed(
  () =>
    room.value?.capacity > 0 &&
    Math.max(room.value?.member_count || 0, members.value.length) >= room.value.capacity,
)

const rankList = computed(() => {
  const ids = ranking.value[rankTab.value] || []
  const byId = Object.fromEntries(members.value.map((m) => [m.user_id, m]))
  return ids.map((x) => ({ ...x, member: byId[x.user_id] }))
})
const rankEmptyText = computed(
  () =>
    ({
      today: '今天还没有人专注，先坐下的同学加油',
      week: '本周还没有专注记录',
      all: '还没有累计专注记录',
    })[rankTab.value] || '还没有专注记录',
)

// 留言增量合并：只有停留在底部才自动跟随，向上翻看时不抢滚动，改为计数提示
async function applyMessages(list, sourceRoomId) {
  const snapshotIds = new Set(list.map((message) => message.id))
  const receipts = []
  for (const [id, receipt] of messageReceipts) {
    if (receipt.roomId !== sourceRoomId || snapshotIds.has(id)) {
      messageReceipts.delete(id)
    } else {
      receipts.push(receipt.message)
    }
  }
  list = [...list, ...receipts].filter((message) => !removedMessageIds.value.has(message.id))
  const el = msgListEl.value
  const stick = !el || el.scrollHeight - el.scrollTop - el.clientHeight < 32
  const known = new Set(messages.value.map((x) => x.id))
  const added = list.filter((x) => !known.has(x.id)).length
  messages.value = list
  await nextTick()
  if (!msgListEl.value) return
  if (stick) {
    msgListEl.value.scrollTop = msgListEl.value.scrollHeight
    unread.value = 0
  } else if (added > 0) {
    unread.value += added
  }
}

async function pullRoom() {
  const destination = roomId.value
  const data = await roomApi.get(destination)
  if (!alive || roomId.value !== destination) return
  room.value = data.room
  if (route.name === 'room' && data.joined !== false) router.replace(`/rooms/${data.room.id}`)
  joined.value = data.joined !== false
  if (joined.value && studyRoom.room?.id !== data.room.id) {
    studyRoom.enter(data.room, auth.user?.id)
    presenceInitialized = true
  }
  preview.value = null
  loadError.value = ''
  members.value = data.members || []
  ranking.value = data.ranking || { today: [], week: [], all: [] }
  if (!joined.value) messageReceipts.clear()
  await applyMessages(data.messages || [], data.room.id)
}

// 轮询与手动刷新共用一次请求：请求期间再触发会标记后补拉一次，不会并发打接口
let fetching = null
let again = false
function fetchRoom() {
  if (!alive) return Promise.resolve()
  // 私密房间未加入：轮询预览，房主通过后自动切换到正式房间状态
  if (!joined.value && preview.value) return loadPreview()
  if (fetching) {
    again = true
    return fetching
  }
  fetching = (async () => {
    try {
      do {
        again = false
        try {
          await pullRoom()
        } catch (e) {
          if (!alive) return
          if (e.status === 403) return loadPreview()
          if (e.status === 404) {
            if (studyRoom.room?.id === roomId.value) studyRoom.leave()
            toast(e.message)
            router.replace('/rooms')
            return
          }
          loadError.value = e.message || '加载失败，请检查网络后重试'
          break
        }
      } while (again && alive)
    } finally {
      fetching = null
    }
  })()
  return fetching
}

async function loadPreview() {
  try {
    const data = await roomApi.preview(roomId.value)
    if (!alive) return
    if (data.joined) {
      preview.value = null
      joined.value = true
      return fetchRoom()
    }
    room.value = data.room
    if (route.name === 'room' && data.joined !== false) router.replace(`/rooms/${data.room.id}`)
    joined.value = false
    preview.value = data
    members.value = []
    ranking.value = { today: [], week: [], all: [] }
    messages.value = []
    messageReceipts.clear()
  } catch (e) {
    if (!alive) return
    toast(e.message)
    router.replace('/rooms')
  }
}

function startBeating() {
  if (!alive) return
  studyRoom.enter(room.value, auth.user?.id)
  beat()
}

async function join() {
  if (joining.value || !(await askConfirm(ROOM_SHARING_NOTICE))) return
  joining.value = true
  try {
    await roomApi.join(roomId.value, joinCode.value.trim(), true)
    toast('已加入自习室')
    applyDraft.value = ''
    preview.value = null
    await fetchRoom()
    startBeating()
  } catch (e) {
    toast(e.message)
  } finally {
    joining.value = false
  }
}

async function applyJoin() {
  if (applying.value || (myApply.value?.status === 'pending' && myApply.value?.accept_sharing))
    return
  if (!(await askConfirm(ROOM_SHARING_NOTICE))) return
  applying.value = true
  try {
    await roomApi.apply(roomId.value, applyDraft.value.trim(), true)
    toast('申请已提交，等待房主审批')
    await loadPreview()
  } catch (e) {
    toast(e.message)
  } finally {
    applying.value = false
  }
}

async function confirmRoomSharing() {
  if (joining.value || !(await askConfirm(ROOM_SHARING_NOTICE))) return
  joining.value = true
  try {
    await roomApi.confirmSharing(roomId.value)
    await fetchRoom()
    toast('本房间共享已开启')
  } catch (e) {
    toast(e.message)
  } finally {
    joining.value = false
  }
}

async function loadApplies() {
  applies.value = []
  if (!isOwner.value) return
  try {
    const data = await roomApi.applies(roomId.value)
    applies.value = data.items || []
  } catch {
    applies.value = []
  }
}

async function reviewApply(row, approve) {
  if (applyBusyId.value) return
  applyBusyId.value = row.id
  try {
    await roomApi.reviewApply(roomId.value, row.id, approve)
    toast(approve ? `已通过，${row.nickname} 已加入` : '已驳回该申请')
    applies.value = applies.value.filter((x) => x.id !== row.id)
    if (approve) await fetchRoom()
  } catch (e) {
    toast(e.message)
  } finally {
    applyBusyId.value = 0
  }
}

async function copyCode() {
  await copyToClipboard(room.value?.code, '房间码已复制，发给研友')
}
async function copyInvite() {
  const url = new URL(`/rooms/${room.value.id}`, location.origin)
  await copyToClipboard(url.href, '申请链接已复制，确认共享并经房主审批后加入')
}
async function leaveRoom() {
  if (leaving.value) return
  const destination = roomId.value
  leaving.value = true
  try {
    if (!(await askConfirm('退出这个自习室？')) || !alive || roomId.value !== destination) return
    await roomApi.leave(destination)
    if (studyRoom.room?.id === destination) studyRoom.leave()
    if (!alive || roomId.value !== destination) return
    joined.value = false
    toast('已退出自习室')
    router.replace('/rooms')
  } catch (error) {
    if (alive && roomId.value === destination) toast(error.message)
  } finally {
    leaving.value = false
  }
}

async function beat() {
  window.dispatchEvent(new Event('yanshi:presence'))
}

function onMsgScroll() {
  const el = msgListEl.value
  if (!el) return
  atMsgBottom.value = el.scrollHeight - el.scrollTop - el.clientHeight < 32
  if (atMsgBottom.value) unread.value = 0
}

async function scrollMsgsBottom() {
  await nextTick()
  if (msgListEl.value) msgListEl.value.scrollTop = msgListEl.value.scrollHeight
  atMsgBottom.value = true
  unread.value = 0
}

// 乐观发送：先出现在列表里，失败回滚并还原输入内容
async function sendMessage() {
  const content = msgInput.value.trim()
  if (!content || msgSending.value) return
  const destination = roomId.value
  const tmp = {
    tmpId: `tmp-${Date.now()}`,
    content,
    nickname: auth.user?.nickname || '我',
    created_at: new Date().toISOString(),
    mine: true,
    pending: true,
  }
  msgInput.value = ''
  pendingMsgs.value.push(tmp)
  msgSending.value = true
  await scrollMsgsBottom()
  let saved
  try {
    saved = await roomApi.postMessage(content, destination)
  } catch (e) {
    pendingMsgs.value = pendingMsgs.value.filter((x) => x.tmpId !== tmp.tmpId)
    if (!msgInput.value) msgInput.value = content
    toast(e.message)
    return
  } finally {
    msgSending.value = false
  }
  pendingMsgs.value = pendingMsgs.value.filter((x) => x.tmpId !== tmp.tmpId)
  if (!alive || roomId.value !== destination) return
  if (saved?.id && !messages.value.some((message) => message.id === saved.id)) {
    messageReceipts.set(saved.id, { roomId: room.value?.id ?? destination, message: saved })
    messages.value.push(saved)
  }
  await fetchRoom()
}

// 删除也是先移除再回滚，避免等接口转圈
async function removeMessage(id) {
  if (pendingDeletes.value.has(id)) return
  pendingDeletes.value.add(id)
  try {
    await roomApi.deleteMessage(id, roomId.value)
    removedMessageIds.value.add(id)
    messageReceipts.delete(id)
    messages.value = messages.value.filter((m) => m.id !== id)
  } catch (e) {
    toast(e.message)
  } finally {
    pendingDeletes.value.delete(id)
  }
}

function openGoal() {
  const me = members.value.find((m) => m.user_id === auth.user?.id)
  const raw = me?.goal?.target_school || auth.user?.target_school || ''
  goalDraft.value = {
    target_school: schools.nameFor(raw),
    target_score: me?.goal?.target_score || '',
    words: me?.goal?.words || '',
  }
  showGoal.value = true
  schools.load().then(() => {
    if (showGoal.value && goalDraft.value.target_school === (raw || '')) {
      goalDraft.value.target_school = schools.nameFor(raw)
    }
  })
}

async function saveGoal() {
  try {
    await roomApi.putGoal(
      {
        target_school: String(goalDraft.value.target_school || '').trim(),
        target_score: String(goalDraft.value.target_score || '').trim(),
        words: String(goalDraft.value.words || '').trim(),
      },
      roomId.value,
    )
    showGoal.value = false
    toast('目标已更新')
    await fetchRoom()
  } catch (e) {
    toast(e.message)
  }
}

function openManage() {
  manageForm.value = {
    name: room.value?.name || '',
    intro: room.value?.intro || '',
    visibility: room.value?.visibility || 'public',
    room_type: room.value?.room_type || 'text_room',
    capacity: room.value?.capacity ?? 50,
    media_mode: room.value?.media_mode === 'sfu' ? 'sfu' : 'mesh',
  }
  loadApplies()
  showManage.value = true
}

function changeManageType() {
  manageForm.value.capacity =
    manageForm.value.room_type === 'av_room' ? (manageForm.value.media_mode === 'sfu' ? 25 : 6) : 50
  if (manageForm.value.room_type === 'av_room' && !manageForm.value.media_mode) {
    manageForm.value.media_mode = 'mesh'
  }
}

function changeMediaMode() {
  if (manageForm.value.room_type === 'av_room') {
    manageForm.value.capacity = manageForm.value.media_mode === 'sfu' ? 25 : 6
  }
}

async function saveManage() {
  if (manageSaving.value) return
  if (manageForm.value.name.trim().length < 2) return toast('房间名至少 2 个字')
  manageSaving.value = true
  try {
    const body = {
      name: manageForm.value.name.trim(),
      intro: manageForm.value.intro.trim(),
      visibility: manageForm.value.visibility,
    }
    if (manageForm.value.room_type !== room.value.room_type) {
      body.room_type = manageForm.value.room_type
      body.capacity = manageForm.value.capacity
      if (body.room_type === 'av_room') body.media_mode = manageForm.value.media_mode || 'mesh'
    } else if (
      manageForm.value.room_type === 'av_room' &&
      manageForm.value.media_mode !== (room.value.media_mode || 'mesh')
    ) {
      body.media_mode = manageForm.value.media_mode
      body.capacity = manageForm.value.media_mode === 'sfu' ? 25 : 6
    } else if (
      manageForm.value.room_type === 'text_room' &&
      manageForm.value.capacity !== room.value.capacity
    ) {
      body.capacity = manageForm.value.capacity
    }
    const updated = await roomApi.update(roomId.value, body)
    if (!alive) return
    room.value = { ...room.value, ...updated }
    showManage.value = false
    toast('房间信息已更新')
    await fetchRoom()
  } catch (e) {
    toast(e.message)
  } finally {
    manageSaving.value = false
  }
}

async function changeCode() {
  if (!(await askConfirm('更换房间码？旧码会立即失效。'))) return
  try {
    const next = await roomApi.newCode(roomId.value)
    room.value = { ...room.value, ...next }
    toast(`新房间码：${next.code}`)
  } catch (e) {
    toast(e.message)
  }
}

async function dissolve() {
  if (dissolving.value || !isOwner.value) return
  const target = room.value
  const routeRoomId = roomId.value
  const isCurrentRoom = () => alive && roomId.value === routeRoomId && room.value?.id === target.id
  dissolving.value = true
  try {
    const confirmed = await askConfirm(
      `解散「${target.name}」后成员会被移出，且不可恢复，确定解散？`,
    )
    if (!confirmed || !isCurrentRoom() || !isOwner.value) return
    await roomApi.dissolve(target.id)
    if (studyRoom.room?.id === target.id) studyRoom.leave()
    if (!isCurrentRoom()) return
    toast('自习室已解散')
    await router.replace('/rooms')
  } catch (e) {
    if (isCurrentRoom()) toast(e.message)
  } finally {
    dissolving.value = false
  }
}

async function kick(member) {
  if (!(await askConfirm(`将「${member.nickname}」移出自习室？`))) return
  try {
    await roomApi.kick(roomId.value, member.user_id)
    toast('已移出')
    await fetchRoom()
  } catch (e) {
    toast(e.message)
  }
}

let pollTimer = null
async function retryLoad() {
  if (loading.value) return
  loading.value = true
  loadError.value = ''
  try {
    await fetchRoom()
  } finally {
    if (alive) loading.value = false
  }
}

onMounted(async () => {
  publicApi?.config?.()
    .then((config) => {
      features.value = config.features || []
    })
    .catch(() => {})
  loading.value = true
  await fetchRoom()
  if (!alive) return
  loading.value = false
  if (joined.value) startBeating()
  pollTimer = setInterval(fetchRoom, 5000)
  document.addEventListener('visibilitychange', onVisibility)
  window.addEventListener('beforeunload', onLeave)
})

function onVisibility() {
  if (!joined.value) return
  beat(document.visibilityState === 'visible' ? undefined : 'offline')
  // 回到前台立刻补一次，避免手机上放很久后看到过期状态
  if (document.visibilityState === 'visible' && alive) fetchRoom()
}
function onLeave() {
  /* App级pagehide按设备上报 */
}
onBeforeUnmount(() => {
  alive = false
  clearInterval(pollTimer)
  document.removeEventListener('visibilitychange', onVisibility)
  window.removeEventListener('beforeunload', onLeave)
  // 在其他页面保持在线，由App级心跳接管；仅关闭/后台才上报离线。
})
</script>

<template>
  <div class="b-root">
    <CopyFallback v-model="manualCopy" />
    <div class="b-nav">
      <button class="ub-icon-btn" @click="router.push('/rooms')"><ArrowLeft :size="20" /></button>
      <div>
        <div class="b-nav-title">{{ room?.name || '一起学' }}</div>
        <div class="b-nav-sub">大雪深埋，与同道并肩</div>
      </div>
      <button v-if="joined" class="ub-icon-btn b-gear" aria-label="房间设置" @click="openManage">
        <Settings :size="15" />
      </button>
      <button class="ub-btn ub-btn--secondary ub-btn--sm b-switch-btn" @click="router.push('/rooms')">换房间</button>
    </div>

    <div class="ub-page ub-page--narrow b-page room-layout">
      <!-- 首次进入：骨架屏，避免白屏等待 -->
      <div v-if="loading && !room" class="ub-skeleton b-page-skeleton" role="status">
        <span class="sr-only">正在进入自习室，请稍候…</span>
        <div class="sk-head">
          <i class="sk-ic"></i>
          <div class="sk-lines"><i></i><i class="w60"></i></div>
        </div>
        <div class="sk-seats"><i></i><i></i></div>
        <div class="sk-block"><i></i><i></i><i class="w40"></i></div>
        <div class="sk-block"><i></i><i></i><i class="w60"></i></div>
      </div>

      <!-- 首次加载失败 -->
      <div v-else-if="loadError && !room" class="ub-card b-load-error">
        <div class="le-title">没能进入这个自习室</div>
        <div class="le-sub">{{ loadError }}</div>
        <button class="ub-btn ub-btn--primary ub-btn--sm" :disabled="loading" @click="retryLoad">
          <RefreshCw :size="14" />{{ loading ? '重试中…' : '重新加载' }}
        </button>
      </div>
      <template v-else>
        <div v-if="loadError" class="ub-alert ub-alert--warning b-sync-bar">
          <span>同步失败：{{ loadError }}</span>
          <button class="ub-btn ub-btn--ghost ub-btn--sm" @click="retryLoad">重试</button>
        </div>
        <!-- 房间头卡 -->
        <div class="ub-card ub-card--lg b-room-head">
          <div class="room-top">
            <div class="room-icon"><Users :size="22" /></div>
            <div class="room-meta">
              <div class="room-private">
                <Lock v-if="room?.visibility === 'private'" :size="11" :stroke-width="2.5" />
                {{
                  room?.visibility === 'private'
                    ? '私密 · 凭房间码加入'
                    : '公开预览 · 邀请或审批加入'
                }}
                ·
                {{
                  room?.room_type === 'av_room' ? '音视频共学 · 最多6人' : '文字共学 · 状态与留言'
                }}
                · {{ room?.capacity > 0 ? room.capacity + '人上限' : '不限人数' }}
              </div>
            </div>
          </div>
          <div class="room-stat">
            <div>
              <div class="rs-num ub-num">{{ onlineCount }}</div>
              <div class="rs-label">在线（含暂离）</div>
            </div>
            <div class="rs-line"></div>
            <div>
              <div class="rs-num ub-num">{{ fmtSec(todayTotal) }}</div>
              <div class="rs-label">今日共学</div>
            </div>
          </div>
        </div>

        <div v-if="joined && room?.sharing_confirmed === false" class="ub-card ub-alert ub-alert--warning b-sharing-consent">
          <strong>旧房间需要重新确认共享</strong>
          <p>
            当前未向本房间开放你的学习数据。确认后，任务、错题、番茄记录、热力图、学习时长与状态对本房间已确认的成员可见；隐私模式仍可一键隐藏。
          </p>
          <button class="ub-btn ub-btn--primary" :disabled="joining" @click="confirmRoomSharing">
            了解并开启本房间共享
          </button>
        </div>
        <section v-if="joined" class="ub-card b-co-study" aria-label="房间专注">
          <div class="room-focus-heading">
            <strong>{{
              timer.current
                ? timer.isPaused
                  ? '专注已暂停'
                  : '正在一起专注'
                : '坐下，和研友一起开始'
            }}</strong><span v-if="timer.current" class="ub-num">{{
              fmtClock(timer.isStopwatch ? timer.elapsedSec : timer.remainingSec)
            }}</span>
          </div>
          <p>加入即同步状态，专注科目与时长会被同房间的研友看到。</p>
          <div v-if="!timer.current" class="room-focus-start">
            <select class="ub-select" v-model="focusSubjectId" aria-label="本次专注科目">
              <option value="">{{ subjects.active?.[0]?.name || '选择学习科目' }}</option>
              <option
                v-for="subject in subjects.active || []"
                :key="subject.id"
                :value="subject.id"
              >
                {{ subject.name }}
              </option></select
            ><button class="ub-btn ub-btn--primary" :disabled="focusStarting" @click="startRoomFocus">
              {{ focusStarting ? '正在开始…' : timer.rest ? '休息中' : '开始一次专注' }}
            </button>
          </div>
          <div v-else class="room-focus-start">
            <button class="ub-btn ub-btn--secondary" @click="pauseRoomFocus">
              {{ timer.isPaused ? '继续专注' : '暂停' }}</button><button
              class="ub-btn ub-btn--primary"
              :disabled="timer.persisting"
              @click="finishRoomFocus"
            >
              结束并看排名
            </button>
          </div>
        </section>

        <!-- 未加入 -->
        <div v-if="!joined" class="ub-alert ub-alert--warning b-full-banner">
          <component :is="joinRequired ? Lock : Users" :size="18" />
          <div v-if="isFull">
            <div class="fb-title">
              自习室已满（{{ room?.member_count || members.length }} / {{ room?.capacity || 50 }}）
            </div>
            <div class="fb-sub">暂时没有座位，可以换一个自习室，或等成员退出后再加入。</div>
          </div>
          <div v-else-if="joinRequired">
            <div class="fb-title">
              {{
                room?.visibility === 'private'
                  ? '私密自习室 · 凭房间码加入'
                  : '公开自习室 · 凭邀请或审批加入'
              }}
            </div>
            <p v-if="room?.legacy_member" class="ub-field-hint">
              旧成员资格不自动开放学习共享，请联系房主获取新的房间码，或重新提交申请。
            </p>
            <div class="fb-sub">
              <template
                v-if="
                  room?.visibility === 'public' &&
                  myApply?.status === 'pending' &&
                  myApply?.accept_sharing
                "
                >申请已提交，等待房主审批，通过后自动进入。</template
              >
              <template v-else-if="myApply?.status === 'rejected'"
                >上次申请未通过，可以补充说明后再次申请。</template
              >
              <template v-else>{{
                room?.visibility === 'private'
                  ? '请向房主获取房间码，确认共享后加入。'
                  : '有房间码可直接加入；也可提交申请，由房主审核。'
              }}</template>
            </div>
          </div>
          <div v-else>
            <div class="fb-title">你还未加入这个自习室</div>
            <div class="fb-sub">加入后即可同步在线状态、留言和目标墙。</div>
          </div>
          <button v-if="!isFull && !joinRequired" class="ub-btn ub-btn--primary ub-btn--sm b-join-btn" @click="join">
            <LogIn :size="14" />加入
          </button>
        </div>

        <!-- 私密房：房间码直入 / 申请加入 -->
        <div v-if="!joined && joinRequired" class="ub-card b-apply-card">
          <div class="ac-title"><Lock :size="14" /> 凭房间码直接加入</div>
          <div class="ac-code-row">
            <input class="ub-input"
              v-model="joinCode"
              maxlength="32"
              placeholder="输入 6 位房间码"
              @keyup.enter="join"
            />
            <button class="ub-btn ub-btn--primary b-cc-btn" :disabled="joining" @click="join">
              {{ joining ? '加入中…' : '确认共享并加入' }}
            </button>
          </div>
          <div class="ac-divider"></div>
          <div v-if="room?.visibility === 'public'" class="ac-title">申请加入公开房间</div>
          <p class="ub-field-hint">
            加入后与本房间已确认的成员默认互看历史学习数据；隐私模式可一键隐藏。账号密码、AI
            密钥和聊天、个人备注不共享。
          </p>
          <template
            v-if="
              room?.visibility === 'public' &&
              myApply?.status === 'pending' &&
              myApply?.accept_sharing
            "
          >
            <div class="ac-pending">
              <span class="ac-dot"></span>
              申请已提交（{{ fmtTime(myApply.created_at) }}），等待房主审批
            </div>
            <div v-if="myApply.message" class="ac-quote">「{{ myApply.message }}」</div>
          </template>
          <template v-else-if="room?.visibility === 'public'">
            <textarea class="ub-textarea"
              v-model="applyDraft"
              maxlength="200"
              rows="2"
              placeholder="简单说明来意，方便房主判断（选填）"
            ></textarea>
            <div v-if="myApply?.status === 'rejected'" class="ac-reject">
              上次申请未通过，可补充说明后再次申请。
            </div>
            <button class="ub-btn ub-btn--primary ub-btn--block b-mt8" :disabled="applying" @click="applyJoin">
              {{ applying ? '提交中…' : '提交入房申请' }}
            </button>
          </template>
        </div>

        <!-- 座位 -->
        <div v-if="joined || !joinRequired" class="seat-grid">
          <div
            v-for="(seat, i) in seats"
            :key="i"
            class="ub-card b-seat-card"
            :class="{
              me: !seat.empty && seat.user_id === auth.user?.id,
              empty: seat.empty,
              filled: !seat.empty && seat.user_id !== auth.user?.id,
            }"
          >
            <template v-if="!seat.empty">
              <div class="seat-identity">
                <BlobImage
                  class="seat-avatar"
                  :src="seat.avatar_key"
                  :fallback="schoolLogo(seat.target_school)"
                  :alt="seat.nickname"
                />
                <span
                  class="seat-figure"
                  :style="{ background: (FIGURE_MAP[seat.figure_id] || FIGURES[0]).bg }"
                  :title="(FIGURE_MAP[seat.figure_id] || FIGURES[0]).name"
                  >{{ (FIGURE_MAP[seat.figure_id] || FIGURES[0]).emoji }}</span
                >
              </div>
              <div class="seat-info">
                <div class="seat-name">
                  <span class="seat-no">{{ seat.seat || i + 1 }}号席</span>
                  {{ seat.nickname }}
                  <span v-if="seat.user_id === auth.user?.id" class="ub-tag ub-tag--blue">我</span>
                  <span v-if="seat.role === 'owner'" class="ub-tag ub-tag--warning">房主</span>
                </div>
                <div class="seat-school">
                  {{ schoolName(seat.target_school)
                  }}<span v-if="seat.streak"> · 连续{{ seat.streak }}天</span>
                </div>
                <div class="seat-state">
                  <span
                    class="state-dot"
                    :class="{ live: seat.online && seat.presence?.status === 'focusing' }"
                    :style="{ background: presenceText(seat).color }"
                  ></span>
                  {{ presenceText(seat).label }}
                </div>
              </div>
              <div v-if="seat.today_sec != null" class="seat-min ub-num">
                {{ fmtSec(seat.today_sec) }}
              </div>
            </template>
            <template v-else>
              <div class="seat-empty-ic"><Users :size="22" :stroke-width="1.8" /></div>
              <div class="seat-empty-txt">虚位以待</div>
              <div class="seat-empty-sub">邀请研友加入</div>
            </template>
          </div>
        </div>

        <button
          v-if="members.length > 6"
          class="ub-btn ub-btn--secondary ub-btn--block b-mt8"
          @click="showAllMembers = !showAllMembers"
        >
          {{ showAllMembers ? '收起成员列表' : `查看全部 ${members.length} 位成员` }}
        </button>
        <RoomMedia
          v-if="joined && room?.room_type === 'av_room' && room?.media_mode === 'mesh'"
          :key="room.id"
          :room-id="room.id"
        />
        <RoomSfuMedia
          v-else-if="joined && room?.room_type === 'av_room' && room?.media_mode === 'sfu'"
          :key="`sfu-${room.id}`"
          :room-id="room.id"
        />
        <nav v-if="joined" class="ub-segmented b-room-tabs" aria-label="房间动态">
          <button
            v-for="tab in [
              { id: 'messages', name: '留言打气' },
              { id: 'ranking', name: '专注排名' },
              { id: 'goals', name: '目标墙' },
            ]"
            :key="tab.id"
            :class="{ 'is-active': activePanel === tab.id }"
            @click="activePanel = tab.id"
          >
            {{ tab.name }}
          </button>
        </nav>
        <!-- 排行榜 -->
        <div v-if="(joined || !joinRequired) && activePanel === 'ranking'" class="ub-card b-rank-card">
          <div class="rank-head">
            <span class="rank-title"><Trophy :size="16" />专注排行榜</span>
            <div class="ub-segmented b-rank-tabs">
              <button :class="{ 'is-active': rankTab === 'today' }" @click="rankTab = 'today'">今日</button>
              <button :class="{ 'is-active': rankTab === 'week' }" @click="rankTab = 'week'">本周</button>
              <button :class="{ 'is-active': rankTab === 'all' }" @click="rankTab = 'all'">累计</button>
            </div>
          </div>
          <div
            v-for="(item, i) in rankList"
            :key="item.user_id"
            class="rank-row"
            :class="{ me: item.user_id === auth.user?.id }"
          >
            <span class="rank-no" :class="{ top: i < 3 }">{{ i + 1 }}</span>
            <span class="rank-name">
              {{ item.member?.nickname || '成员' }}
              <em v-if="item.user_id === auth.user?.id" class="ub-tag ub-tag--blue">我</em>
            </span>
            <span class="rank-bar ub-progress"
              ><i class="ub-progress__bar"
                :style="{ width: Math.min(100, (item.sec / (rankList[0]?.sec || 1)) * 100) + '%' }"
              ></i
            ></span>
            <span class="rank-sec ub-num">{{ fmtSec(item.sec) }}</span>
          </div>
          <div v-if="!rankList.length" class="rank-empty">{{ rankEmptyText }}</div>
        </div>

        <!-- 目标墙 -->
        <div v-if="(joined || !joinRequired) && activePanel === 'goals'" class="ub-card b-goal-wall">
          <div class="wall-head">
            <span class="rank-title"><Flag :size="16" />目标墙</span>
            <button v-if="joined" class="ub-btn ub-btn--ghost ub-btn--sm b-link-btn" @click="openGoal">填写我的目标</button>
          </div>
          <div v-for="m in members" :key="m.user_id" class="goal-row">
            <BlobImage
              class="g-avatar"
              :src="m.avatar_key"
              :fallback="schoolLogo(m.target_school)"
            />
            <div class="g-meta">
              <div class="g-name">{{ m.nickname }}</div>
              <div class="g-target">
                <template v-if="m.goal">
                  {{ schoolName(m.goal.target_school || m.target_school) }}
                  <span v-if="m.goal.target_score" class="g-score"
                    >目标 {{ m.goal.target_score }} 分</span
                  >
                </template>
                <template v-else-if="m.presence?.status === 'private'">隐私中</template
                ><template v-else-if="m.presence?.status === 'unshared'">仅同组可见</template
                ><template v-else
                  >{{ schoolName(m.target_school)
                  }}<span class="g-score">暂未填写目标</span></template
                >
              </div>
              <div v-if="m.goal?.words" class="g-words">「{{ m.goal.words }}」</div>
            </div>
          </div>
          <div v-if="!members.length" class="rank-empty">成员加入后显示</div>
        </div>

        <!-- 留言板 -->
        <div v-if="joined && activePanel === 'messages'" class="ub-card b-msg-card">
          <div class="rank-title"><Flame :size="16" />互相打气留言板</div>
          <div class="msg-wrap">
            <div ref="msgListEl" class="msg-list" @scroll.passive="onMsgScroll">
              <div
                v-for="m in displayMessages"
                :key="m.id || m.tmpId"
                class="msg"
                :class="{ mine: m.mine, pending: m.pending }"
              >
                <div class="msg-bubble">
                  <div class="msg-meta">
                    <span>{{ m.nickname }}</span>
                    <i>{{ m.pending ? '发送中…' : fmtTime(m.created_at) }}</i>
                    <button
                      v-if="!m.pending && (m.mine || auth.isAdmin)"
                      class="ub-icon-btn b-msg-del"
                      title="删除这条留言"
                      @click="removeMessage(m.id)"
                    >
                      <Trash2 :size="13" />
                    </button>
                  </div>
                  <div class="msg-content">{{ m.content }}</div>
                </div>
              </div>
              <div v-if="!displayMessages.length" class="rank-empty">还没有留言，说句加油吧</div>
            </div>
            <button v-if="unread" class="msg-new" @click="scrollMsgsBottom">
              有 {{ unread }} 条新留言 <ArrowDown :size="13" />
            </button>
          </div>
          <div class="msg-input">
            <input class="ub-input"
              v-model="msgInput"
              maxlength="500"
              placeholder="给大家留句打气的话…"
              @keyup.enter="sendMessage"
            />
            <button
              class="ub-btn ub-btn--primary b-msg-send"
              :disabled="msgSending || !msgInput.trim()"
              title="发送留言"
              @click="sendMessage"
            >
              <Send :size="17" />
            </button>
          </div>
        </div>
      </template>
    </div>

    <!-- 房主管理 -->
    <div v-if="showManage" class="b-mask" @click.self="showManage = false">
      <div class="b-sheet room-manage-sheet">
        <div class="manage-content">
          <div class="b-sheet-title">{{ isOwner ? '房间管理' : '房间设置' }}</div>
          <p v-if="room?.code">房间码 {{ room.code }}</p>
          <button
            v-if="room?.code"
            class="ub-btn ub-btn--secondary ub-btn--block"
            aria-label="复制房间码"
            @click="copyCode"
          >
            复制房间码
          </button>
          <button class="ub-btn ub-btn--secondary ub-btn--block b-mt8" @click="copyInvite">复制房间入口</button>
          <button
            v-if="!isOwner"
            class="ub-btn ub-btn--danger-ghost ub-btn--block b-mt16"
            :disabled="leaving"
            @click="leaveRoom"
          >
            退出房间并停止同步
          </button>
          <div v-if="isOwner" class="am-box">
            <div class="am-head">
              入房申请
              <span v-if="applies.length" class="ub-badge">{{ applies.length }}</span>
            </div>
            <div v-if="!applies.length" class="am-empty">暂无待审申请</div>
            <div v-for="a in applies" :key="a.id" class="am-row">
              <div class="am-info">
                <div class="am-name">
                  {{ a.nickname }}<span class="am-time">{{ fmtTime(a.created_at) }}</span>
                </div>
                <div v-if="a.target_school" class="am-school">
                  目标 {{ schoolName(a.target_school) }}
                </div>
                <div v-if="a.message" class="am-msg">{{ a.message }}</div>
              </div>
              <button
                class="ub-btn ub-btn--primary ub-btn--sm"
                :disabled="applyBusyId === a.id"
                @click="reviewApply(a, true)"
              >
                通过
              </button>
              <button
                class="ub-btn ub-btn--secondary ub-btn--sm"
                :disabled="applyBusyId === a.id"
                @click="reviewApply(a, false)"
              >
                驳回
              </button>
            </div>
          </div>
          <template v-if="isOwner">
            <div class="manage-members">
              <h3>成员管理</h3>
              <div
                v-for="member in members.filter(
                  (row) => row.user_id !== auth.user?.id && row.role !== 'owner',
                )"
                :key="member.user_id"
              >
                <span>{{ member.nickname }}</span><button
                  class="ub-btn ub-btn--secondary"
                  @click="kick(member)"
                >
                  移出成员
                </button>
              </div>
            </div>
            <label class="ub-field b-sf"
              ><span>房间名</span>
              <input class="ub-input" v-model="manageForm.name" maxlength="20" />
            </label>
            <label class="ub-field b-sf"
              ><span>简介</span>
              <input class="ub-input" v-model="manageForm.intro" maxlength="200" />
            </label>
            <label class="ub-field b-sf"
              ><span>房间类型</span>
              <select class="ub-select"
                v-model="manageForm.room_type"
                aria-label="房间类型"
                :disabled="manageSaving"
                @change="changeManageType"
              >
                <option value="text_room">文字自习室</option>
                <option
                  value="av_room"
                  :disabled="!features.includes('av_room') && room?.room_type !== 'av_room'"
                >
                  音视频自习室{{ features.includes('av_room') ? '' : '（未开放）' }}
                </option>
              </select>
            </label>
            <label v-if="manageForm.room_type === 'av_room'" class="ub-field b-sf"
              ><span>音视频模式</span>
              <select class="ub-select"
                v-model="manageForm.media_mode"
                aria-label="音视频模式"
                :disabled="manageSaving"
                @change="changeMediaMode"
              >
                <option value="mesh">6 人 · Mesh（点对点）</option>
                <option value="sfu" :disabled="!room?.sfu_available && room?.media_mode !== 'sfu'">
                  25 人 · SFU（LiveKit{{ room?.sfu_available ? '' : '，未部署' }}）
                </option>
              </select>
            </label>
            <label v-if="manageForm.room_type === 'text_room'" class="ub-field b-sf"
              ><span>成员上限</span>
              <select class="ub-select"
                v-model.number="manageForm.capacity"
                aria-label="成员上限"
                :disabled="manageSaving"
              >
                <option
                  v-if="![20, 50, 100].includes(manageForm.capacity)"
                  :value="manageForm.capacity"
                  disabled
                >
                  {{ manageForm.capacity > 0 ? `当前 ${manageForm.capacity} 人` : '当前不限人数' }}
                </option>
                <option :value="20">20 人</option>
                <option :value="50">50 人</option>
                <option :value="100">100 人（VIP）</option>
              </select>
            </label>
            <p v-if="manageForm.room_type === 'av_room'" class="manage-type-hint">
              音视频自习室支持 6 人 Mesh 或 25 人 SFU（LiveKit）；需 VIP
              或房间授权。开启摄像头、麦克风仍由每位成员自行选择。
            </p>
            <p v-if="manageForm.room_type === 'text_room'" class="manage-type-hint">
              文字房 20 / 50 人免费；100 人为 VIP 高级功能。
            </p>
            <p v-if="manageForm.room_type !== room?.room_type" class="manage-type-hint">
              切换保留房间码、成员和留言。{{
                manageForm.room_type === 'text_room'
                  ? '切回文字房会关闭当前音视频连接。'
                  : `切换模式后容量为 ${manageForm.media_mode === 'sfu' ? 25 : 6} 人，超过容量时请先调整成员再保存。`
              }}
            </p>
            <label class="ub-field b-sf"
              ><span>可见性</span>
              <div class="ub-segmented b-vis-row">
                <button
                  :class="{ 'is-active': manageForm.visibility === 'public' }"
                  @click="manageForm.visibility = 'public'"
                >
                  公开
                </button>
                <button
                  :class="{ 'is-active': manageForm.visibility === 'private' }"
                  @click="manageForm.visibility = 'private'"
                >
                  私密（凭码）
                </button>
              </div>
            </label>
            <button class="ub-btn ub-btn--secondary ub-btn--block b-mt8" @click="changeCode">更换房间码</button>
            <button class="ub-btn ub-btn--danger-ghost ub-btn--block b-mt8" :disabled="dissolving" @click="dissolve">
              解散自习室
            </button>
          </template>
        </div>
        <div class="b-sheet-foot manage-footer">
          <button
            v-if="isOwner"
            class="ub-btn ub-btn--primary"
            :disabled="manageSaving"
            @click="saveManage"
          >
            {{ manageSaving ? '保存中…' : '保存' }}
          </button>
          <button class="ub-btn ub-btn--secondary" :disabled="manageSaving" @click="showManage = false">
            取消
          </button>
        </div>
      </div>
    </div>

    <!-- 目标弹层 -->
    <div v-if="showGoal" class="b-mask" @click.self="showGoal = false">
      <div class="b-sheet">
        <div class="b-sheet-title">我的目标</div>
        <label class="ub-field b-sf"
          ><span>目标院校</span>
          <select class="ub-select" v-model="goalDraft.target_school">
            <option value="">请选择</option>
            <option v-for="s in schools.choices" :key="s.key" :value="s.name">{{ s.name }}</option>
          </select>
        </label>
        <label class="ub-field b-sf"
          ><span>目标分数</span>
          <input class="ub-input"
            v-model="goalDraft.target_score"
            type="number"
            inputmode="numeric"
            placeholder="如 400"
          />
        </label>
        <label class="ub-field b-sf"
          ><span>上岸寄语</span>
          <input class="ub-input" v-model="goalDraft.words" maxlength="50" placeholder="写给自己的一句话" />
        </label>
        <button class="ub-btn ub-btn--primary ub-btn--block b-mt16" @click="saveGoal">保存</button>
        <button class="ub-btn ub-btn--ghost ub-btn--block b-mt8" @click="showGoal = false">取消</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.room-focus-heading {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}
.room-focus-heading strong {
  font-size: 16px;
}
.room-focus-heading .ub-num {
  font-size: 24px;
  font-weight: 650;
  color: var(--ub-blue);
}
.b-co-study p {
  font-size: 12px;
  color: var(--ub-sub);
  margin: 6px 0 12px;
}
.room-focus-start {
  display: flex;
  gap: 8px;
}
.room-focus-start > * {
  flex: 1;
  min-width: 0;
}
.b-co-study {
  grid-column: 1/-1;
  margin-top: 12px;
}
.manage-members > div {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: center;
  padding: 8px 0;
  border-bottom: 1px solid var(--ub-hairline);
}
.manage-members h3 {
  font-size: 16px;
}

.b-room-tabs { margin-top: var(--ub-space-5); grid-column: 1/-1; }
.room-layout .b-sync-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.room-layout .seat-grid {
  margin-top: 12px;
}

.seat-identity {
  position: relative;
  flex-shrink: 0;
}
.seat-figure {
  position: absolute;
  right: -6px;
  bottom: -3px;
  border-radius: 50%;
  width: 25px;
  height: 25px;
  display: grid;
  place-items: center;
  font-size: 16px;
  border: 2px solid var(--ub-surface);
}
.b-room-head {
  background: var(--ub-surface);
  border: 1px solid var(--ub-border);
  border-radius: var(--ub-radius-xl);
  padding: 16px;
  color: var(--ub-ink);
  box-shadow: var(--ub-shadow-hover);
}
.room-top {
  display: flex;
  align-items: center;
  gap: 8px;
}
.room-icon {
  width: 44px;
  height: 44px;
  border-radius: 12px;
  background: var(--ub-blue-soft);
  border: 1px solid var(--ub-border);
  color: var(--ub-link);
  display: flex;
  align-items: center;
  justify-content: center;
}
.room-name {
  font-size: 20px;
  font-weight: 650;
}
.b-full-banner { margin-top: var(--ub-space-3); display: flex; align-items: flex-start; gap: var(--ub-space-2); }
.fb-title {
  font-size: 14px;
  font-weight: 650;
}
.fb-sub {
  font-size: 14px;
  line-height: 1.6;
  margin-top: 4px;
}
.b-join-btn { margin-left: auto; align-self: center; flex-shrink: 0; }
.b-switch-btn { margin-left: auto; }
.room-private {
  font-size: 12px;
  line-height: 20px;
  color: var(--ub-sub);
}
.room-private svg {
  display: inline;
  vertical-align: middle;
  margin-right: 4px;
}
.room-stat {
  display: flex;
  align-items: center;
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid var(--ub-hairline);
}
.room-stat > div {
  flex: 1;
  text-align: center;
}
.rs-num {
  font-size: 20px;
  font-weight: 650;
}
.rs-label {
  font-size: 14px;
  color: var(--ub-faint);
  margin-top: 4px;
}
.room-stat > .rs-line {
  flex: 0 0 1px;
  width: 1px;
  height: 30px;
  align-self: center;
  background: var(--ub-hairline);
}

.seat-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  margin-top: 16px;
}
.b-seat-card {
  background: var(--ub-surface);
  border: 1px solid var(--ub-border);
  border-radius: var(--ub-radius-xl);
  box-shadow: var(--ub-shadow-card);
  min-height: 132px;
}
.b-seat-card.me,
.b-seat-card.filled {
  padding: 12px;
  display: grid;
  grid-template-columns: 40px minmax(0, 1fr);
  align-content: start;
  align-items: center;
  text-align: left;
  gap: 8px;
}
.seat-avatar {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  object-fit: cover;
  background: var(--ub-surface);
  border: 2px solid var(--ub-surface);
  box-shadow: 0 0 0 2px var(--ub-border-strong);
  flex-shrink: 0;
}
.seat-info {
  display: contents;
}
.seat-name {
  font-size: 14px;
  font-weight: 650;
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
}
.seat-no {
  font-size: 11px;
  font-weight: 650;
  background: var(--ub-blue-soft);
  color: var(--ub-faint);
  border-radius: 4px;
  padding: 1px 5px;
}
.seat-name {
  grid-column: 2;
  min-width: 0;
  overflow-wrap: anywhere;
}
.seat-school {
  display: none;
}
.seat-state {
  grid-column: 1/-1;
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 14px;
  color: var(--ub-sub);
  margin-top: 4px;
}
.state-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}
.seat-min {
  grid-column: 1/-1;
  font-size: 12px;
  font-weight: 650;
  color: var(--ub-blue);
}
.b-seat-card {
  position: relative;
}
.b-gear { margin-left: auto; }
.b-gear + .b-switch-btn { margin-left: var(--ub-space-2); }
.b-vis-row { margin: var(--ub-space-3) 0; }
.b-seat-card.empty {
  border: 1px dashed var(--ub-border);
  box-shadow: none;
  background: var(--ub-surface);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 16px;
}
.seat-empty-ic {
  color: var(--ub-border);
  margin-bottom: 8px;
}
.seat-empty-txt {
  font-size: 14px;
  font-weight: 650;
  color: var(--ub-faint);
}
.seat-empty-sub {
  font-size: 14px;
  color: var(--ub-faint);
  margin-top: 4px;
}

.b-rank-card,
.b-goal-wall,
.b-msg-card {
  margin-top: 16px;
}
.rank-head,
.wall-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}
.rank-title {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 14px;
  font-weight: 650;
}

.rank-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 0;
}
.rank-no {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: var(--ub-blue-soft);
  color: var(--ub-faint);
  font-size: 14px;
  font-weight: 650;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.rank-no.top {
  background: var(--ub-blue);
  color: #fff;
}
.rank-name {
  width: 56px;
  font-size: 14px;
  font-weight: 600;
  flex-shrink: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.rank-sec {
  font-size: 14px;
  font-weight: 650;
  color: var(--ub-blue);
  width: 52px;
  text-align: right;
}
.rank-empty {
  text-align: center;
  color: var(--ub-faint);
  font-size: 14px;
  padding: 16px 0;
}

.goal-row {
  display: flex;
  gap: 8px;
  padding: 8px 0;
  border-bottom: 1px solid var(--ub-hairline);
}
.goal-row:last-child {
  border-bottom: none;
}
.g-avatar {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  object-fit: cover;
  background: var(--ub-blue-soft);
  flex-shrink: 0;
}
.g-meta {
  flex: 1;
  min-width: 0;
}
.g-name {
  font-size: 14px;
  font-weight: 650;
}
.g-target {
  font-size: 14px;
  color: var(--ub-sub);
  margin-top: 2px;
}
.g-score {
  color: var(--ub-faint);
  margin-left: 8px;
}
.g-words {
  font-size: 14px;
  color: var(--ub-warning);
  margin-top: 4px;
}

.msg-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin: 8px 0;
  max-height: 320px;
  overflow-y: auto;
}
.msg {
  display: flex;
}
.msg.mine {
  justify-content: flex-end;
}
.msg-bubble {
  max-width: 78%;
  background: var(--ub-field-soft);
  border: 1px solid var(--ub-hairline);
  border-radius: var(--ub-radius-lg);
  padding: var(--ub-space-3) var(--ub-space-4);
}
.msg.mine .msg-bubble { background: var(--ub-blue-soft); border-color: var(--ub-border-strong); }
.msg-meta {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 14px;
  color: var(--ub-faint);
}
.msg-content {
  font-size: 14px;
  color: var(--ub-ink);
  margin-top: 4px;
  line-height: 1.6;
  word-break: break-word;
}
.msg-input {
  display: flex;
  gap: 8px;
}

.b-sf {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-bottom: 16px;
}
.b-sf > span { font-size: var(--ub-text-sm); font-weight: var(--ub-weight-semibold); color: var(--ub-ink); }
.manage-type-hint {
  font-size: 14px;
  line-height: 1.6;
  color: var(--ub-sub);
  margin: 0 0 16px;
}
.manage-footer {
  display: flex;
  gap: 8px;
}
.manage-footer .ub-btn {
  flex: 1;
}

/* 私密房：房间码 / 入房申请 */
.b-apply-card { margin-top: var(--ub-space-4); }
.ac-title {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 14px;
  font-weight: 650;
}
.ac-code-row {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}
.ac-divider {
  height: 1px;
  background: var(--ub-hairline);
  margin: 16px 0;
}
.ac-pending {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
  font-size: 14px;
  color: var(--ub-warning);
  background: var(--ub-warning-soft);
  border-radius: 8px;
  padding: 8px 16px;
}
.ac-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--ub-warning);
  flex-shrink: 0;
}
.ac-quote {
  margin-top: 8px;
  font-size: 14px;
  color: var(--ub-sub);
}
.ac-reject {
  margin-top: 8px;
  font-size: 14px;
  color: var(--ub-danger);
}

/* 房主待审列表 */
.am-box {
  background: var(--ub-blue-soft);
  border-radius: 12px;
  padding: 16px;
  margin-bottom: 16px;
}
.am-head {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 14px;
  font-weight: 650;
}
.am-empty {
  font-size: 14px;
  color: var(--ub-faint);
  margin-top: 8px;
}
.am-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 0;
  border-bottom: 1px solid var(--ub-hairline);
}
.am-row:last-child {
  border-bottom: none;
}
.am-info {
  flex: 1;
  min-width: 0;
}
.am-name {
  font-size: 14px;
  font-weight: 650;
  display: flex;
  align-items: baseline;
  gap: 4px;
}
.am-time {
  font-size: 14px;
  color: var(--ub-faint);
  font-weight: 400;
}
.am-school {
  font-size: 14px;
  color: var(--ub-sub);
  margin-top: 2px;
}
.am-msg {
  font-size: 14px;
  color: var(--ub-sub);
  margin-top: 2px;
  word-break: break-word;
}

/* 加载骨架 / 同步失败 */
.b-page-skeleton {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.sk-head {
  background: var(--ub-surface);
  border: 1px solid var(--ub-border);
  border-radius: var(--ub-radius-xl);
  padding: 16px;
  display: flex;
  gap: 8px;
  align-items: center;
  box-shadow: var(--ub-shadow-card);
}
.sk-ic {
  width: 44px;
  height: 44px;
  border-radius: 12px;
  background: var(--ub-blue-soft);
  flex-shrink: 0;
}
.sk-lines {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.sk-lines i,
.sk-block i {
  display: block;
  height: 12px;
  border-radius: 6px;
  background: var(--ub-blue-soft);
  width: 100%;
}
.sk-lines i.w60,
.sk-block i.w60 {
  width: 60%;
  height: 8px;
}
.sk-block i.w40 {
  width: 40%;
}
.sk-seats {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}
.sk-seats i {
  height: 132px;
  border-radius: var(--ub-radius-xl);
  background: var(--ub-surface);
  border: 1px solid var(--ub-border);
}
.sk-block {
  background: var(--ub-surface);
  border: 1px solid var(--ub-border);
  border-radius: var(--ub-radius-xl);
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.b-page-skeleton i {
  animation: sk-breathe 1.45s ease-in-out infinite;
}
@keyframes sk-breathe {
  0%,
  100% {
    opacity: 0.5;
  }
  50% {
    opacity: 1;
  }
}
@media (prefers-reduced-motion: reduce) {
  .b-page-skeleton i {
    animation: none;
  }
}

.b-load-error {
  margin-top: 8px;
  padding: 24px 16px;
  text-align: center;
}
.le-title {
  font-size: 14px;
  font-weight: 650;
}
.le-sub {
  font-size: 14px;
  color: var(--ub-sub);
  line-height: 1.6;
  margin: 8px 0 16px;
}
.b-sync-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
  padding: 8px 16px;
  border-radius: 8px;
  background: var(--ub-warning-soft);
  color: var(--ub-warning);
  font-size: 14px;
}
.b-sync-bar span {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

/* 留言：乐观发送、向上翻看不被抢滚动 */
.msg-wrap {
  position: relative;
}
.msg.pending {
  opacity: 0.6;
}
.msg-new {
  position: absolute;
  left: 50%;
  bottom: 8px;
  transform: translateX(-50%);
  border: none;
  border-radius: 999px;
  background: var(--ub-blue);
  color: #fff;
  font-size: 14px;
  font-weight: 600;
  min-height: var(--ub-touch-min);
  padding: 0 var(--ub-space-4);
  display: inline-flex;
  align-items: center;
  gap: 4px;
  cursor: pointer;
  box-shadow: var(--ub-shadow-hover);
  transition: transform 0.2s ease;
}
.msg-new:active {
  transform: translateX(-50%) scale(0.96);
}

/* 排行榜高亮自己 */
.rank-name {
  width: 64px;
}
.rank-row.me {
  background: var(--ub-blue-soft);
  border-radius: 8px;
  padding-left: 8px;
  padding-right: 8px;
}

/* 专注中的状态点轻微呼吸，表示实时同步中；关闭动画偏好时静止 */
.state-dot.live {
  animation: dot-breathe 2.4s ease-in-out infinite;
}
@keyframes dot-breathe {
  0%,
  100% {
    box-shadow: 0 0 0 0 var(--ub-success-soft);
  }
  50% {
    box-shadow: 0 0 0 4px transparent;
  }
}
@media (prefers-reduced-motion: reduce) {
  .state-dot.live {
    animation: none;
  }
}

@media (max-width: 959px) {
  .room-layout {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .b-room-head {
    padding: 14px;
    border-radius: 18px;
  }
  .room-icon {
    width: 40px;
    height: 40px;
    border-radius: 11px;
  }
  .room-stat {
    margin-top: 12px;
    padding-top: 12px;
  }
  .rs-num {
    font-size: 18px;
  }
  .rs-label {
    font-size: 11px;
  }
  .b-room-tabs {
    order: -1;
    position: sticky;
    top: 8px;
    z-index: 18;
    gap: 6px;
    margin: 2px 0 0;
    background: var(--ub-field-soft);
    box-shadow: var(--ub-shadow-card);
  }
  .b-co-study {
    margin-top: 0;
    padding: 14px;
  }
  .room-focus-heading strong {
    font-size: 15px;
  }
  .room-focus-heading .ub-num {
    font-size: 21px;
  }
  .b-co-study p {
    margin-bottom: 10px;
  }
  .seat-grid {
    gap: 8px;
    margin-top: 0;
  }
  .b-seat-card {
    min-height: 112px;
    border-radius: 16px;
  }
  .b-seat-card.me,
  .b-seat-card.filled {
    padding: 10px;
    gap: 7px;
  }
  .seat-avatar {
    width: 38px;
    height: 38px;
  }
  .seat-state {
    font-size: 12px;
    margin-top: 2px;
  }
  .seat-min {
    font-size: 11px;
  }
  .b-full-banner,
  .b-apply-card {
    border-radius: 14px;
  }
  .b-rank-card,
  .b-goal-wall,
  .b-msg-card {
    margin-top: 0;
  }
}

.b-msg-del { color: var(--ub-faint); }
.b-msg-send { width: 48px; padding: 0; flex-shrink: 0; }
.msg-input .ub-input { flex: 1; }
.ac-code-row .ub-input { flex: 1; min-width: 0; letter-spacing: 2px; }
.b-apply-card .ub-textarea { margin-top: var(--ub-space-2); }
.rank-bar { flex: 1; }
/* Unbound B组：页面骨架（规范 §7）——布局差异留本地，颜色/圆角/阴影只引令牌 */
.b-root{background:var(--ub-canvas);color:var(--ub-ink);font-family:var(--ub-font-sans);min-height:100%;}
.b-nav{display:flex;align-items:center;gap:var(--ub-space-3);max-width:1160px;margin-inline:auto;padding:var(--ub-space-5) var(--ub-page-pad) 0;box-sizing:border-box;}
.b-nav-title{flex:1;min-width:0;font-size:var(--ub-text-xl);font-weight:var(--ub-weight-heading);letter-spacing:var(--ub-tracking-tight);line-height:var(--ub-leading-tight);color:var(--ub-ink);overflow-wrap:anywhere;}
.b-nav-sub{font-size:var(--ub-text-sm);color:var(--ub-faint);margin-top:2px;}
.b-nav-actions{display:flex;gap:var(--ub-space-2);}
.b-page{padding-top:var(--ub-space-4);padding-bottom:calc(var(--tabbar-h,0px) + var(--ub-space-8));}
.b-mt8{margin-top:var(--ub-space-2);}
.b-mt16{margin-top:var(--ub-space-4);}
.b-section-title{margin:var(--ub-space-6) 0 var(--ub-space-3);}
.b-danger{color:var(--ub-danger);}
.b-sheet-tip{color:var(--ub-sub);font-size:var(--ub-text-sm);line-height:var(--ub-leading-normal);}
.b-sheet-foot{display:flex;gap:var(--ub-space-3);justify-content:flex-end;flex-wrap:wrap;margin-top:var(--ub-space-5);}
@keyframes ub-b-sheet-in{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:none}}
.b-root :is(a,button,input,textarea,select,[tabindex]):focus-visible{outline:2px solid var(--ub-focus);outline-offset:3px;}
.b-root :is(button,a,[role='button']){-webkit-tap-highlight-color:transparent;}
.b-root input[type='checkbox'],.b-root input[type='radio']{width:20px;height:20px;accent-color:var(--ub-blue);flex-shrink:0;}
@media (max-width:720px){.b-nav{padding-inline:var(--ub-space-4);}.b-sheet{padding:var(--ub-space-5);border-radius:var(--ub-radius-xl);}}
@media (prefers-reduced-motion:reduce){.b-root :where(*,*::before,*::after){animation:none!important;transition:none!important;}}
</style>
