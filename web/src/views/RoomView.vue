<script setup>
import { ref, computed, nextTick, defineAsyncComponent } from 'vue'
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
import { useRoomReads } from '../composables/useRoomReads'
import { useRoomSession } from '../composables/useRoomSession'
import { startRoomRead, useRoomSharingExpiry } from '../composables/useRoomSharingExpiry'
import { useSchoolsStore } from '../stores/schools'
import { roomApi } from '../api'
import { ROOM_SHARING_NOTICE, roomAccessDenied } from '../utils/roomSharing'
import BlobImage from '../components/BlobImage.vue'
import RoomSharing from '../components/RoomSharing.vue'
import RoomMedia from '../components/RoomMedia.vue'
const RoomSfuMedia = defineAsyncComponent(() => import('../components/RoomSfuMedia.vue'))
import { useClipboard } from '../composables/useClipboard'
import CopyFallback from '../components/CopyFallback.vue'
import { useSubjectsStore } from '../stores/subjects'
import { useLearningSettingsStore } from '../stores/learningSettings'
import { fmtClock } from '../utils/date'
import { useStudyRoomStore } from '../stores/studyRoom'
import { FIGURES, FIGURE_MAP } from '../data/figures'

const timer = useTimerStore()
const { auth, isCurrent, sameSession, askConfirm, toast } = useRoomSession()
const studyRoom = useStudyRoomStore()
const visiting = computed(() => !!room.value && studyRoom.room?.id === room.value.id)
const visitLabel = computed(() => {
  if (visiting.value) return '离开共学'
  if (studyRoom.mirror) {
    return studyRoom.mirror.id === room.value?.id ? '在此设备接管共学' : '接管并切换到本房间'
  }
  return studyRoom.room ? '切换到本房间共学' : '进入共学'
})
const sharingUnavailable = computed(
  () => !!loadError.value || room.value?.sharing?.pending || room.value?.sharing?.expired,
)
function toggleVisit() {
  if (!isCurrent() || !joined.value || !room.value) return
  if (visiting.value) studyRoom.leave()
  else if (!sharingUnavailable.value) studyRoom.enter(room.value, auth.user?.id)
}
const subjects = useSubjectsStore(),
  learningSettings = useLearningSettingsStore()
const focusSubjectId = ref(''),
  focusStarting = ref(false)
const focusSubject = computed(
  () => focusSubjectId.value || timer.current?.subjectId || subjects.active?.[0]?.id || '',
)
async function startRoomFocus() {
  if (focusStarting.value) return
  if (timer.current) return
  if (!focusSubject.value) return toast('请先添加学习科目')
  if (timer.rest) return toast('本轮正在休息，休息结束后再开始')
  const version = membershipVersion
  const visitRevision = studyRoom.revision
  focusStarting.value = true
  try {
    const started = await timer.start({
      subjectId: focusSubject.value,
      mode: 'timer',
      plannedMin: learningSettings.value.focusMin || 25,
    })
    if (!started) return toast(timer.startError || '暂时无法开始，请稍后重试')
    if (
      isCurrent() &&
      version === membershipVersion &&
      visitRevision === studyRoom.revision &&
      !visiting.value
    ) {
      toggleVisit()
    }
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
    if (!saved || !isCurrent()) return
    activePanel.value = 'ranking'
    const { syncNow } = await import('../sync/engine')
    if (!isCurrent()) return
    await syncNow().catch(() => {})
    await fetchRoom()
    toast('本次专注已保存')
  } catch (error) {
    toast(error.message || '记录未保存，请重试')
  }
}
let membershipVersion = 0
let roomReadVersion = 0
const schools = useSchoolsStore()
const { copy: copyToClipboard, manualCopy } = useClipboard(toast)
const route = useRoute()
const router = useRouter()
const roomId = computed(() => (route.params.id ? Number(route.params.id) : null))

const room = ref(null)
const sfuAvailable = computed(() => room.value?.sfu_available === true)
const joined = ref(false)
const joining = ref(false)
const leaving = ref(false)
const members = ref([])
const ranking = ref({ today: [], week: [], all: [] })
const messages = ref([])
const rankTab = ref('today')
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
  if (p.status === 'private') return { label: '隐私中', color: '#8d7fa3' }
  if (p.status === 'unshared') return { label: '未确认本房间共享', color: '#8d7fa3' }
  if (loadError.value) return { label: '待确认', color: '#8d8f96' }
  if (p.status === 'offline') return { label: '离线', color: '#b6bfcc' }
  if (m.online !== true) return { label: '待确认', color: '#8d8f96' }
  if (p.status === 'resting') return { label: '休息中', color: '#8b5cf6' }
  if (p.status === 'away') return { label: '暂离 · 后台', color: '#8d8f96' }
  if (p.status === 'idle') return { label: '空闲', color: '#f59e0b' }
  if (p.status === 'focusing') {
    return {
      label: `专注中 · ${p.subject_name || '学习'}${p.focus_sec ? ' ' + fmtSec(p.focus_sec) : ''}`,
      color: '#10b981',
    }
  }
  if (p.status === 'online') return { label: '在线', color: '#4f46e5' }
  return { label: '待确认', color: '#8d8f96' }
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
const onlineCount = computed(() => (loadError.value ? '待确认' : room.value?.online_count || 0))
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
      today: '今天暂无授权且已核实的共学时长',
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

const sharingExpiry = useRoomSharingExpiry({ room, members, ranking, owner: auth.user?.id })

function clearMembership(destination) {
  sharingExpiry.clear()
  membershipVersion++
  if (studyRoom.room?.id === destination && studyRoom.owner === auth.user?.id) studyRoom.leave()
  joined.value = false
  room.value = null
  preview.value = null
  members.value = []
  ranking.value = { today: [], week: [], all: [] }
  messages.value = []
  pendingMsgs.value = []
  messageReceipts.clear()
  pendingDeletes.value.clear()
  removedMessageIds.value.clear()
  unread.value = 0
  msgInput.value = ''
  manualCopy.value = null
  showGoal.value = false
  showManage.value = false
  applies.value = []
  activePanel.value = 'messages'
}

