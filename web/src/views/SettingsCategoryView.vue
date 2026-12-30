<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import {
  ChevronRight,
  Pencil,
  Target,
  Clock3,
  Bell,
  NotebookPen,
  Sparkles,
  Trash2,
  Info,
  Check,
  ListChecks,
  Download,
  Camera,
  LogOut,
  ShieldCheck,
  FileText,
  BookMarked,
  Crown,
  ClipboardCheck,
  Shapes,
  BookOpen,
  Star,
  MessagesSquare,
  MessageSquare,
  School,
  RefreshCw,
  EyeOff,
  HardDrive,
  Archive,
} from 'lucide-vue-next'
import { useTimerStore } from '../stores/timer'
import { useAppStore } from '../stores/app'
import { useAuthStore } from '../stores/auth'
import { useProfileStore } from '../stores/profile'
import { useNotificationsStore } from '../stores/notifications'
import { SCHOOL_MAP } from '../data/schools'
import { fmtDate } from '../utils/time'
import { FIGURES, FIGURE_MAP } from '../data/figures'
import {
  db,
  currentKey,
  activeAccountId,
  localAccountScope,
  readCurrentRaw,
  writeCurrentRaw,
} from '../db'
import {
  syncNow,
  inspectLocalCopies,
  inspectRejectedProfile,
  inspectRejectedPreferences,
  inspectRejectedDates,
  enqueueDelete,
  pauseSyncForAccountSwitch,
  resumeSyncAfterAccountSwitch,
} from '../sync/engine'
import { reclaimPreview } from '../utils/imageReclaim'
import { buildBackup } from '../utils/backup'
import { previewBackup, restoreBackup } from '../utils/restore'
import { fmtMinutes, todayKey } from '../utils/date'
import { authApi, publicApi, attachmentApi, messageApi } from '../api'
import { useSchoolsStore } from '../stores/schools'
import BlobImage from '../components/BlobImage.vue'
import ProfileCard from '../components/ProfileCard.vue'
import PendingDateRepair from '../components/PendingDateRepair.vue'
import PendingPreferencesRepair from '../components/PendingPreferencesRepair.vue'
import PendingProfileRepair from '../components/PendingProfileRepair.vue'
import { deferredCount, reopenConflicts } from '../composables/conflictReview'
import LocalTaskCopies from '../components/LocalTaskCopies.vue'
import { useLearningSettingsStore } from '../stores/learningSettings'
import { useDailyGoalMinutes } from '../composables/useStudyGoal'
import { useToast } from '../composables/useToast'
import { askConfirm } from '../composables/useConfirm'
import { onboardingEntryHint, shouldShowOnboardingEntry } from '../utils/onboarding'
import { useNotificationPreference } from '../composables/useNotificationPreference'

const router = useRouter()
const route = useRoute()
const category = computed(() => route.params.category || 'account')
const categoryNames = {
  learning: '学习设置',
  content: '学习内容',
  account: '账号与会员',
  group: '一起学',
  data: '数据与关于',
}
const timer = useTimerStore()
const app = useAppStore()
const auth = useAuthStore()
const profile = useProfileStore()
const { toggle: toggleNotify, busy: notifyBusy } = useNotificationPreference()
const learningSettings = useLearningSettingsStore()
const phoneAvailable = ref(false)
onMounted(async () => {
  try {
    phoneAvailable.value =
      (await publicApi.config()).enabled_auth_channels?.includes('phone') || false
  } catch {
    /* Closed by default. */
  }
})
onMounted(() => learningSettings.load(true).catch(() => {}))
async function toggleBullets() {
  try {
    await learningSettings.save({ bulletEnabled: !learningSettings.value.bulletEnabled })
  } catch (e) {
    toast(e.message || '设置保存失败')
  }
}
const { toast } = useToast()

const sheetType = ref(null)
const nickDraft = ref(app.nickname)
const signatureDraft = ref('')
const figureDraft = ref('figure-1')
const notifications = useNotificationsStore()
const unread = computed(() => notifications.unread)
// 账号设置保留手动打开引导或指引的入口。
const onboardingHint = computed(() => onboardingEntryHint(auth.user))
const showOnboardingEntry = computed(() => shouldShowOnboardingEntry(auth.user))
const uploading = ref(false)
const fileInput = ref(null)
const showLegal = ref(false)
const legal = ref(null)
const legalTab = ref('terms')
const syncing = ref(false)
const lastSyncAt = ref(0)
const backupInput = ref(null)
const restorePreview = ref(null)
const overwriteBackup = ref(false)
const restoring = ref(false)
const deleteCloudRecords = ref(false)
const savingSheet = ref(false)
const clearing = ref(false)
let clearScope, previewScope
let dataGeneration = 0
let fileSelection = 0

// 预览、清空选项及其异步操作只属于打开它们的页面、会话和本地库。
function captureDataScope() {
  const scope = localAccountScope()
  const owner = auth.user?.id
  const generation = dataGeneration
  const isCurrent = () =>
    generation === dataGeneration &&
    !auth.activatingAccount &&
    owner === auth.user?.id &&
    activeAccountId() === (Number(owner) || null) &&
    scope.isCurrent()
  return {
    db: scope.db,
    isCurrent,
    assertCurrent() {
      if (!isCurrent()) throw new Error('账号或页面已切换，请重新操作')
    },
  }
}

function resetDataActions() {
  resetStorage()
  dataGeneration++
  fileSelection++
  clearScope = previewScope = null
  restorePreview.value = null
  overwriteBackup.value = deleteCloudRecords.value = false
  clearing.value = restoring.value = syncing.value = false
  lastSyncAt.value = 0
  sheetType.value = null
}
watch(
  [() => auth.user?.id, () => auth.sessionGeneration, () => auth.activatingAccount, category],
  resetDataActions,
  { flush: 'sync' },
)
onBeforeUnmount(resetDataActions)

