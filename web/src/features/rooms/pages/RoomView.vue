<script setup>
import { fmtSec, fmtTime, presenceText } from '../utils/presenceDisplay'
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
import { useTimerStore } from '../../study/stores/timer'
import { useAuthStore } from '../../account/stores/auth'
import { useSchoolsStore } from '../../schools/stores/schools'
import { roomApi } from '../../../api'
import { ROOM_SHARING_NOTICE } from '../utils/roomSharing'
import BlobImage from '../../../shared/ui/BlobImage.vue'
import RoomSharing from '../components/RoomSharing.vue'
import RoomMedia from '../components/RoomMedia.vue'
const RoomSfuMedia = defineAsyncComponent(() => import('../components/RoomSfuMedia.vue'))
import { useToast } from '../../../shared/composables/useToast'
import { askConfirm } from '../../../shared/composables/useConfirm'
import { useClipboard } from '../../../shared/composables/useClipboard'
import CopyFallback from '../../../shared/ui/CopyFallback.vue'
import { useSubjectsStore } from '../../study/stores/subjects'
import { useLearningSettingsStore } from '../../study/stores/learningSettings'
import { fmtClock } from '../../../shared/utils/date'
import { useStudyRoomStore } from '../stores/studyRoom'
import { FIGURES, FIGURE_MAP } from '../../study/data/figures'