async function pullRoom(current) {
  const destination = roomId.value
  const version = membershipVersion
  const elapsed = startRoomRead()
  const data = await roomApi.get(destination)
  if (!current() || roomId.value !== destination || membershipVersion !== version) return
  if (data.joined === false) {
    clearMembership(data.room.id)
    room.value = data.room
    preview.value = data
    loadError.value = ''
    return
  }
  if (joined.value && room.value?.my_role !== data.room.my_role) {
    showManage.value = false
    applies.value = []
    manualCopy.value = null
  }
  room.value = data.room
  roomReadVersion++
  if (route.name === 'room') router.replace(`/rooms/${data.room.id}`)
  joined.value = true
  preview.value = null
  loadError.value = ''
  members.value = data.members || []
  ranking.value = data.ranking || { today: [], week: [], all: [] }
  sharingExpiry.apply(data.sharing_ttl_ms, elapsed)
  await applyMessages(data.messages || [], data.room.id)
}

const { fetchRoom, refreshRoom, loading } = useRoomReads({
  isCurrent,
  read: readRoom,
  onOffline() {
    sharingExpiry.invalidate()
    loadError.value = '网络已断开，恢复连接后将自动更新'
  },
  onVisibility(pageHidden) {
    sharingExpiry.invalidate()
    if (!pageHidden && joined.value) beat()
  },
})

function onSharingChanged(revision, status) {
  if (!isCurrent() || !joined.value || room.value?.sharing?.revision !== revision) return
  // An access denial invalidates the whole membership, even if the next read stalls.
  if (roomAccessDenied(status)) clearMembership(room.value.id)
  else sharingExpiry.invalidateGrant()
  void refreshRoom()
}

function roomReadError(error) {
  if (error.name === 'AbortError') return '房间同步超时，请重试'
  if (error instanceof TypeError) return '暂时无法连接自习室，请检查网络后重试'
  return error.message || '加载失败，请检查网络后重试'
}

async function readRoom(current) {
  if (!joined.value && preview.value) return loadPreview(current)
  const version = membershipVersion
  try {
    await pullRoom(current)
  } catch (e) {
    if (!current() || version !== membershipVersion) return
    if (roomAccessDenied(e.status)) {
      // 权限已失效。预览可能很慢或失败，不能等它返回后才清除成员数据。
      clearMembership(roomId.value ?? room.value?.id)
      if (e.status === 403) return loadPreview(current)
      toast(e.message)
      router.replace('/rooms')
      return
    }
    sharingExpiry.invalidate()
    loadError.value = roomReadError(e)
  }
}

async function loadPreview(current) {
  const version = membershipVersion
  try {
    const data = await roomApi.preview(roomId.value)
    if (!current() || version !== membershipVersion) return
    if (data.joined) {
      preview.value = null
      return await pullRoom(current)
    }
    room.value = data.room
    if (route.name === 'room' && data.joined !== false) router.replace(`/rooms/${data.room.id}`)
    joined.value = false
    preview.value = data
    loadError.value = ''
  } catch (e) {
    if (!current() || version !== membershipVersion) return
    if (roomAccessDenied(e.status)) {
      clearMembership(roomId.value)
      toast(e.message)
      router.replace('/rooms')
      return
    }
    loadError.value = roomReadError(e)
  }
}

async function join() {
  if (joining.value || !(await askConfirm(ROOM_SHARING_NOTICE)) || !isCurrent()) return
  joining.value = true
  try {
    await roomApi.join(roomId.value, joinCode.value.trim(), true)
    if (!isCurrent()) return
    membershipVersion++
    toast('已加入自习室')
    applyDraft.value = ''
    preview.value = null
    await fetchRoom()
  } catch (e) {
    toast(e.message)
  } finally {
    joining.value = false
  }
}

async function applyJoin() {
  if (applying.value || (myApply.value?.status === 'pending' && myApply.value?.accept_sharing))
    return
  if (!(await askConfirm(ROOM_SHARING_NOTICE)) || !isCurrent()) return
  applying.value = true
  try {
    await roomApi.apply(roomId.value, applyDraft.value.trim(), true)
    toast('申请已提交，等待房主审批')
    await fetchRoom()
  } catch (e) {
    toast(e.message)
  } finally {
    applying.value = false
  }
}