const backupLimit = 100 * 1024 * 1024
async function readBackup(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file || restoring.value) return
  const scope = captureDataScope()
  const selection = ++fileSelection
  restorePreview.value = null
  try {
    if (file.size > backupLimit) throw new Error('备份文件不能超过100MB')
    const contents = await file.text()
    if (selection !== fileSelection || !scope.isCurrent()) return
    const backup = JSON.parse(contents)
    const counts = await previewBackup(backup, scope)
    if (selection !== fileSelection || !scope.isCurrent()) return
    previewScope = scope
    restorePreview.value = { backup, counts }
    overwriteBackup.value = false
  } catch (error) {
    if (selection === fileSelection && scope.isCurrent()) toast(error.message || '备份文件读取失败')
  }
}
async function importBackup() {
  const scope = previewScope
  if (restoring.value || !restorePreview.value || !scope?.isCurrent()) return
  const { backup } = restorePreview.value
  const overwrite = overwriteBackup.value
  let committed = false
  restoring.value = true
  try {
    await pauseSyncForAccountSwitch()
    scope.assertCurrent()
    const result = await restoreBackup(backup, { overwrite, scope })
    committed = true
    scope.assertCurrent()
    restorePreview.value = null
    const modules = await Promise.all([
      import('../stores/subjects'),
      import('../stores/tasks'),
      import('../stores/mistakes'),
      import('../stores/learningSettings'),
      import('../stores/timeNodes'),
    ])
    scope.assertCurrent()
    const ss = modules[0].useSubjectsStore()
    ss.loaded = false
    await ss.load()
    scope.assertCurrent()
    const ts = modules[1].useTasksStore()
    ts.loaded = false
    await ts.load()
    scope.assertCurrent()
    await modules[2].useMistakesStore().load(true)
    scope.assertCurrent()
    await modules[3].useLearningSettingsStore().load(true)
    scope.assertCurrent()
    const [sessions, nodes] = await Promise.all([
      scope.db.sessions.toArray(),
      scope.db.timeNodes.toArray(),
    ])
    scope.assertCurrent()
    timer.sessions = sessions
    modules[4].useTimeNodesStore().list = nodes
    await profile.load(true)
    scope.assertCurrent()
    toast(`已恢复${result.imported}条，跳过${result.skipped}条重复记录`)
  } catch (error) {
    if (scope.isCurrent())
      toast(committed ? '备份已写入，请刷新页面查看' : error.message || '恢复失败，数据未写入')
  } finally {
    if (previewScope === scope) restoring.value = false
    resumeSyncAfterAccountSwitch()
  }
}

const lastSyncText = computed(() => {
  if (!lastSyncAt.value) return '离线优先'
  const d = new Date(lastSyncAt.value)
  const hh = String(d.getHours()).padStart(2, '0')
  const mm = String(d.getMinutes()).padStart(2, '0')
  return `最近 ${hh}:${mm}`
})

async function manualSync() {
  if (syncing.value) return
  const scope = captureDataScope()
  if (!scope.isCurrent()) return
  const { db } = scope
  syncing.value = true
  try {
    const ok = await syncNow()
    scope.assertCurrent()
    const meta = await db.syncMeta.get('lastSyncAt')
    const pending =
      (await db.outbox.count()) +
      (await db.syncMeta.filter((row) => row.key.startsWith('conflict:')).count())
    const rejected = ok === false && pending && (await inspectRejectedProfile(db))
    const preferences = ok === false && pending && (await inspectRejectedPreferences(db))
    const dates = ok === false && pending ? await inspectRejectedDates(db) : []
    const copies = ok === false && pending ? await inspectLocalCopies(db) : []
    const staleImage =
      ok === false && pending && (await db.outbox.filter((item) => item.imageIssue).first())
    scope.assertCurrent()
    lastSyncAt.value = meta?.value || 0
    if (rejected) return toast('个人资料待修正，请在本页核对')
    if (preferences) return toast('学习偏好待修正，请在本页核对')
    if (dates.length) return toast('有日期待修正，请在本页核对')
    if (copies.length) return toast('同步未完成，仍有多个本机版本需要核对')
    if (staleImage?.retryImages) return toast('本机已保留待补传的错题原图，将自动重试')
    if (staleImage) return toast('有错题图片已失效，请在错题本中替换或移除后再同步')
    if (ok === false) return toast('同步失败，请稍后再试')
    if (ok !== true) return toast('本轮同步尚未完成，请稍后查看')
    toast(pending ? `本轮同步完成，仍有${pending}项待同步或待处理` : '已同步')
  } catch {
    if (scope.isCurrent()) toast('同步失败，请稍后再试')
  } finally {
    if (scope.isCurrent()) syncing.value = false
  }
}

const catalog = useSchoolsStore()
const schoolCatalog = computed(() => catalog.rows)
const imageSpace = ref(null)
const storageBusy = ref(false)
const storageError = ref('')
let storageSession
function resetStorage() {
  storageSession?.controller.abort()
  storageSession = null
  imageSpace.value = null
  storageBusy.value = false
  storageError.value = ''
}
watch(
  sheetType,
  (type) => {
    if (type !== 'storage') resetStorage()
  },
  { flush: 'sync' },
)
function fmtBytes(n) {
  const value = Number(n) || 0
  if (value >= 1024 * 1024) return (value / 1024 / 1024).toFixed(1) + 'MB'
  return Math.round(value / 1024) + 'KB'
}
const schoolChoices = computed(() =>
  schoolCatalog.value.map((row) => ({
    ...SCHOOL_MAP[row.key],
    ...row,
    key: row.key,
    short: row.short || row.name,
    logo: row.logo_key || SCHOOL_MAP[row.key]?.logo || '',
  })),
)
const selectedSchoolKey = computed(() => auth.user?.target_school || '')
const schoolLabel = computed(() => {
  const key = selectedSchoolKey.value
  if (!key) return '尚未选择梦校'
  const saved = schoolCatalog.value.find((row) => row.key === key)
  return saved?.short || saved?.name || SCHOOL_MAP[key]?.short || '梦校资料暂不可用'
})
const avatar = computed(() => auth.user?.avatar_key || '')
const vipUntil = computed(() =>
  auth.user?.vip_permanent ? '历史永久（待确认转期）' : fmtDate(auth.user?.vip_until),
)
const figure = computed(() => FIGURE_MAP[auth.user?.figure_id || 'figure-1'] || FIGURES[0])

const goalMinutes = useDailyGoalMinutes()
const goalDraft = ref(null)
// 资料可能在面板打开后才加载完。未输入时跟随本人目标，输入后保留草稿。
const goalInput = computed({
  get: () => goalDraft.value ?? (goalMinutes.value ? String(goalMinutes.value) : ''),
  set(value) {
    goalDraft.value = value
    goalError.value = false
  },
})
const goalError = ref(false)
const goalLabel = computed(() => {
  if (goalMinutes.value === null) return '目标待设置'
  return goalMinutes.value === 0 ? '休息日' : fmtMinutes(goalMinutes.value)
})
const goals = [
  { min: 120, label: '2 小时' },
  { min: 240, label: '4 小时' },
  { min: 300, label: '5 小时' },
  { min: 480, label: '8 小时' },
  { min: 600, label: '10 小时' },
]

function open(type) {
  if (clearing.value) return
  if (type === 'goal') {
    goalDraft.value = null
    goalError.value = false
  }
  if (type === 'clear') {
    clearScope = captureDataScope()
    deleteCloudRecords.value = false
  }
  if (type === 'nickname' || type === 'profile') {
    nickDraft.value = auth.user?.nickname || app.nickname
    signatureDraft.value = auth.user?.signature || ''
    figureDraft.value = auth.user?.figure_id || 'figure-1'
    sheetType.value = 'profile'
    return
  }
  sheetType.value = type
}
function close() {
  if (clearing.value) return
  sheetType.value = null
}