const timer = useTimerStore()
const auth = useAuthStore()
const studyRoom = useStudyRoomStore()
const subjects = useSubjectsStore(),
  learningSettings = useLearningSettingsStore()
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
    const { syncNow } = await import('../../../platform/sync/engine')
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
  return schools.logoFor(key) || '/brand/yanshi-symbol.svg'
}
function schoolName(key) {
  return schools.shortFor(key) || '未填写'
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
  const actor = auth.user?.id
  const data = await roomApi.get(destination)
  if (!alive || roomId.value !== destination || actor !== auth.user?.id || document.hidden) return
  const roleChanged = room.value?.my_role !== data.room.my_role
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
  pendingTransfer.value = joined.value ? data.transfer || null : null
  if (roleChanged || !joined.value) showManage.value = false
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
          clearSharedDetails()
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
    pendingTransfer.value = null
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
    toast('已确认本房间基本状态共享')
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

const pendingTransfer = ref(null)
const transferBusy = ref(false)
const transferPeer = computed(() => {
  const item = pendingTransfer.value
  if (!item) return ''
  const id = isOwner.value ? item.recipient_id : item.giver_id
  return members.value.find(member => member.user_id === id)?.nickname || '房间成员'
})
async function transferOwnership(action, member) {
  const destination = roomId.value
  if (!destination || transferBusy.value) return
  const request = pendingTransfer.value
  const actor = auth.user?.id
  if (action !== 'propose' && !request) return
  const [message, confirmLabel] = {
    propose: [`将房主权限转给「${member?.nickname}」？对方接受后你会成为普通成员。邀请 24 小时内有效。`, '发送邀请'],
    accept: ['接受后，你将负责管理本房间和审核成员申请。', '接任房主'],
    reject: ['拒绝这次房主转让邀请？', '拒绝邀请'],
    cancel: ['撤回转让邀请？你将继续担任房主。', '撤回邀请'],
  }[action]
  transferBusy.value = true
  const current = () => alive && roomId.value === destination && auth.user?.id === actor
  try {
    if (!(await askConfirm(message, { confirmLabel })) || !current()) return
    if (request?.id !== pendingTransfer.value?.id) {
      toast('转让状态已更新，请重新确认')
      return
    }
    if (action === 'propose') await roomApi.transfer(destination, member.user_id)
    else await roomApi.decideTransfer(destination, request, action)
    if (!current()) return
    showManage.value = false
    toast({propose: '已发送房主转让邀请', accept: '已接任房主', reject: '已拒绝邀请', cancel: '已撤回邀请'}[action])
  } catch (e) {
    if (current()) toast(e.message || '转让失败，请刷新后再试')
  } finally {
    transferBusy.value = false
    if (current()) await fetchRoom()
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
  loading.value = true
  await fetchRoom()
  if (!alive) return
  loading.value = false
  if (joined.value) startBeating()
  pollTimer = setInterval(fetchRoom, 5000)
  document.addEventListener('visibilitychange', onVisibility)
  window.addEventListener('beforeunload', onLeave)
})

function clearSharedDetails() {
  members.value = []
  ranking.value = { today: [], week: [], all: [] }
}

function onVisibility() {
  if (document.hidden) clearSharedDetails()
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
  <div class="ub-r2">
    <CopyFallback v-model="manualCopy" />
    <div class="nav">
      <button aria-label="返回" class="back" @click="router.push('/rooms')"><ArrowLeft :size="20" /></button>
      <div>
        <div class="nav-title">{{ room?.name || '一起学' }}</div>
        <div class="nav-sub">大雪深埋，与同道并肩</div>
      </div>
      <button v-if="joined && room" class="switch-btn gear" aria-label="房间设置" @click="openManage">
        <Settings :size="15" />
      </button>
      <button class="switch-btn" @click="router.push('/rooms')">换房间</button>
    </div>

    <div class="page room-layout">
      <!-- 首次进入：骨架屏，避免白屏等待 -->
      <div v-if="loading && !room" class="page-skeleton" role="status">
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
      <div v-else-if="loadError && !room" class="card load-error">
        <div class="le-title">没能进入这个自习室</div>
        <div class="le-sub">{{ loadError }}</div>
        <button class="btn btn-primary btn-sm" :disabled="loading" @click="retryLoad">
          <RefreshCw :size="14" />{{ loading ? '重试中…' : '重新加载' }}
        </button>
      </div>
      <template v-else>
        <div v-if="loadError" class="sync-bar">
          <span>同步失败：{{ loadError }}</span>
          <button @click="retryLoad">重试</button>
        </div>
        <section v-if="pendingTransfer && joined" class="card room-transfer" aria-label="房主转让">
          <h3>{{ isOwner ? '等待对方接任房主' : '收到房主转让邀请' }}</h3>
          <p>{{ isOwner ? `已邀请「${transferPeer}」担任房主` : `「${transferPeer}」邀请你管理此房间` }}，有效期至 {{ new Date(pendingTransfer.deadline).toLocaleString('zh-CN') }}。</p>
          <button v-if="isOwner" class="btn btn-outline" :disabled="transferBusy" @click="transferOwnership('cancel')">撤回邀请</button>
          <template v-else>
            <button class="btn btn-primary" :disabled="transferBusy" @click="transferOwnership('accept')">接任房主</button>
            <button class="btn btn-outline" :disabled="transferBusy" @click="transferOwnership('reject')">拒绝邀请</button>
          </template>
        </section>
        <!-- 房间头卡 -->
        <div class="room-head">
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
              <div class="rs-num tnum">{{ onlineCount }}</div>
              <div class="rs-label">在线（含暂离）</div>
            </div>
            <div class="rs-line"></div>
            <div>
              <div class="rs-num tnum">{{ fmtSec(todayTotal) }}</div>
              <div class="rs-label">今日可见时长</div>
            </div>
          </div>
        </div>

        <RoomSharing
          v-if="joined && room?.sharing_confirmed"
          :key="`${auth.user?.id}-${room.id}`"
          :room="room"
          :private-mode="!!auth.user?.is_private_mode"
          @saved="fetchRoom"
        />
        <div v-if="joined && room?.sharing_confirmed === false" class="card sharing-consent">
          <strong>旧房间需要重新确认共享</strong>
          <p>
            确认后仅展示基本状态。历史、错题和其他学习详情须另行授权，隐私模式可一键隐藏。
          </p>
          <button class="btn btn-primary" :disabled="joining" @click="confirmRoomSharing">
            了解并开启本房间共享
          </button>
        </div>
        <section v-if="joined" class="card co-study-controls" aria-label="房间专注">
          <div class="room-focus-heading">
            <strong>{{
              timer.current
                ? timer.isPaused
                  ? '专注已暂停'
                  : '正在一起专注'
                : '坐下，和研友一起开始'
            }}</strong><span v-if="timer.current" class="tnum">{{
              fmtClock(timer.isStopwatch ? timer.elapsedSec : timer.remainingSec)
            }}</span>
          </div>
          <p>加入即同步状态，专注科目与时长会被同房间的研友看到。</p>
          <div v-if="!timer.current" class="room-focus-start">
            <select v-model="focusSubjectId" aria-label="本次专注科目">
              <option value="">{{ subjects.active?.[0]?.name || '选择学习科目' }}</option>
              <option
                v-for="subject in subjects.active || []"
                :key="subject.id"
                :value="subject.id"
              >
                {{ subject.name }}
              </option></select
            ><button class="btn btn-primary" :disabled="focusStarting" @click="startRoomFocus">
              {{ focusStarting ? '正在开始…' : timer.rest ? '休息中' : '开始一次专注' }}
            </button>
          </div>
          <div v-else class="room-focus-start">
            <button class="btn btn-outline" @click="pauseRoomFocus">
              {{ timer.isPaused ? '继续专注' : '暂停' }}</button><button
              class="btn btn-primary"
              :disabled="timer.persisting"
              @click="finishRoomFocus"
            >
              结束并看排名
            </button>
          </div>
        </section>

        <!-- 未加入 -->
        <div v-if="!joined" class="full-banner">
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
            <p v-if="room?.legacy_member" class="field-hint">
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
          <button v-if="!isFull && !joinRequired" class="join-btn" @click="join">
            <LogIn :size="14" />加入
          </button>
        </div>

        <!-- 私密房：房间码直入 / 申请加入 -->
        <div v-if="!joined && joinRequired" class="card apply-card">
          <div class="ac-title"><Lock :size="14" /> 凭房间码直接加入</div>
          <div class="ac-code-row">
            <input
              v-model="joinCode"
              maxlength="32"
              placeholder="输入 6 位房间码"
              @keyup.enter="join"
            />
            <button class="cc-btn" :disabled="joining" @click="join">
              {{ joining ? '加入中…' : '确认共享并加入' }}
            </button>
          </div>
          <div class="ac-divider"></div>
          <div v-if="room?.visibility === 'public'" class="ac-title">申请加入公开房间</div>
          <p class="field-hint">
            加入只展示基本状态，学习详情与历史须单独授权；隐私模式可一键隐藏。账号密码、AI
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
            <textarea
              v-model="applyDraft"
              maxlength="200"
              rows="2"
              placeholder="简单说明来意，方便房主判断（选填）"
            ></textarea>
            <div v-if="myApply?.status === 'rejected'" class="ac-reject">
              上次申请未通过，可补充说明后再次申请。
            </div>
            <button class="btn btn-primary btn-block mt8" :disabled="applying" @click="applyJoin">
              {{ applying ? '提交中…' : '提交入房申请' }}
            </button>
          </template>
        </div>

        <!-- 座位 -->
        <div v-if="joined || !joinRequired" class="seat-grid">
          <div
            v-for="(seat, i) in seats"
            :key="i"
            class="seat-card"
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
                  <span v-if="seat.user_id === auth.user?.id" class="me-tag">我</span>
                  <span v-if="seat.role === 'owner'" class="admin-tag">房主</span>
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
              <div v-if="seat.today_sec != null" class="seat-min tnum">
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
          class="btn btn-outline btn-block mt8"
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
        <nav v-if="joined" class="room-secondary-tabs" aria-label="房间动态">
          <button
            v-for="tab in [
              { id: 'messages', name: '留言打气' },
              { id: 'ranking', name: '专注排名' },
              { id: 'goals', name: '目标墙' },
            ]"
            :key="tab.id"
            :class="{ on: activePanel === tab.id }"
            @click="activePanel = tab.id"
          >
            {{ tab.name }}
          </button>
        </nav>
        <!-- 排行榜 -->
        <div v-if="(joined || !joinRequired) && activePanel === 'ranking'" class="card rank-card">
          <div class="rank-head">
            <span class="rank-title"><Trophy :size="16" />专注排行榜</span>
            <div class="rank-tabs">
              <button :class="{ on: rankTab === 'today' }" @click="rankTab = 'today'">今日</button>
              <button :class="{ on: rankTab === 'week' }" @click="rankTab = 'week'">本周</button>
              <button :class="{ on: rankTab === 'all' }" @click="rankTab = 'all'">累计</button>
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
              <em v-if="item.user_id === auth.user?.id" class="rank-me-tag">我</em>
            </span>
            <span class="rank-bar"
              ><i
                :style="{ width: Math.min(100, (item.sec / (rankList[0]?.sec || 1)) * 100) + '%' }"
              ></i
            ></span>
            <span class="rank-sec tnum">{{ fmtSec(item.sec) }}</span>
          </div>
          <div v-if="!rankList.length" class="rank-empty">{{ rankEmptyText }}</div>
        </div>

        <!-- 目标墙 -->
        <div v-if="(joined || !joinRequired) && activePanel === 'goals'" class="card goal-wall">
          <div class="wall-head">
            <span class="rank-title"><Flag :size="16" />目标墙</span>
            <button v-if="joined" class="link-btn" @click="openGoal">填写我的目标</button>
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
        <div v-if="joined && activePanel === 'messages'" class="card msg-card">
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
                      class="msg-del"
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
            <input
              v-model="msgInput"
              maxlength="500"
              placeholder="给大家留句打气的话…"
              @keyup.enter="sendMessage"
            />
            <button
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
    <div v-if="showManage" class="mask" @click.self="showManage = false">
      <div class="sheet room-manage-sheet">
        <div class="manage-content">
          <div class="sheet-title">{{ isOwner ? '房间管理' : '房间设置' }}</div>
          <p v-if="room?.code">房间码 {{ room.code }}</p>
          <button
            v-if="room?.code"
            class="btn btn-outline btn-block"
            aria-label="复制房间码"
            @click="copyCode"
          >
            复制房间码
          </button>
          <button class="btn btn-outline btn-block mt8" @click="copyInvite">复制房间入口</button>
          <button
            v-if="!isOwner"
            class="btn btn-danger btn-block mt16"
            :disabled="leaving"
            @click="leaveRoom"
          >
            退出房间并停止同步
          </button>
          <div v-if="isOwner" class="am-box">
            <div class="am-head">
              入房申请
              <span v-if="applies.length" class="am-count">{{ applies.length }}</span>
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
                class="am-btn ok"
                :disabled="applyBusyId === a.id"
                @click="reviewApply(a, true)"
              >
                通过
              </button>
              <button
                class="am-btn no"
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
                <span>{{ member.nickname }}</span>
                <button v-if="!pendingTransfer" class="btn btn-outline" :disabled="transferBusy" @click="transferOwnership('propose', member)">转让房主</button>
                <button
                  class="btn btn-outline"
                  @click="kick(member)"
                >
                  移出成员
                </button>
              </div>
            </div>
            <label class="sf"
              ><span>房间名</span>
              <input v-model="manageForm.name" maxlength="20" />
            </label>
            <label class="sf"
              ><span>简介</span>
              <input v-model="manageForm.intro" maxlength="200" />
            </label>
            <label class="sf"
              ><span>房间类型</span>
              <select
                v-model="manageForm.room_type"
                aria-label="房间类型"
                :disabled="manageSaving"
                @change="changeManageType"
              >
                <option value="text_room">文字自习室</option>
                <option value="av_room">音视频自习室</option>
              </select>
            </label>
            <label v-if="manageForm.room_type === 'av_room'" class="sf"
              ><span>音视频模式</span>
              <select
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
            <label v-if="manageForm.room_type === 'text_room'" class="sf"
              ><span>成员上限</span>
              <select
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
            <label class="sf"
              ><span>可见性</span>
              <div class="vis-row">
                <button
                  :class="{ on: manageForm.visibility === 'public' }"
                  @click="manageForm.visibility = 'public'"
                >
                  公开
                </button>
                <button
                  :class="{ on: manageForm.visibility === 'private' }"
                  @click="manageForm.visibility = 'private'"
                >
                  私密（凭码）
                </button>
              </div>
            </label>
            <button class="btn btn-outline btn-block mt8" @click="changeCode">更换房间码</button>
            <button class="btn btn-danger btn-block mt8" :disabled="dissolving" @click="dissolve">
              解散自习室
            </button>
          </template>
        </div>
        <div class="sheet-foot manage-footer">
          <button
            v-if="isOwner"
            class="btn btn-primary"
            :disabled="manageSaving"
            @click="saveManage"
          >
            {{ manageSaving ? '保存中…' : '保存' }}
          </button>
          <button class="btn btn-outline" :disabled="manageSaving" @click="showManage = false">
            取消
          </button>
        </div>
      </div>
    </div>

    <!-- 目标弹层 -->
    <div v-if="showGoal" class="mask" @click.self="showGoal = false">
      <div class="sheet">
        <div class="sheet-title">我的目标</div>
        <label class="sf"
          ><span>目标院校</span>
          <select v-model="goalDraft.target_school">
            <option value="">请选择</option>
            <option v-for="s in schools.choices" :key="s.key" :value="s.name">{{ s.name }}</option>
          </select>
        </label>
        <label class="sf"
          ><span>目标分数</span>
          <input
            v-model="goalDraft.target_score"
            type="number"
            inputmode="numeric"
            placeholder="如 400"
          />
        </label>
        <label class="sf"
          ><span>上岸寄语</span>
          <input v-model="goalDraft.words" maxlength="50" placeholder="写给自己的一句话" />
        </label>
        <button class="btn btn-primary btn-block mt16" @click="saveGoal">保存</button>
        <button class="btn btn-ghost btn-block mt8" @click="showGoal = false">取消</button>
      </div>
    </div>
  </div>
</template>

<style scoped src="../styles/room-view.css"></style>

<style scoped>
.room-transfer { padding: 16px; margin: 12px 0; overflow-wrap: anywhere; }
.room-transfer p { margin: 8px 0 14px; line-height: 1.65; }
.room-transfer button + button { margin-left: 8px; }
.manage-members > div { flex-wrap: wrap; gap: 8px; }
.manage-members > div > span { flex: 1 1 96px; overflow-wrap: anywhere; }
</style>