async function confirmRoomSharing() {
  if (joining.value || !(await askConfirm(ROOM_SHARING_NOTICE)) || !isCurrent()) return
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

// A former owner can regain ownership while an old confirmation is still open.
// Bind management work to the original panel and the last observed transfer.
function managementGuard() {
  const form = manageForm.value
  const destination = roomId.value
  const target = room.value
  const version = membershipVersion
  return () =>
    isCurrent() &&
    joined.value &&
    version === membershipVersion &&
    roomId.value === destination &&
    room.value?.id === target.id &&
    isOwner.value &&
    showManage.value &&
    manageForm.value === form &&
    room.value.transfer_revision === target.transfer_revision
}

async function loadApplies() {
  applies.value = []
  if (!isOwner.value) return
  const current = managementGuard()
  try {
    const data = await roomApi.applies(roomId.value)
    if (current()) applies.value = data.items || []
  } catch {
    if (current()) applies.value = []
  }
}

async function reviewApply(row, approve) {
  const current = managementGuard()
  if (applyBusyId.value || !current()) return
  applyBusyId.value = row.id
  try {
    await roomApi.reviewApply(roomId.value, row.id, approve)
    if (!current()) return
    toast(approve ? `已通过，${row.nickname} 已加入` : '已驳回该申请')
    applies.value = applies.value.filter((x) => x.id !== row.id)
    if (approve) await fetchRoom()
  } catch (e) {
    if (current()) toast(e.message)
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
    if (!(await askConfirm('退出这个自习室？')) || !isCurrent() || roomId.value !== destination)
      return
    await roomApi.leave(destination)
    if (!sameSession()) return
    if (studyRoom.room?.id === destination) studyRoom.leave()
    if (!isCurrent() || roomId.value !== destination) return
    clearMembership(destination)
    toast('已退出自习室')
    router.replace('/rooms')
  } catch (error) {
    if (isCurrent() && roomId.value === destination) toast(error.message)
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
  const version = membershipVersion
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
    if (!isCurrent() || version !== membershipVersion) return
    saved = await roomApi.postMessage(content, destination)
  } catch (e) {
    if (!isCurrent() || version !== membershipVersion) return
    pendingMsgs.value = pendingMsgs.value.filter((x) => x.tmpId !== tmp.tmpId)
    if (!msgInput.value) msgInput.value = content
    toast(e.message)
    return
  } finally {
    msgSending.value = false
  }
  pendingMsgs.value = pendingMsgs.value.filter((x) => x.tmpId !== tmp.tmpId)
  if (!isCurrent() || roomId.value !== destination || version !== membershipVersion) return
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
  showManage.value = true
  loadApplies()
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
  const current = managementGuard()
  if (manageSaving.value || !current()) return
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
    if (body.media_mode === 'sfu' && !sfuAvailable.value) return toast('SFU 未部署，请选择 Mesh')
    const updated = await roomApi.update(roomId.value, body)
    if (!current()) return
    room.value = { ...room.value, ...updated, sharing: room.value.sharing }
    showManage.value = false
    toast('房间信息已更新')
    await fetchRoom()
  } catch (e) {
    if (current()) toast(e.message)
  } finally {
    manageSaving.value = false
  }
}

async function changeCode() {
  const current = managementGuard()
  if (!(await askConfirm('更换房间码？旧码会立即失效。')) || !current()) return
  try {
    const next = await roomApi.newCode(roomId.value)
    if (!current()) return
    room.value = { ...room.value, code: next.code }
    toast(`新房间码：${next.code}`)
  } catch (e) {
    if (current()) toast(e.message)
  }
}

async function dissolve() {
  if (dissolving.value || !isOwner.value) return
  const target = room.value
  const current = managementGuard()
  dissolving.value = true
  try {
    const confirmed = await askConfirm(
      `解散「${target.name}」后成员会被移出，且不可恢复，确定解散？`,
    )
    if (!confirmed || !current()) return
    await roomApi.dissolve(target.id)
    if (!sameSession()) return
    if (studyRoom.room?.id === target.id) studyRoom.leave()
    if (!current()) return
    toast('自习室已解散')
    await router.replace('/rooms')
  } catch (e) {
    if (current()) toast(e.message)
  } finally {
    dissolving.value = false
  }
}

const transferring = ref(false)
const transfer = computed(() => room.value?.transfer)
const recipientName = computed(
  () =>
    members.value.find((m) => m.user_id === transfer.value?.recipient_id)?.nickname || '指定成员',
)
async function handleTransfer(action, member) {
  if (transferring.value || loadError.value || !isCurrent() || !joined.value) return
  const target = room.value
  const offer = transfer.value
  const routeId = roomId.value
  const version = membershipVersion
  const current = () =>
    isCurrent() &&
    joined.value &&
    version === membershipVersion &&
    roomId.value === routeId &&
    room.value?.id === target.id
  const form = manageForm.value
  const unchanged = () =>
    room.value.my_role === target.my_role &&
    room.value.transfer_revision === target.transfer_revision &&
    transfer.value?.id === offer?.id &&
    transfer.value?.revision === offer?.revision
  const prompts = {
    offer: `邀请「${member?.nickname}」（成员 ${member?.user_id}）接任「${target.name}」房主？对方接受后你将成为普通成员，原房间码立即失效。`,
    accept: `确认接任「${target.name}」房主？你将负责管理成员和入房申请，系统会更换房间码。`,
    decline: '拒绝这次转让？房主不变。',
    cancel: '撤回转让邀请？对方将无法再接受这次邀请。',
  }
  transferring.value = true
  try {
    if (!(await askConfirm(prompts[action])) || !current()) return
    if (loadError.value || !unchanged()) return toast('转让状态已改变，请重新查看')
    let result
    if (action === 'offer') {
      if (
        !isOwner.value ||
        offer ||
        !members.value.some((m) => m.user_id === member.user_id && m.role === 'member')
      )
        return
      result = await roomApi.offerTransfer(target.id, member.user_id, target.transfer_revision)
    } else {
      if (!offer || (action === 'cancel' ? !isOwner.value : offer.recipient_id !== auth.user?.id))
        return
      result = await roomApi.decideTransfer(offer.id, action, offer.revision)
    }
    if (!current()) return
    // Another window may have already withdrawn or superseded this offer.
    const before = roomReadVersion
    await refreshRoom()
    if (!current() || loadError.value || before === roomReadVersion) return
    if (action === 'offer') {
      if (
        !isOwner.value ||
        !transfer.value ||
        transfer.value.id !== result.id ||
        transfer.value.recipient_id !== member.user_id
      )
        return
      if (manageForm.value === form) showManage.value = false
    } else {
      if (transfer.value || result.id !== offer.id) return
      if (
        action === 'decline'
          ? isOwner.value
          : !isOwner.value || room.value.transfer_revision !== offer.id
      )
        return
    }
    toast(
      {
        offer: '已发出邀请，等待对方确认',
        accept: '你已成为房主，房间码已更换',
        decline: '已拒绝转让',
        cancel: '已撤回转让',
      }[action],
    )
  } catch (error) {
    if (!current()) return
    await refreshRoom()
    if (current() && unchanged()) toast(error.message || '未能确认转让结果，请查看房间最新状态')
  } finally {
    transferring.value = false
  }
}