async function saveProfile() {
  if (savingSheet.value) return
  const name = nickDraft.value.trim()
  if (name.length < 2) return toast('昵称至少 2 个字')
  if (signatureDraft.value.trim().length > 80) return toast('签名最多 80 个字')
  savingSheet.value = true
  try {
    await profile.save({
      nickname: name,
      signature: signatureDraft.value.trim(),
      figure_id: figureDraft.value,
    })
    app.setNickname(name)
    close()
    toast('资料已更新')
  } catch (e) {
    toast(e.message)
  } finally {
    savingSheet.value = false
  }
}

async function pickSchool(key) {
  if (savingSheet.value) return
  savingSheet.value = true
  try {
    await profile.save({ target_school: key })
    app.setDreamSchool(key)
    close()
    toast('梦校已更新')
  } catch (e) {
    toast(e.message)
  } finally {
    savingSheet.value = false
  }
}

function saveGoalDraft() {
  const input = goalInput.value.trim()
  const minutes = Number(input)
  if (!/^\d+$/.test(input) || minutes < 1 || minutes > 1440) {
    goalError.value = true
    return
  }
  return pickGoal(minutes)
}

async function pickGoal(min) {
  if (savingSheet.value) return
  const scope = captureDataScope()
  if (!scope.isCurrent()) return
  savingSheet.value = true
  try {
    await profile.save({ daily_goal_min: min })
    if (!scope.isCurrent()) return
    close()
    toast('每日专注目标已更新')
  } catch (e) {
    if (scope.isCurrent()) toast(e.message)
  } finally {
    savingSheet.value = false
  }
}

function pickAvatar() {
  fileInput.value?.click()
}
async function onAvatarChange(e) {
  const file = e.target.files?.[0]
  if (!file) return
  uploading.value = true
  try {
    await attachmentApi.uploadAvatar(file)
    await auth.fetchMe()
    toast('头像已更新')
  } catch (err) {
    toast(err.message || '头像上传失败')
  } finally {
    uploading.value = false
    if (fileInput.value) fileInput.value.value = ''
  }
}

async function logout() {
  // 各账号使用独立本地库，登出后切换到游客库，未同步数据仍保留在原账号库
  if ((await auth.logout()) !== false) router.replace('/login')
}

async function switchAccount() {
  if (await askConfirm('退出当前账号并返回登录页？未同步的学习数据会保留在当前账号的本机存储。'))
    await logout()
}

async function openLegal(tab) {
  legalTab.value = tab
  if (!legal.value) {
    try {
      legal.value = await publicApi.legal()
    } catch {
      legal.value = { terms: '加载失败', privacy: '加载失败' }
    }
  }
  showLegal.value = true
}

async function exportBackup() {
  const scope = captureDataScope()
  if (!scope.isCurrent()) return
  try {
    // yanshi:app 是多个窗口共享的显示缓存，不能据此判断个人资料归属。
    const user = auth.user || {}
    const payload = await buildBackup(scope.db, {
      nickname: user.nickname,
      dreamSchool: user.target_school,
      dailyGoalMin: user.daily_goal_min,
      examDate: user.exam_date,
      notifyEnabled: user.notify_enabled,
      heroCollapsed: app.heroCollapsed,
    })
    if (!scope.isCurrent()) return
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
    const references = payload.mistakes.some((row) =>
      [...row.images, ...row.answerImages].some((image) => !image.startsWith('data:')),
    )
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `研时个人学习备份_${todayKey()}.json`
    a.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
    if (blob.size > backupLimit) return toast('已导出备份，但文件超过100MB，无法直接恢复')
    toast(
      references
        ? '已导出备份。部分图片只有云端引用，若已失效，恢复时图片可能不完整'
        : '已导出个人学习备份，本机题图和解析图已打包',
    )
  } catch {
    if (scope.isCurrent()) toast('导出失败，图片可能无法读取，请重试')
  }
}

async function loadStorage(session) {
  try {
    const summary = await attachmentApi.storage()
    if (!session.current()) return
    const preview = await reclaimPreview(session.db, summary)
    if (session.current()) imageSpace.value = preview
  } catch (error) {
    if (!session.current()) return
    imageSpace.value = null
    storageError.value = error.message || '图片空间读取失败，请重试'
  }
}

async function openStorage() {
  const scope = captureDataScope()
  if (!scope.isCurrent() || !auth.user || auth.awaitingLocalAccount)
    return toast('请先完成账号登录')
  resetStorage()
  sheetType.value = 'storage'
  const controller = new AbortController()
  storageSession = {
    controller,
    db: scope.db,
    current: () => !controller.signal.aborted && scope.isCurrent() && !auth.awaitingLocalAccount,
  }
  await loadStorage(storageSession)
}

async function reclaimImages() {
  const session = storageSession
  const preview = imageSpace.value
  if (storageBusy.value || !session?.current() || !preview?.orphan_count) return
  storageBusy.value = true
  try {
    const confirmed = await askConfirm(
      `确认回收本次清单中的 ${preview.orphan_count} 张图片？仅处理上传超过 ${preview.grace_hours} 小时、复查后仍未引用的本人图片。其他设备未同步的更改无法核对，回收后无法恢复。`,
      { signal: session.controller.signal, danger: true, confirmLabel: '确认回收' },
    )
    if (!confirmed || !session.current()) return
    const latest = await reclaimPreview(session.db, preview)
    if (!session.current()) return
    if (latest.orphan_count) {
      const result = await attachmentApi.reclaim(latest.candidates.map((item) => item.key))
      if (!session.current()) return
      const pending = result.failed ? `，另有 ${result.failed} 张待系统重试，暂未释放空间` : ''
      toast(`已回收 ${result.deleted} 张，释放 ${fmtBytes(result.freed_bytes)}${pending}`)
    } else toast('图片已被本机记录引用，本次未回收')
    await loadStorage(session)
  } catch (error) {
    if (session.current()) toast(error.message || '请重新读取图片清单')
  } finally {
    if (session.current()) storageBusy.value = false
  }
}