async function kick(member) {
  const current = managementGuard()
  if (!(await askConfirm(`将「${member.nickname}」移出自习室？`)) || !current()) return
  if (!members.value.some((m) => m.user_id === member.user_id && m.role === 'member')) return
  try {
    await roomApi.kick(roomId.value, member.user_id)
    if (!current()) return
    toast('已移出')
    await fetchRoom()
  } catch (e) {
    if (current()) toast(e.message)
  }
}

function retryLoad() {
  if (loading.value) return
  void fetchRoom()
}
</script>

<template>
  <div class="ub-r2">
    <CopyFallback v-model="manualCopy" />
    <div class="nav">
      <button class="back" @click="router.push('/rooms')"><ArrowLeft :size="20" /></button>
      <div>
        <div class="nav-title">{{ room?.name || '一起学' }}</div>
        <div class="nav-sub">大雪深埋，与同道并肩</div>
      </div>
      <button v-if="joined" class="switch-btn gear" aria-label="房间设置" @click="openManage">
        <Settings :size="15" />
      </button>
      <button class="switch-btn" @click="router.push('/rooms')">换房间</button>
    </div>

    <div class="page room-layout">
      <!-- 首次进入：骨架屏，避免白屏等待 -->
      <div v-if="!room && (loading || !loadError)" class="page-skeleton" role="status">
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
        <div v-if="loadError" class="sync-bar" role="status">
          <span>同步失败：{{ loadError }}</span>
          <button :disabled="loading" @click="retryLoad">{{ loading ? '同步中…' : '重试' }}</button>
        </div>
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
              <div class="rs-label">可见个人今日合计</div>
            </div>
          </div>
        </div>

        <section v-if="joined && transfer" class="card transfer-card" aria-label="房主转让">
          <strong>{{ isOwner ? '等待对方确认' : '房主转让邀请' }}</strong>
          <p v-if="isOwner">已邀请「{{ recipientName }}」接任。对方接受前，你仍是房主。</p>
          <p v-else>「{{ room.owner?.nickname }}」邀请你接任房主。接受后，你将获得房间管理权限。</p>
          <p>
            有效期至
            {{ new Date(transfer.deadline).toLocaleString('zh-CN') }}，转让成功后将更换房间码。
          </p>
          <div>
            <button
              v-if="isOwner"
              class="btn btn-outline"
              :disabled="transferring || !!loadError"
              @click="handleTransfer('cancel')"
            >
              撤回转让
            </button>
            <template v-else>
              <button
                class="btn btn-primary"
                :disabled="transferring || !!loadError"
                @click="handleTransfer('accept')"
              >
                接受转让
              </button>
              <button
                class="btn btn-outline"
                :disabled="transferring || !!loadError"
                @click="handleTransfer('decline')"
              >
                拒绝转让
              </button>
            </template>
          </div>
        </section>
        <div v-if="joined && room?.sharing_confirmed === false" class="card sharing-consent">
          <strong>旧房间需要重新确认共享</strong>
          <p>确认后仅共享在线与学习状态。其他字段按本房设置授权，可随时开启隐私模式。</p>
          <button class="btn btn-primary" :disabled="joining" @click="confirmRoomSharing">
            了解并开启本房间共享
          </button>
        </div>
        <p v-if="joined && room?.sharing?.pending" class="card sharing-options" role="status">
          {{
            loadError
              ? '暂时无法确认共享设置，请重试同步。'
              : '正在确认本房共享设置，稍后可重新选择。'
          }}
        </p>
        <RoomSharing
          v-else-if="joined && room?.sharing"
          :key="room.sharing.revision + room.sharing.until"
          :room="room"
          @changed="onSharingChanged"
        />
        <section
          v-if="joined && room?.sharing_confirmed !== false"
          class="card co-study-controls"
          aria-label="房间专注"
        >
          <div class="room-focus-heading">
            <strong>{{
              timer.current
                ? timer.isPaused
                  ? '专注已暂停'
                  : visiting
                    ? '正在一起专注'
                    : '个人专注中'
                : visiting
                  ? '正在本房间共学'
                  : '与研友一起学习'
            }}</strong><span v-if="timer.current" class="tnum">{{
              fmtClock(timer.isStopwatch ? timer.elapsedSec : timer.remainingSec)
            }}</span>
          </div>
          <p v-if="studyRoom.notice" role="status">{{ studyRoom.notice }}</p>
          <p v-if="visiting">离开共学会停止在本房间同步状态，保留固定席位和个人计时。</p>
          <p v-else-if="studyRoom.mirror">
            共学位置在「{{
              studyRoom.mirror.name
            }}」。在此设备接管后，原设备将停止同步共学状态，个人计时不受影响。
          </p>
          <p v-else>进入共学后在本房间同步状态。隐私模式下，研友只会看到“隐私中”。</p>
          <button
            type="button"
            class="btn btn-outline visit-toggle"
            :disabled="!visiting && sharingUnavailable"
            @click="toggleVisit"
          >
            {{ visitLabel }}
          </button>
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
              {{
                focusStarting
                  ? '正在开始…'
                  : timer.rest
                    ? '休息中'
                    : visiting
                      ? '开始一次专注'
                      : studyRoom.mirror
                        ? '接管并开始专注'
                        : '进入并开始专注'
              }}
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
            确认后仅共享在线与学习状态。错题、题图、解析图、账号密码、AI
            密钥和聊天、个人备注不共享。可随时开启隐私模式。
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
                    :class="{
                      live: !loadError && seat.online && seat.presence?.status === 'focusing',
                    }"
                    :style="{ background: presenceText(seat).color }"
                  ></span>
                  {{ presenceText(seat).label }}
                </div>
                <div v-if="seat.presence?.task_title" class="seat-school">
                  {{ seat.presence.task_title }}
                </div>
                <div v-if="seat.week_sec != null" class="seat-school">
                  本周 {{ fmtSec(seat.week_sec) }}
                </div>
                <div v-if="seat.history" class="seat-school">
                  {{ seat.history.from }} 至 {{ seat.history.to }} · {{ fmtSec(seat.history.sec) }}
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
        <template v-else-if="joined && room?.room_type === 'av_room' && room?.media_mode === 'sfu'">
          <RoomSfuMedia v-if="sfuAvailable" :key="`sfu-${room.id}`" :room-id="room.id" />
          <p v-else class="card" role="status">SFU 未部署，音视频暂不可用。</p>
        </template>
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
                <button
                  v-if="
                    room.transfer_revision != null &&
                    room.sharing_confirmed &&
                    !transfer &&
                    member.role === 'member'
                  "
                  class="btn btn-outline"
                  :disabled="transferring || !!loadError"
                  @click="handleTransfer('offer', member)"
                >
                  转让房主
                </button>
                <button class="btn btn-outline" @click="kick(member)">移出成员</button>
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
                <option value="sfu" :disabled="!sfuAvailable">
                  25 人 · SFU（LiveKit{{ sfuAvailable ? '' : '，未部署' }}）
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
.room-focus-heading .tnum {
  font-size: 24px;
  font-weight: 800;
  color: var(--primary);
}
.co-study-controls p {
  font-size: 12px;
  color: var(--sub);
  margin: 6px 0 12px;
}
.visit-toggle {
  width: 100%;
  margin-bottom: 8px;
}
.room-focus-start {
  display: flex;
  gap: 8px;
}
.room-focus-start > * {
  flex: 1;
  min-width: 0;
}
.room-focus-start select {
  border: 1px solid var(--line);
  background: var(--glass);
  border-radius: 12px;
  padding: 8px;
  font-size: 14px;
  color: var(--ink);
}
.co-study-controls {
  grid-column: 1/-1;
  margin-top: 12px;
}
.transfer-card {
  grid-column: 1/-1;
  margin-top: 12px;
  overflow-wrap: anywhere;
}
.transfer-card p {
  margin: 6px 0 10px;
  font-size: 14px;
  color: var(--sub);
}
.transfer-card > div {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}
.manage-members > div > span {
  flex: 1 1 70px;
  overflow-wrap: anywhere;
}
.manage-members > div {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 12px;
  align-items: center;
  padding: 8px 0;
  border-bottom: 1px solid var(--line);
}
.manage-members h3 {
  font-size: 16px;
}