async function clearData() {
  const scope = clearScope
  if (clearing.value || sheetType.value !== 'clear' || !scope?.isCurrent()) return
  const { db } = scope
  const deleteCloud = deleteCloudRecords.value
  const timerId = timer.current?.id
  const key = currentKey()
  let committed = false
  clearing.value = true
  try {
    await pauseSyncForAccountSwitch()
    scope.assertCurrent()
    await db.transaction(
      'rw',
      db.sessions,
      db.tasks,
      db.mistakes,
      db.outbox,
      db.syncMeta,
      async () => {
        scope.assertCurrent()
        for (const table of ['sessions', 'tasks', 'mistakes']) {
          for (const row of await db[table].toArray()) {
            scope.assertCurrent()
            if (deleteCloud) await enqueueDelete(table, row.id)
            else {
              const pending = await db.outbox.where('recordId').equals(row.id).first()
              const conflict = await db.syncMeta.get(`conflict:${row.id}`)
              if (row._rev && !pending && !conflict) await db[table].delete(row.id)
            }
          }
        }
        await db.syncMeta.delete('pullCursor')
        scope.assertCurrent()
      },
    )
    committed = true
    scope.assertCurrent()
    sheetType.value = null
    if (
      deleteCloud &&
      timer.current?.id === timerId &&
      JSON.parse(readCurrentRaw(key) || 'null')?.id === timerId
    ) {
      timer.current = null
      timer.rest = null
      timer.saveCycle()
      timer.stopTicker()
      if (timerId) writeCurrentRaw(key, null)
    }
    toast(deleteCloud ? '学习记录已删除，联网后同步删除' : '已清除已同步缓存，未同步内容保留')
    setTimeout(() => {
      if (scope.isCurrent()) location.reload()
    }, 600)
  } catch {
    if (scope.isCurrent())
      toast(committed ? '已清空记录，请刷新页面检查当前计时' : '删除失败，请重试')
  } finally {
    if (clearScope === scope) clearing.value = false
    resumeSyncAfterAccountSwitch()
  }
}

async function togglePrivacy() {
  const next = !auth.user?.is_private_mode
  if (
    next &&
    !(await askConfirm(
      '开启隐私模式后，房间成员将无法查看你的自习状态和额外授权的学习信息。错题和题图始终不对房间成员共享。管理员仍可管理账号，后台不展示学习明细。',
    ))
  )
    return
  try {
    const result = await authApi.updateMe({ is_private_mode: next })
    auth.setUser({
      ...auth.user,
      is_private_mode: result.is_private_mode,
      privacy_mode: result.is_private_mode,
    })
    toast(next ? '隐私模式已开启，组员无法读取你的学习数据' : '已关闭隐私，恢复受邀小组共享')
  } catch (e) {
    toast('隐私设置未生效，请联网后重试：' + e.message)
  }
}

onMounted(() => {
  auth
    .fetchMe()
    .then(() => profile.load(true))
    .catch(() => {})
  if (route.query.edit === 'profile') open('profile')
  catalog.load()
  notifications.refresh()

  if (auth.user) {
    app.setNickname(auth.user.nickname)
    if (auth.user.target_school) app.setDreamSchool(auth.user.target_school)
    app.setDailyGoal(goalMinutes.value)
  }
})
watch(
  [category, () => auth.sessionGeneration, () => auth.activatingAccount],
  async () => {
    if (category.value !== 'data' || auth.activatingAccount) return
    const scope = captureDataScope()
    const meta = await scope.db.syncMeta.get('lastSyncAt').catch(() => null)
    if (scope.isCurrent()) lastSyncAt.value = meta?.value || 0
  },
  { immediate: true },
)
function closeAndManageSchools() {
  close()
  router.push('/schools/manage')
}
</script>

<template>
  <div class="settings-shell" :class="{ 'account-shell': category === 'account' }">
    <input
      :key="auth.sessionGeneration"
      ref="backupInput"
      type="file"
      accept="application/json,.json"
      hidden
      @change="readBackup"
    />
    <div v-if="restorePreview" class="mask" @click.self="!restoring && (restorePreview = null)">
      <div class="sheet">
        <div class="sheet-title">恢复研时备份</div>
        <p class="sheet-sub">
          科目{{ restorePreview.counts.subjects }}条、专注{{
            restorePreview.counts.sessions
          }}条、任务{{ restorePreview.counts.tasks }}条、错题{{
            restorePreview.counts.mistakes
          }}条、时间节点{{ restorePreview.counts.timeNodes }}条。
        </p>
        <p class="sheet-sub">
          默认保留相同ID的现有记录；云端图片引用需要原账号和对应存储仍可访问。
        </p>
        <label
          ><input v-model="overwriteBackup" type="checkbox" :disabled="restoring" />
          覆盖相同ID记录（保留云端版本校验）</label
        >
        <button class="btn btn-primary btn-block mt16" :disabled="restoring" @click="importBackup">
          {{ restoring ? '正在恢复…' : '合并恢复' }}
        </button>
        <button
          class="btn btn-ghost btn-block mt8"
          :disabled="restoring"
          @click="restorePreview = null"
        >
          取消
        </button>
      </div>
    </div>
    <div class="nav">
      <router-link to="/me" class="btn btn-outline">返回我的</router-link>
      <div class="nav-title">{{ categoryNames[category] }}</div>
    </div>

    <div class="page settings-layout" :class="{ 'account-layout': category === 'account' }">
      <!-- 个人卡 -->
      <ProfileCard v-if="category === 'account'" @edit="open('profile')" />

      <section v-if="category === 'learning'" class="group">
        <div class="card menu">
          <button
            class="row"
            role="switch"
            :aria-checked="learningSettings.value.bulletEnabled"
            @click="toggleBullets"
          >
            <span class="row-ic c-gold"><Sparkles :size="18" /></span
            ><span class="row-label">梦校励志寄语</span
            ><span class="row-val">{{
              learningSettings.value.bulletEnabled ? '开启' : '关闭'
            }}</span>
          </button>
          <button type="button" class="row" @click="router.push('/subjects')">
            <span class="row-ic c-purple"><BookMarked :size="18" /></span>
            <span class="row-label">专业方向与科目</span>
            <span class="row-val">自定义 / 归档</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row" @click="open('goal')">
            <span class="row-ic c-orange"><Clock3 :size="18" /></span>
            <span class="row-label">每日专注目标</span>
            <span class="row-val">{{ goalLabel }}</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row" @click="router.push('/settings/learning')">
            <span class="row-ic c-orange"><Clock3 :size="18" /></span>
            <span class="row-label">专注与休息设置</span
            ><ChevronRight :size="17" class="row-arrow" />
          </button>
          <button
            type="button"
            class="row"
            role="switch"
            :disabled="notifyBusy"
            :aria-checked="app.notifyEnabled"
            @click="toggleNotify"
          >
            <span class="row-ic c-purple"><Bell :size="18" /></span>
            <span class="row-label">到点浏览器通知</span>
            <span class="switch" :class="{ on: app.notifyEnabled }"
              ><span class="knob"></span
            ></span>
          </button>
        </div>
      </section>
      <section v-if="category === 'content'" class="group">
        <div class="card menu">
          <button type="button" class="row" @click="open('school')">
            <span class="row-ic c-blue"><Target :size="18" /></span>
            <span class="row-label">我的梦校</span>
            <span class="row-val">{{ schoolLabel }}</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button class="row" @click="router.push('/schools/manage')">
            <span class="row-ic c-purple"><School :size="18" /></span
            ><span class="row-label">梦校管理</span><span class="row-val">新增 / 相册 / 排序</span
            ><ChevronRight :size="17" class="row-arrow" />
          </button>
          <button class="row" @click="router.push('/settings/time-nodes')">
            <span class="row-ic c-blue"><Clock3 :size="18" /></span
            ><span class="row-label">时间节点与专属寄语</span
            ><ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row" @click="router.push('/tasks')">
            <span class="row-ic c-blue"><ListChecks :size="18" /></span>
            <span class="row-label">任务清单</span>
            <span class="row-val">计划 / 验收</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row" @click="router.push('/mistakes')">
            <span class="row-ic c-red"><NotebookPen :size="18" /></span>
            <span class="row-label">错题本</span>
            <span class="row-val">艾宾浩斯复习</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row" @click="router.push('/error-types')">
            <span class="row-ic c-purple"><Shapes :size="18" /></span>
            <span class="row-label">错误类型管理</span>
            <span class="row-val">自定义 / 增删改</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row" @click="router.push('/resources')">
            <span class="row-ic c-blue"><BookOpen :size="18" /></span>
            <span class="row-label">资料库</span>
            <span class="row-val">{{ auth.isVip ? '可发布' : 'VIP 可发布' }}</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row" @click="router.push('/resources?tab=fav')">
            <span class="row-ic c-gold"><Star :size="18" /></span>
            <span class="row-label">我的收藏</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row" @click="router.push('/posts')">
            <span class="row-ic c-blue"><MessageSquare :size="18" /></span>
            <span class="row-label">研友动态</span>
            <span class="row-val">发帖 · 评论</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row" @click="router.push('/dream-wall')">
            <span class="row-ic c-purple"><School :size="18" /></span>
            <span class="row-label">梦校墙</span>
            <span class="row-val">自定义院校 / 多图相册</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
        </div>
      </section>
      <section v-if="category === 'account'" class="group">
        <div class="card menu">
          <button class="row" @click="open('profile')">
            <span class="row-label">编辑个人资料</span><ChevronRight :size="17" />
          </button>
          <button type="button" class="row" @click="router.push('/ai')">
            <span class="row-ic c-ink"><Sparkles :size="18" /></span>
            <span class="row-label">AI 助教</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row" @click="router.push('/messages')">
            <span class="row-ic c-purple"><MessagesSquare :size="18" /></span>
            <span class="row-label">消息中心</span>
            <span v-if="unread" class="unread-badge">{{ unread > 99 ? '99+' : unread }}</span>
            <span v-else class="row-val">暂无未读</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row" @click="router.push('/vip')">
            <span class="row-ic c-gold"><Crown :size="18" /></span>
            <span class="row-label">会员中心</span>
            <span class="row-val">{{
              auth.isVip
                ? auth.user?.vip_permanent
                  ? 'VIP · 历史永久（待确认转期）'
                  : `VIP · ${vipUntil} 到期`
                : '未开通'
            }}</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row" @click="router.push('/requests')">
            <span class="row-ic c-blue"><ClipboardCheck :size="18" /></span>
            <span class="row-label">功能申请</span>
            <span class="row-val">提交 / 查看进度</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button
            v-if="showOnboardingEntry"
            type="button"
            class="row onboarding-entry"
            @click="router.push('/onboarding')"
          >
            <span class="row-ic c-ink"><BookOpen :size="18" /></span>
            <span class="row-label">新手引导</span>
            <span class="row-val">{{ onboardingHint }}</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button
            v-if="phoneAvailable || auth.user?.phone"
            type="button"
            class="row"
            @click="router.push('/me/phone')"
          >
            <span class="row-ic c-blue"><ShieldCheck :size="18" /></span
            ><span class="row-label">绑定手机号</span
            ><span class="row-val">{{ auth.user?.phone ? '已绑定' : '未绑定' }}</span
            ><ChevronRight :size="17" />
          </button>
          <button v-if="auth.isAdmin" type="button" class="row" @click="router.push('/admin')">
            <span class="row-ic c-gold"><ShieldCheck :size="18" /></span>
            <span class="row-label">后台管理</span>
            <span class="row-val">邀请码 / 成员 / 公告</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button class="row" @click="router.push('/ai/settings')">
            <span class="row-label">AI 设置与本人密钥</span><ChevronRight :size="17" />
          </button>
          <button type="button" class="row" @click="switchAccount">
            <span class="row-ic c-gray"><LogOut :size="18" /></span
            ><span class="row-label">切换账号</span><ChevronRight :size="17" />
          </button>
        </div>
      </section>
      <section v-if="category === 'group'" class="group">
        <div class="card menu">
          <button class="row" @click="router.push('/rooms')">
            <span class="row-label">进入一起学</span><ChevronRight :size="17" />
          </button>
          <button class="row" @click="router.push('/rooms')">
            <span class="row-ic c-blue"><ClipboardCheck :size="18" /></span
            ><span class="row-label">房间与共享确认</span
            ><ChevronRight :size="17" class="row-arrow" />
          </button>
          <button
            type="button"
            class="row"
            role="switch"
            :aria-checked="!!auth.user?.is_private_mode"
            @click="togglePrivacy"
          >
            <span class="row-ic c-purple"><EyeOff :size="18" /></span>
            <span class="row-label">一起学隐私模式</span>
            <span class="row-val">一键停止全部学习数据共享</span>
            <span class="switch" :class="{ on: auth.user?.is_private_mode }"
              ><span class="knob"></span
            ></span>
          </button>
        </div>
      </section>
      <section v-if="category === 'data'" class="group">
        <PendingProfileRepair
          v-if="auth.user && !auth.activatingAccount && !auth.isSuperAdmin"
          :key="'repair-' + auth.sessionGeneration"
          :capture-scope="captureDataScope"
        />
        <PendingPreferencesRepair
          v-if="auth.user && !auth.activatingAccount && !auth.isSuperAdmin"
          :key="'preferences-' + auth.sessionGeneration"
          :capture-scope="captureDataScope"
        />
        <PendingDateRepair
          v-if="auth.user && !auth.activatingAccount && !auth.isSuperAdmin"
          :key="'dates-' + auth.sessionGeneration"
          :capture-scope="captureDataScope"
        />
        <LocalTaskCopies
          v-if="auth.user && !auth.activatingAccount && !auth.isSuperAdmin"
          :key="auth.sessionGeneration"
          :capture-scope="captureDataScope"
        />
        <div class="card menu">
          <button type="button" class="row" @click="manualSync">
            <span class="row-ic c-blue"><RefreshCw :size="18" /></span>
            <span class="row-label">立即同步</span>
            <span class="row-val">{{ syncing ? '同步中…' : lastSyncText }}</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button
            v-if="auth.user && !auth.activatingAccount && !auth.isSuperAdmin && deferredCount"
            type="button"
            class="row"
            @click="reopenConflicts"
          >
            <span class="row-ic c-blue"><ListChecks :size="18" /></span>
            <span class="row-label">重新核对同步冲突</span>
            <span class="row-val">{{ deferredCount }} 项</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row" @click="exportBackup">
            <span class="row-ic c-green"><Download :size="18" /></span>
            <span class="row-label">导出个人学习备份（JSON）</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row" @click="open('backup-scope')">
            <span class="row-ic c-blue"><Archive :size="18" /></span>
            <span class="row-label">个人学习备份包含什么</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row" @click="openStorage">
            <span class="row-ic c-purple"><HardDrive :size="18" /></span>
            <span class="row-label">图片空间与回收</span>
            <span class="row-val">查看配额 / 安全回收</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row" @click="backupInput?.click()">
            <span class="row-ic c-blue"><Download :size="18" /></span
            ><span class="row-label">从备份恢复</span><ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row" @click="openLegal('terms')">
            <span class="row-ic c-blue"><FileText :size="18" /></span>
            <span class="row-label">用户协议</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row" @click="openLegal('privacy')">
            <span class="row-ic c-blue"><FileText :size="18" /></span>
            <span class="row-label">隐私政策</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row" @click="openLegal('disclaimer')">
            <span class="row-ic c-blue"><FileText :size="18" /></span>
            <span class="row-label">免责声明</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row" @click="open('about')">
            <span class="row-ic c-blue"><Info :size="18" /></span>
            <span class="row-label">关于研时</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row danger" @click="open('clear')">
            <span class="row-ic c-gray"><Trash2 :size="18" /></span>
            <span class="row-label">清空本地记录</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
          <button type="button" class="row danger" @click="logout">
            <span class="row-ic c-gray"><LogOut :size="18" /></span>
            <span class="row-label">退出登录</span>
            <ChevronRight :size="17" class="row-arrow" />
          </button>
        </div>
      </section>
      <div class="version">研时 · 专注每一天</div>
    </div>

    <!-- 弹层 -->
    <div v-if="sheetType" class="mask" @click.self="close">
      <div class="sheet">
        <template v-if="sheetType === 'profile'">
          <div class="sheet-title">编辑资料</div>
          <label class="edit-label">昵称</label>
          <input v-model="nickDraft" class="input" maxlength="40" placeholder="给自己起个名字" />
          <label class="edit-label">个性签名</label>
          <input
            v-model="signatureDraft"
            class="input"
            maxlength="80"
            placeholder="一句话介绍自己"
          />
          <label class="edit-label">虚拟形象</label>
          <div class="figure-grid">
            <button
              v-for="f in FIGURES"
              :key="f.id"
              class="figure-cell"
              :class="{ on: figureDraft === f.id }"
              :style="{ background: f.bg }"
              @click="figureDraft = f.id"
            >
              <span class="figure-emoji">{{ f.emoji }}</span>
              <span class="figure-name">{{ f.name }}</span>
              <Check v-if="figureDraft === f.id" :size="12" class="figure-tick" />
            </button>
          </div>
          <button
            class="btn btn-primary btn-block mt16"
            :disabled="savingSheet"
            @click="saveProfile"
          >
            <Check :size="17" />{{ savingSheet ? '保存中…' : '保存' }}
          </button>
          <button class="btn btn-ghost btn-block mt8" @click="close">取消</button>
        </template>

        <template v-else-if="sheetType === 'school'">
          <div class="sheet-title">选择我的梦校</div>
          <button class="btn btn-outline" @click="closeAndManageSchools">新增与管理梦校</button>
          <div class="school-grid">
            <div
              v-for="s in schoolChoices"
              :key="s.key"
              class="school-cell"
              :class="{ on: s.key === selectedSchoolKey }"
              @click="pickSchool(s.key)"
            >
              <BlobImage :src="s.logo" :alt="s.short" />
              <span>{{ s.short }}</span>
              <i v-if="s.key === selectedSchoolKey" class="tick"
                ><Check :size="11" :stroke-width="3"
              /></i>
            </div>
          </div>
        </template>

        <template v-else-if="sheetType === 'goal'">
          <div class="sheet-title">每日专注目标</div>
          <p class="sheet-sub">当前为{{ goalLabel }}</p>
          <form class="goal-custom" @submit.prevent="saveGoalDraft">
            <label for="goal-minutes">自定义目标（分钟）</label>
            <div class="goal-entry">
              <input
                id="goal-minutes"
                v-model="goalInput"
                class="input tnum"
                inputmode="numeric"
                autocomplete="off"
                placeholder="1–1440"
                :aria-invalid="goalError"
                :aria-describedby="goalError ? 'goal-error' : undefined"
                :disabled="savingSheet"
              />
              <button type="submit" class="btn btn-primary" :disabled="savingSheet">
                {{ savingSheet ? '保存中…' : '保存' }}
              </button>
            </div>
            <p v-if="goalError" id="goal-error" role="alert">请填写 1–1440 之间的整数</p>
          </form>
          <div class="goal-list">
            <button
              v-for="g in goals"
              :key="g.min"
              class="goal-opt"
              :class="{ on: g.min === goalMinutes }"
              :aria-pressed="g.min === goalMinutes"
              :disabled="savingSheet"
              @click="pickGoal(g.min)"
            >
              <span class="tnum">{{ g.label }}</span>
              <Check v-if="g.min === goalMinutes" :size="16" />
            </button>
          </div>
        </template>

        <template v-else-if="sheetType === 'about'">
          <div class="sheet-title">关于研时</div>
          <div class="about-body">
            <p>
              研时是只属于你和三位研友的考研陪伴小工具，以「大雪深埋」为信念：沉潜蓄力，静候春来。
            </p>
            <p class="about-h">核心功能</p>
            <p>
              番茄专注（倒计时 /
              正向计时、学习类型）、任务清单、错题本（艾宾浩斯）、热力图与仪表盘；登录后本人的学习数据可跨设备同步；同一房间的研友确认后仅共享在线与学习状态，另有一起来学与
              AI 助教。
            </p>
            <p class="about-h">数据与隐私</p>
            <p>
              同房成员确认后仅共享在线与学习状态，其他字段按本房设置授权，开启隐私模式后隐藏。错题、题图和解析图、AI
              会话、密钥和资料个人备注不参与房间共享。可导出备份或退出登录。
            </p>
          </div>
          <button class="btn btn-primary btn-block mt16" @click="close">知道了</button>
        </template>

        <template v-else-if="sheetType === 'backup-scope'">
          <div class="sheet-title">个人学习备份范围</div>
          <div class="about-body">
            <p>
              <b>包含：</b
              >科目、专注记录、任务、错题、时间节点、个人资料与学习偏好；本机题图和解析图（含待同步原图）会一起打包。仅有云端引用的图片若已失效，恢复时可能缺失。
            </p>
            <p>
              <b>不包含：</b>AI 完整会话、API
              Key、梦校相册图片二进制、其他成员数据、社区全部内容、管理员配置、服务器数据库与全站图片。
            </p>
            <p class="about-h">整站备份</p>
            <p>
              不是这个 JSON
              的职责。服务器数据库、上传图片、环境配置与密钥应由管理员用部署目录的备份脚本单独管理。
            </p>
          </div>
          <button class="btn btn-primary btn-block mt16" @click="close">知道了</button>
        </template>

        <template v-else-if="sheetType === 'storage'">
          <div class="sheet-title">图片空间与回收</div>
          <div v-if="storageError" role="alert" class="sheet-sub">
            {{ storageError }}
            <button class="btn btn-outline btn-block" @click="openStorage">重新读取</button>
          </div>
          <div v-else-if="!imageSpace" class="sheet-sub">正在读取空间用量…</div>
          <div v-else class="about-body">
            <p>
              已用 {{ fmtBytes(imageSpace.used_bytes) }} / {{ fmtBytes(imageSpace.quota_bytes) }}
            </p>
            <p>
              本次可回收：{{ imageSpace.orphan_count }} 张，约
              {{ fmtBytes(imageSpace.orphan_bytes) }}。
            </p>
            <p v-if="imageSpace.held">
              已保留本机错题、待同步记录或 AI 草稿引用的 {{ imageSpace.held }} 张图片。
            </p>
            <p v-if="imageSpace.remaining">
              每次最多回收 500 张，另外 {{ imageSpace.remaining }} 张需分批核对。
            </p>
            <p class="about-h">回收规则</p>
            <p>
              只处理上传超过 {{ imageSpace.grace_hours }} 小时、且未被错题图片、梦校相册/校徽、AI
              对话、头像、励志投稿、订单或工单引用的本人附件。运营素材不参与个人空间回收。请先同步其他设备上的记录。
            </p>
            <button
              class="btn btn-outline btn-block"
              :disabled="storageBusy || !imageSpace.orphan_count"
              @click="reclaimImages"
            >
              {{ storageBusy ? '回收中…' : `回收 ${imageSpace.orphan_count} 张未引用图片` }}
            </button>
          </div>
          <button class="btn btn-ghost btn-block mt8" @click="close">关闭</button>
        </template>

        <template v-else-if="sheetType === 'clear'">
          <div class="sheet-title">清空本地记录？</div>
          <div class="sheet-sub">
            默认清除本机已同步缓存，保留未同步记录；联网后可重新拉取。勾选下方选项会删除所有设备上的学习记录，请先导出备份。
          </div>
          <label
            ><input v-model="deleteCloudRecords" type="checkbox" :disabled="clearing" />
            同时删除云端学习记录（所有设备）</label
          >
          <button class="btn btn-danger btn-block" :disabled="clearing" @click="clearData">
            <Trash2 :size="17" />{{ clearing ? '正在清空…' : '确认清空' }}
          </button>
          <button class="btn btn-ghost btn-block mt8" :disabled="clearing" @click="close">
            取消
          </button>
        </template>
      </div>
    </div>

    <!-- 协议 -->
    <div v-if="showLegal" class="modal-mask" @click.self="showLegal = false">
      <div class="modal">
        <div class="modal-head">
          <h3>
            {{
              legalTab === 'terms' ? '用户协议' : legalTab === 'privacy' ? '隐私政策' : '免责声明'
            }}
          </h3>
          <button @click="showLegal = false">关闭</button>
        </div>
        <pre class="modal-body">{{
          legalTab === 'terms'
            ? legal?.terms
            : legalTab === 'privacy'
              ? legal?.privacy
              : legal?.disclaimer
        }}</pre>
      </div>
    </div>
  </div>