.room-secondary-tabs {
  display: flex;
  gap: 8px;
  margin-top: 20px;
  grid-column: 1/-1;
}
.room-secondary-tabs button {
  flex: 1;
  padding: 12px 8px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: var(--glass);
  color: var(--sub);
  font-size: 14px;
}
.room-secondary-tabs button.on {
  background: var(--primary-grad);
  color: #fff;
}
.room-layout .sync-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.room-layout .sync-bar .btn-primary {
  flex: 1;
  min-width: 160px;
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
  border: 2px solid #fff;
}
.room-head {
  background: linear-gradient(150deg, #4f46e5, #312e81 65%);
  border-radius: var(--radius);
  padding: 16px;
  color: #fff;
  box-shadow: 0 10px 24px rgba(49, 46, 129, 0.22);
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
  background: rgba(255, 255, 255, 0.14);
  border: 1px solid rgba(255, 255, 255, 0.2);
  display: flex;
  align-items: center;
  justify-content: center;
}
.room-name {
  font-size: 20px;
  font-weight: 800;
}
.full-banner {
  margin-top: 8px;
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 8px 16px;
  border-radius: 8px;
  background: #fff7ed;
  color: #92400e;
}
.fb-title {
  font-size: 14px;
  font-weight: 800;
}
.fb-sub {
  font-size: 14px;
  line-height: 1.6;
  margin-top: 4px;
}
.join-btn {
  margin-left: auto;
  align-self: center;
  flex-shrink: 0;
  border: none;
  border-radius: 8px;
  background: #b45309;
  color: #fff;
  font-size: 14px;
  font-weight: 600;
  padding: 8px 16px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  cursor: pointer;
}
.nav .back {
  border: none;
  background: rgba(255, 255, 255, 0.72);
  width: 40px;
  height: 40px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--sub);
  cursor: pointer;
  box-shadow: var(--shadow-soft);
}
.switch-btn {
  margin-left: auto;
  border: 1px solid rgba(79, 70, 229, 0.14);
  background: rgba(255, 255, 255, 0.72);
  color: var(--sub);
  border-radius: 8px;
  padding: 8px 16px;
  font-size: 14px;
  cursor: pointer;
}
.room-code {
  margin-top: 4px;
  border: 1px solid rgba(255, 255, 255, 0.28);
  background: rgba(255, 255, 255, 0.14);
  color: #fff;
  border-radius: 8px;
  padding: 4px 8px;
  font-size: 14px;
  font-weight: 700;
  letter-spacing: 0.5px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  cursor: pointer;
}
.room-private {
  font-size: 12px;
  line-height: 20px;
  color: rgba(255, 255, 255, 0.8);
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
  border-top: 1px solid rgba(255, 255, 255, 0.14);
}
.room-stat > div {
  flex: 1;
  text-align: center;
}
.rs-num {
  font-size: 20px;
  font-weight: 800;
}
.rs-label {
  font-size: 14px;
  color: rgba(255, 255, 255, 0.68);
  margin-top: 4px;
}
.room-stat > .rs-line {
  flex: 0 0 1px;
  width: 1px;
  height: 30px;
  align-self: center;
  background: rgba(255, 255, 255, 0.2);
}