</template>

<style scoped>
.profile {
  position: relative;
  background: linear-gradient(150deg, #4f46e5, #312e81 70%);
  border-radius: 20px;
  padding: 24px 16px 16px;
  color: #fff;
  overflow: hidden;
  box-shadow: 0 14px 32px rgba(49, 46, 129, 0.22);
}
.watermark {
  position: absolute;
  right: -34px;
  top: -26px;
  width: 150px;
  height: 150px;
  border-radius: 50%;
  opacity: 0.08;
  pointer-events: none;
}
.pf-main {
  position: relative;
  display: flex;
  align-items: center;
  gap: 14px;
}
.avatar-wrap {
  position: relative;
  flex-shrink: 0;
  cursor: pointer;
}
.pf-avatar {
  width: 62px;
  height: 62px;
  border-radius: 50%;
  object-fit: cover;
  background: #fff;
  border: 2px solid rgba(255, 255, 255, 0.8);
  display: block;
}
.cam {
  position: absolute;
  right: -2px;
  bottom: -2px;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: var(--primary-grad);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 2px solid #fff;
}
.figure-chip {
  position: absolute;
  left: -4px;
  bottom: -4px;
  width: 26px;
  height: 26px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 14px;
  border: 2px solid #fff;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.18);
}
.edit-label {
  display: block;
  font-size: 14px;
  color: var(--sub);
  margin: 12px 2px 6px;
}
.figure-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 9px;
}
.figure-cell {
  position: relative;
  border: 1px solid transparent;
  border-radius: 12px;
  padding: 8px 4px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  cursor: pointer;
  transition:
    border-color 0.24s ease,
    box-shadow 0.24s ease;
}
.figure-cell.on {
  border-color: var(--primary);
  box-shadow: 0 6px 16px rgba(79, 70, 229, 0.16);
}
.figure-emoji {
  font-size: 20px;
  line-height: 1;
}
.figure-name {
  font-size: 12px;
  color: var(--sub);
}
.figure-tick {
  position: absolute;
  top: 4px;
  right: 4px;
  color: var(--primary);
  background: #fff;
  border-radius: 50%;
}
.pf-meta {
  flex: 1;
  min-width: 0;
}
.pf-name {
  font-size: 20px;
  font-weight: 800;
  display: inline-flex;
  align-items: center;
  gap: 7px;
}
.pf-vip {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  font-size: 12px;
  font-weight: 800;
  color: #3a2700;
  background: linear-gradient(120deg, #fcd34d, #f59e0b);
  border-radius: 999px;
  padding: 2px 8px;
}
.edit-ic {
  color: rgba(255, 255, 255, 0.6);
}
.pf-email {
  font-size: 14px;
  color: rgba(255, 255, 255, 0.75);
  margin-top: 4px;
}
.pf-sign {
  font-size: 14px;
  color: rgba(255, 255, 255, 0.86);
  margin-top: 4px;
  font-style: italic;
}
.pf-school {
  font-size: 14px;
  color: rgba(255, 255, 255, 0.66);
  margin-top: 4px;
}
.pf-stats {
  position: relative;
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid rgba(255, 255, 255, 0.14);
  text-align: center;
}
.ps-num {
  font-size: 20px;
  font-weight: 800;
}
.ps-label {
  font-size: 14px;
  color: rgba(255, 255, 255, 0.64);
  margin-top: 4px;
}

.group {
  margin-top: 16px;
}
.group-title {
  font-size: 14px;
  font-weight: 700;
  color: var(--faint);
  margin: 0 4px 8px;
}
.menu {
  padding: 0 16px;
}
.row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 0;
  border-bottom: 1px solid var(--line);
  cursor: pointer;
}
.row:last-child {
  border-bottom: none;
}
.row-ic {
  width: 36px;
  height: 36px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.c-blue {
  background: rgba(79, 70, 229, 0.08);
  color: var(--primary);
}
.c-orange {
  background: rgba(239, 68, 68, 0.08);
  color: var(--tomato);
}
.c-purple {
  background: rgba(139, 92, 246, 0.1);
  color: var(--purple);
}
.c-red {
  background: rgba(239, 68, 68, 0.1);
  color: var(--red);
}
.c-green {
  background: rgba(16, 185, 129, 0.1);
  color: var(--green);
}
.c-ink {
  background: rgba(17, 24, 39, 0.06);
  color: var(--ink);
}
.c-gold {
  background: rgba(245, 158, 11, 0.12);
  color: var(--accent-deep);
}
.c-gray {
  background: rgba(17, 24, 39, 0.05);
  color: var(--faint);
}
.row-label {
  flex: 1;
  font-size: 14px;
  font-weight: 600;
}
.row-val {
  font-size: 14px;
  color: var(--faint);
}
.unread-badge {
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: 999px;
  background: var(--tomato);
  color: #fff;
  font-size: 12px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.row-arrow {
  color: var(--faint);
  flex-shrink: 0;
}
.row.danger .row-label {
  color: var(--red);
}

.switch {
  width: 44px;
  height: 26px;
  border-radius: 999px;
  background: rgba(79, 70, 229, 0.16);
  position: relative;
  transition: background 0.24s ease;
  margin-right: 2px;
}
.switch.on {
  background: var(--primary-grad);
}
.knob {
  position: absolute;
  top: 3px;
  left: 3px;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: #fff;
  box-shadow: 0 2px 5px rgba(79, 70, 229, 0.24);
  transition: transform 0.24s ease;
}
.switch.on .knob {
  transform: translateX(18px);
}
.version {
  text-align: center;
  color: var(--faint);
  font-size: 14px;
  margin-top: 24px;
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
  max-height: 80vh;
  overflow-y: auto;
}
.sheet-title {
  font-size: 20px;
  font-weight: 800;
  text-align: center;
}
.sheet-sub {
  text-align: center;
  color: var(--sub);
  font-size: 14px;
  margin: 8px 0 16px;
}
.school-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
  margin-top: 16px;
}
.school-cell {
  position: relative;
  border: 1px solid rgba(79, 70, 229, 0.16);
  border-radius: 12px;
  padding: 16px 8px;
  text-align: center;
  cursor: pointer;
  transition:
    border-color 0.24s ease,
    background-color 0.24s ease,
    box-shadow 0.24s ease;
}
.school-cell.on {
  border-color: var(--primary);
  background: rgba(79, 70, 229, 0.06);
  box-shadow: 0 6px 16px rgba(79, 70, 229, 0.14);
}
.school-cell img {
  width: 48px;
  height: 48px;
  border-radius: 50%;
  object-fit: cover;
}
.school-cell span {
  display: block;
  font-size: 14px;
  font-weight: 600;
  margin-top: 8px;
}
.tick {
  position: absolute;
  top: 4px;
  right: 4px;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: var(--primary-grad);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
}
.goal-custom {
  font-size: 14px;
}
.goal-entry {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}
.goal-entry input {
  min-width: 0;
  flex: 1;
  font-size: 16px;
}
#goal-error {
  margin-top: 6px;
  color: var(--red);
}
.goal-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 16px;
}
.goal-opt {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px;
  border: 1px solid rgba(79, 70, 229, 0.16);
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.8);
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  color: var(--ink);
  transition:
    border-color 0.24s ease,
    background-color 0.24s ease;
}
.goal-opt.on {
  border-color: var(--primary);
  background: rgba(79, 70, 229, 0.06);
  color: var(--primary);
}
.about-body {
  margin-top: 16px;
  font-size: 14px;
  color: var(--sub);
  line-height: 1.8;
}
.about-body p {
  margin: 0 0 8px;
}
.about-h {
  color: var(--ink);
  font-weight: 700;
  margin-bottom: 4px !important;
}