.seat-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  margin-top: 16px;
}
.seat-card {
  background: var(--card);
  border: 1px solid rgba(255, 255, 255, 0.85);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
  min-height: 132px;
}
.seat-card.me,
.seat-card.filled {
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
  background: #fff;
  border: 2px solid #fff;
  box-shadow: 0 0 0 2px var(--primary);
  flex-shrink: 0;
}
.seat-info {
  display: contents;
}
.seat-name {
  font-size: 14px;
  font-weight: 800;
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
}
.seat-no {
  font-size: 11px;
  font-weight: 700;
  background: rgba(79, 70, 229, 0.08);
  color: var(--faint);
  border-radius: 4px;
  padding: 1px 5px;
}
.seat-name {
  grid-column: 2;
  min-width: 0;
  overflow-wrap: anywhere;
}
.me-tag {
  font-size: 12px;
  background: var(--primary-grad);
  color: #fff;
  border-radius: 6px;
  padding: 2px 8px;
  font-weight: 600;
}
.admin-tag {
  font-size: 12px;
  background: rgba(245, 158, 11, 0.12);
  color: var(--accent-deep);
  border-radius: 6px;
  padding: 2px 8px;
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
  color: var(--sub);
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
  font-weight: 700;
  color: var(--primary);
}
.seat-card {
  position: relative;
}
.kick-btn {
  position: absolute;
  right: 8px;
  bottom: 8px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.9);
  color: var(--faint);
  width: 24px;
  height: 24px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
.switch-btn.gear {
  margin-left: auto;
  width: 32px;
  height: 32px;
  padding: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}
.switch-btn.gear + .switch-btn {
  margin-left: 8px;
}
.vis-row {
  display: flex;
  gap: 8px;
}
.vis-row button {
  flex: 1;
  height: 40px;
  border: 1px solid rgba(79, 70, 229, 0.16);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.8);
  color: var(--sub);
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition:
    background 0.24s ease,
    color 0.24s ease;
}
.vis-row button.on {
  border-color: transparent;
  background: var(--primary-grad);
  color: #fff;
}
.seat-card.empty {
  border: 1px dashed rgba(79, 70, 229, 0.22);
  box-shadow: none;
  background: rgba(255, 255, 255, 0.5);
  backdrop-filter: none;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 16px;
}
.seat-empty-ic {
  color: #c3c8dd;
  margin-bottom: 8px;
}
.seat-empty-txt {
  font-size: 14px;
  font-weight: 700;
  color: var(--faint);
}
.seat-empty-sub {
  font-size: 14px;
  color: var(--faint);
  margin-top: 4px;
}

.rank-card,
.goal-wall,
.msg-card {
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
  font-weight: 700;
}
.rank-tabs {
  display: flex;
  background: rgba(79, 70, 229, 0.06);
  border-radius: 8px;
  padding: 4px;
}
.rank-tabs button {
  border: none;
  background: transparent;
  padding: 4px 8px;
  border-radius: 6px;
  font-size: 14px;
  color: var(--sub);
  cursor: pointer;
}
.rank-tabs button.on {
  background: #fff;
  color: var(--primary);
  font-weight: 700;
  box-shadow: var(--shadow-soft);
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
  background: rgba(79, 70, 229, 0.08);
  color: var(--faint);
  font-size: 14px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.rank-no.top {
  background: var(--primary-grad);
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
.rank-bar {
  flex: 1;
  height: 8px;
  background: rgba(79, 70, 229, 0.08);
  border-radius: 999px;
  overflow: hidden;
}
.rank-bar i {
  display: block;
  height: 100%;
  background: var(--primary-grad);
  border-radius: 999px;
}
.rank-sec {
  font-size: 14px;
  font-weight: 700;
  color: var(--primary);
  width: 52px;
  text-align: right;
}
.rank-empty {
  text-align: center;
  color: var(--faint);
  font-size: 14px;
  padding: 16px 0;
}

.link-btn {
  border: none;
  background: none;
  color: var(--primary);
  font-size: 14px;
  cursor: pointer;
}
.goal-row {
  display: flex;
  gap: 8px;
  padding: 8px 0;
  border-bottom: 1px solid var(--line);
}
.goal-row:last-child {
  border-bottom: none;
}
.g-avatar {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  object-fit: cover;
  background: rgba(79, 70, 229, 0.08);
  flex-shrink: 0;
}
.g-meta {
  flex: 1;
  min-width: 0;
}
.g-name {
  font-size: 14px;
  font-weight: 700;
}
.g-target {
  font-size: 14px;
  color: var(--sub);
  margin-top: 2px;
}
.g-score {
  color: var(--faint);
  margin-left: 8px;
}
.g-words {
  font-size: 14px;
  color: var(--accent-deep);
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
  background: rgba(79, 70, 229, 0.06);
  border-radius: 12px;
  padding: 8px 16px;
}
.msg.mine .msg-bubble {
  background: rgba(79, 70, 229, 0.14);
}
.msg-meta {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 14px;
  color: var(--faint);
}
.msg-del {
  border: none;
  background: none;
  color: var(--faint);
  cursor: pointer;
  padding: 0;
  display: flex;
}
.msg-content {
  font-size: 14px;
  color: var(--ink);
  margin-top: 4px;
  line-height: 1.6;
  word-break: break-word;
}
.msg-input {
  display: flex;
  gap: 8px;
}
.msg-input input {
  flex: 1;
  height: 40px;
  border: 1px solid rgba(79, 70, 229, 0.16);
  border-radius: 999px;
  padding: 0 16px;
  font-size: 14px;
  background: rgba(255, 255, 255, 0.9);
  transition:
    border-color 0.24s ease,
    box-shadow 0.24s ease;
}
.msg-input input:focus {
  outline: none;
  border-color: rgba(79, 70, 229, 0.5);
  box-shadow: 0 0 0 3px rgba(79, 70, 229, 0.12);
}
.msg-input button {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  border: none;
  background: var(--primary-grad);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
  box-shadow: 0 6px 16px rgba(79, 70, 229, 0.24);
}

.mask {
  position: fixed;
  inset: 0;
  background: rgba(30, 27, 75, 0.45);
  display: flex;
  align-items: flex-end;
  justify-content: center;
  z-index: 150;
}
.sheet {
  width: 100%;
  max-width: 520px;
  background: #fff;
  border-radius: 24px 24px 0 0;
  padding: 24px 16px calc(24px + env(safe-area-inset-bottom));
  max-height: 86vh;
  overflow-y: auto;
}
.sheet-title {
  font-size: 20px;
  font-weight: 800;
  text-align: center;
  margin-bottom: 16px;
}
.sf {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-bottom: 16px;
}
.sf span {
  font-size: 14px;
  color: var(--sub);
}
.manage-type-hint {
  font-size: 14px;
  line-height: 1.6;
  color: var(--sub);
  margin: 0 0 16px;
}
.manage-footer {
  display: flex;
  gap: 8px;
}
.manage-footer .btn {
  flex: 1;
}
.sf input,
.sf select {
  height: 44px;
  border: 1px solid rgba(79, 70, 229, 0.16);
  border-radius: 8px;
  padding: 0 16px;
  font-size: 14px;
  background: rgba(255, 255, 255, 0.9);
}
.sf input:focus,
.sf select:focus {
  outline: none;
  border-color: rgba(79, 70, 229, 0.5);
  box-shadow: 0 0 0 3px rgba(79, 70, 229, 0.12);
}

/* 私密房：房间码 / 入房申请 */
.apply-card {
  margin-top: 16px;
  padding: 16px;
}
.ac-title {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 14px;
  font-weight: 700;
}
.ac-code-row {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}
.ac-code-row input {
  flex: 1;
  height: 40px;
  border: 1px solid rgba(79, 70, 229, 0.16);
  border-radius: 8px;
  padding: 0 16px;
  font-size: 14px;
  background: rgba(255, 255, 255, 0.9);
  letter-spacing: 2px;
  min-width: 0;
}
.ac-code-row input:focus {
  outline: none;
  border-color: rgba(79, 70, 229, 0.5);
  box-shadow: 0 0 0 3px rgba(79, 70, 229, 0.12);
}
.cc-btn {
  border: none;
  background: var(--primary-grad);
  color: #fff;
  border-radius: 8px;
  padding: 0 16px;
  font-size: 14px;
  font-weight: 700;
  cursor: pointer;
  box-shadow: 0 6px 16px rgba(79, 70, 229, 0.2);
}
.ac-divider {
  height: 1px;
  background: var(--line);
  margin: 16px 0;
}
.apply-card textarea {
  width: 100%;
  margin-top: 8px;
  border: 1px solid rgba(79, 70, 229, 0.16);
  border-radius: 8px;
  padding: 8px 16px;
  font-size: 14px;
  font-family: inherit;
  resize: vertical;
  background: rgba(255, 255, 255, 0.9);
  box-sizing: border-box;
}
.apply-card textarea:focus {
  outline: none;
  border-color: rgba(79, 70, 229, 0.5);
  box-shadow: 0 0 0 3px rgba(79, 70, 229, 0.12);
}
.ac-pending {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
  font-size: 14px;
  color: #92400e;
  background: #fff7ed;
  border-radius: 8px;
  padding: 8px 16px;
}
.ac-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--accent);
  flex-shrink: 0;
}
.ac-quote {
  margin-top: 8px;
  font-size: 14px;
  color: var(--sub);
}
.ac-reject {
  margin-top: 8px;
  font-size: 14px;
  color: var(--red);
}

/* 房主待审列表 */
.am-box {
  background: rgba(79, 70, 229, 0.04);
  border-radius: 12px;
  padding: 16px;
  margin-bottom: 16px;
}
.am-head {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 14px;
  font-weight: 700;
}
.am-count {
  background: var(--primary-grad);
  color: #fff;
  border-radius: 999px;
  font-size: 12px;
  padding: 2px 8px;
}
.am-empty {
  font-size: 14px;
  color: var(--faint);
  margin-top: 8px;
}
.am-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 0;
  border-bottom: 1px solid var(--line);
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
  font-weight: 700;
  display: flex;
  align-items: baseline;
  gap: 4px;
}
.am-time {
  font-size: 14px;
  color: var(--faint);
  font-weight: 400;
}
.am-school {
  font-size: 14px;
  color: var(--sub);
  margin-top: 2px;
}
.am-msg {
  font-size: 14px;
  color: var(--sub);
  margin-top: 2px;
  word-break: break-word;
}
.am-btn {
  border: none;
  border-radius: 8px;
  font-size: 14px;
  font-weight: 600;
  padding: 8px 12px;
  cursor: pointer;
  flex-shrink: 0;
}
.am-btn.ok {
  background: var(--primary-grad);
  color: #fff;
}
.am-btn.no {
  background: #fff;
  color: var(--sub);
  border: 1px solid var(--line);
}
.am-btn:disabled {
  opacity: 0.6;
  cursor: default;
}