.modal-mask {
  position: fixed;
  inset: 0;
  background: rgba(30, 27, 75, 0.5);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  z-index: 200;
}
.modal {
  background: #fff;
  border-radius: 12px;
  max-width: 560px;
  width: 100%;
  max-height: 80vh;
  display: flex;
  flex-direction: column;
  box-shadow: 0 24px 48px rgba(30, 27, 75, 0.24);
}
.modal-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px;
  border-bottom: 1px solid var(--line);
}
.modal-head h3 {
  margin: 0;
  font-size: 16px;
}
.modal-head button {
  border: none;
  background: rgba(79, 70, 229, 0.08);
  color: var(--sub);
  border-radius: 8px;
  padding: 8px 16px;
  cursor: pointer;
}
.modal-body {
  padding: 16px;
  overflow-y: auto;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: inherit;
  font-size: 14px;
  line-height: 1.8;
  color: var(--sub);
  margin: 0;
}
</style>

<style scoped>
button.row {
  width: 100%;
  background: transparent;
  border: 0;
  text-align: left;
  font: inherit;
  color: inherit;
  cursor: pointer;
}
.group-help {
  font-size: 14px;
  line-height: 1.6;
  color: var(--sub);
  margin: 0 4px 8px;
}
.row-label {
  min-width: 0;
}
.row-val {
  max-width: 48%;
  white-space: normal;
  text-align: right;
}
button.row:not(:last-child) {
  border-bottom: 1px solid var(--line);
}
.switch {
  flex-shrink: 0;
}
button.row:focus-visible {
  outline: 2px solid var(--primary);
  outline-offset: -2px;
  border-radius: 8px;
}
</style>