/* 加载骨架 / 同步失败 */
.page-skeleton {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.sk-head {
  background: var(--card);
  border: 1px solid rgba(255, 255, 255, 0.85);
  border-radius: var(--radius);
  padding: 16px;
  display: flex;
  gap: 8px;
  align-items: center;
  box-shadow: var(--shadow);
}
.sk-ic {
  width: 44px;
  height: 44px;
  border-radius: 12px;
  background: rgba(79, 70, 229, 0.1);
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
  background: rgba(79, 70, 229, 0.08);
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
  border-radius: var(--radius);
  background: rgba(255, 255, 255, 0.7);
  border: 1px solid rgba(255, 255, 255, 0.85);
}
.sk-block {
  background: var(--card);
  border: 1px solid rgba(255, 255, 255, 0.85);
  border-radius: var(--radius);
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.page-skeleton i {
  animation: sk-breathe 1.6s ease-in-out infinite;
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
  .page-skeleton i {
    animation: none;
  }
}

.load-error {
  margin-top: 8px;
  padding: 24px 16px;
  text-align: center;
}
.le-title {
  font-size: 14px;
  font-weight: 800;
}
.le-sub {
  font-size: 14px;
  color: var(--sub);
  line-height: 1.6;
  margin: 8px 0 16px;
}
.sync-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
  padding: 8px 16px;
  border-radius: 8px;
  background: rgba(245, 158, 11, 0.1);
  color: var(--accent-deep);
  font-size: 14px;
}
.sync-bar span {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.sync-bar button {
  border: none;
  background: none;
  color: var(--primary);
  font-size: 14px;
  font-weight: 700;
  cursor: pointer;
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
  background: var(--primary-grad);
  color: #fff;
  font-size: 14px;
  font-weight: 600;
  padding: 4px 12px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  cursor: pointer;
  box-shadow: 0 6px 16px rgba(79, 70, 229, 0.28);
  transition: transform 0.2s ease;
}
.msg-new:active {
  transform: translateX(-50%) scale(0.96);
}
.msg-input button:disabled {
  opacity: 0.45;
  cursor: default;
  box-shadow: none;
}

/* 排行榜高亮自己 */
.rank-name {
  width: 64px;
}
.rank-row.me {
  background: rgba(79, 70, 229, 0.05);
  border-radius: 8px;
  padding-left: 8px;
  padding-right: 8px;
}
.rank-me-tag {
  font-style: normal;
  font-size: 12px;
  background: rgba(79, 70, 229, 0.12);
  color: var(--primary);
  border-radius: 4px;
  padding: 0 4px;
  margin-left: 2px;
}

/* 专注中的状态点轻微呼吸，表示实时同步中；关闭动画偏好时静止 */
.state-dot.live {
  animation: dot-breathe 2.4s ease-in-out infinite;
}
@keyframes dot-breathe {
  0%,
  100% {
    box-shadow: 0 0 0 0 rgba(16, 185, 129, 0.32);
  }
  50% {
    box-shadow: 0 0 0 4px rgba(16, 185, 129, 0);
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
  .room-head {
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
  .room-secondary-tabs {
    order: -1;
    position: sticky;
    top: 8px;
    z-index: 18;
    gap: 6px;
    margin: 2px 0 0;
    padding: 5px;
    border-radius: 14px;
    background: rgba(255, 255, 255, 0.82);
    backdrop-filter: blur(12px);
    box-shadow: var(--shadow-soft);
  }
  .room-secondary-tabs button {
    padding: 9px 6px;
    border-radius: 10px;
    font-size: 13px;
    border: none;
  }
  .co-study-controls {
    margin-top: 0;
    padding: 14px;
  }
  .room-focus-heading strong {
    font-size: 15px;
  }
  .room-focus-heading .tnum {
    font-size: 21px;
  }
  .co-study-controls p {
    margin-bottom: 10px;
  }
  .seat-grid {
    gap: 8px;
    margin-top: 0;
  }
  .seat-card {
    min-height: 112px;
    border-radius: 16px;
  }
  .seat-card.me,
  .seat-card.filled {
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
  .full-banner,
  .apply-card {
    border-radius: 14px;
  }
  .rank-card,
  .goal-wall,
  .msg-card {
    margin-top: 0;
  }
}
</style>

<style scoped>
/* R2: preserve existing business events, permissions and data. */
.ub-r2 {
  min-width: 0;
}
.ub-r2 :is(a, button, input, textarea, select, [tabindex]):focus-visible {
  outline: 2px solid var(--primary, #2866d2);
  outline-offset: 3px;
}
.ub-r2 .tnum {
  font-variant-numeric: tabular-nums;
}
.ub-r2 :is(.btn, .primary, .ghost):active:not(:disabled) {
  transform: scale(0.98);
}
@keyframes ub-local-in {
  from {
    opacity: 0.5;
    transform: translateY(4px);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
@media (prefers-reduced-motion: reduce) {
  .ub-r2 :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}
.ub-r2 .room-head {
  border: 1px solid var(--line);
  border-radius: 18px;
}
.ub-r2 .room-stat {
  font-variant-numeric: tabular-nums;
}
.ub-r2 .rs-num {
  font-weight: 650;
  letter-spacing: -0.04em;
}
.ub-r2 .seat-card {
  min-width: 0;
  border-radius: 14px;
  transition:
    background 0.25s,
    border-color 0.25s;
}
.ub-r2 .seat-card.me {
  border-color: var(--primary);
}
.ub-r2 .seat-name {
  overflow-wrap: anywhere;
}
.ub-r2 .state-dot {
  flex-shrink: 0;
}
.ub-r2 .state-dot.live {
  animation: ub-presence 2.4s ease-out infinite;
}
@keyframes ub-presence {
  0%,
  100% {
    box-shadow: 0 0 0 0 #269b8200;
  }
  45% {
    box-shadow: 0 0 0 5px #269b8220;
  }
}
.ub-r2 .sharing-consent {
  border: 1px solid var(--line);
  border-radius: 13px;
}
.ub-r2 .room-focus-start {
  min-height: 44px;
}
@media (max-width: 520px) {
  .ub-r2 .seat-grid {
    gap: 7px;
  }
  .ub-r2 .seat-identity {
    min-width: 0;
  }
  .ub-r2 .seat-card {
    padding-inline: 8px;
  }
}
</style>
