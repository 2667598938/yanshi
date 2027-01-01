<script setup>
import { ref, reactive, onMounted, onBeforeUnmount, nextTick, computed, watch } from 'vue'
import { useRouter } from 'vue-router'
import { creditReason, validAvailability } from '../utils/creditAvailability'
import { fmtDateTime } from '../utils/time'
import {
  Sparkles,
  MessageCircle,
  Send,
  Plus,
  History,
  Cpu,
  PenLine,
  CalendarClock,
  RotateCcw,
  Crown,
  ChevronRight,
  Square,
  ArrowDown,
  Copy,
  RefreshCw,
  X,
  Moon,
  Sun,
  Monitor,
  GraduationCap,
  ChevronDown,
  Camera,
  Image,
  FileText,
  Mic,
  Globe,
  Check,
  AlertTriangle,
  Scissors,
  PauseCircle,
  CornerDownRight,
} from 'lucide-vue-next'
import { aiApi, attachmentApi } from '../api'
import { aiPlatform } from '../api/aiPlatform'
import { renderMarkdown } from '../utils/markdown'
import { syncNow, waitForSync } from '../sync/engine'
import { uid, localAccountScope } from '../db'
import BlobImage from '../components/BlobImage.vue'
import CopyFallback from '../components/CopyFallback.vue'
import AiAnswer from '../components/AiAnswer.vue'
import UnboundFluidVisual from '../components/unbound/UnboundFluidVisual.vue'
import { useSubjectsStore } from '../stores/subjects'
import { useAppearanceStore } from '../stores/appearance'
import { useTasksStore } from '../stores/tasks'
import { useToast } from '../composables/useToast'
import { draftTextPrefix } from '../composables/useAiDraftTransfer'
import { askConfirm } from '../composables/useConfirm'
import { useClipboard } from '../composables/useClipboard'

const router = useRouter()
const account = localAccountScope()
const db = account.db
const draftSessionPrefix = draftTextPrefix()
const subjects = useSubjectsStore()
const appearance = useAppearanceStore()
const tasksStore = useTasksStore()
const { toast } = useToast()
const { copy: copyToClipboard, manualCopy } = useClipboard(toast)

const enabled = ref(true)
const keyReady = ref(false)
const access = ref(true)
const personalApiRetired = ref(false)
const personalEntryDisabled = computed(
  () =>
    features.value.personal_api_enabled === false || catalog.value?.personal_api_enabled === false,
)
const checkingCredential = ref(false)
const credentialNotice = ref('')
async function checkLegacyCredential() {
  const current = () => alive && account.isCurrent() && personalEntryDisabled.value
  if (!current() || checkingCredential.value) return
  checkingCredential.value = true
  credentialNotice.value = ''
  try {
    const status = await aiApi.key()
    if (!current()) return
    if (status?.configured !== false || !['retired', 'absent'].includes(status.legacy_status)) {
      credentialNotice.value = '当前服务暂不支持历史凭据查询'
      return
    }
    if (status.legacy_status === 'absent') {
      credentialNotice.value = '研时未保存你的历史密钥'
      return
    }
    credentialNotice.value = '历史密钥已停用，尚未清除'
    const confirmed = await askConfirm(
      '清除研时保存的本人历史密钥和模型目录缓存？此操作无法撤销。仍需到原服务商处撤销密钥。',
      { danger: true, confirmLabel: '清除历史密钥' },
    )
    if (!confirmed || !current()) return
    const result = await aiApi.deleteKey()
    if (!current()) return
    if (result?.configured !== false || result.legacy_status !== 'absent') throw new Error()
    credentialNotice.value = '研时已清除历史密钥，请到原服务商处撤销密钥'
    toast(credentialNotice.value)
  } catch {
    if (!current()) return
    credentialNotice.value = '无法确认历史密钥状态，请重新查询'
    toast(credentialNotice.value)
  } finally {
    checkingCredential.value = false
  }
}
// Legacy per-request quotas apply only while the personal service is available.
const usage = ref(null)
const usageText = computed(() => {
  const u = usage.value
  if (u?.requests == null || personalApiRetired.value) return ''
  if (u.vip_unlimited) return `VIP 不限量 · 今日已用 ${u.requests} 次`
  if (u.daily_limit == null || u.remaining == null) return `今日已用 ${u.requests} 次`
  return `今日已用 ${u.requests} 次 · 剩余 ${u.remaining} 次`
})
async function refreshUsage() {
  try {
    if (typeof aiApi.usage === 'function') usage.value = await aiApi.usage()
  } catch {
    /* 用量不可见不阻塞对话 */
  }
}
const scenes = ref([
  { key: 'kaoyan', label: '考研答疑', icon: Cpu },
  { key: 'general', label: '通用问答', icon: MessageCircle },
  { key: 'essay', label: '作文批改', icon: PenLine },
  { key: 'plan', label: '计划生成', icon: CalendarClock },
  { key: 'review', label: '学习复盘', icon: RotateCcw },
  { key: 'interview', label: '复试模拟面试', icon: GraduationCap },
])
const scene = ref(router.currentRoute?.value?.query?.scene === 'interview' ? 'interview' : 'kaoyan')
const conversationId = ref(null)
const conversationTitle = ref('')
const parentConversationId = ref(null)
const branchBusy = ref(false)
const branchRequests = new Map()
const messages = ref([])
const input = ref('')
const sending = ref(false)
const showHistory = ref(false)
const historyTrigger = ref(null)
const historyCloseButton = ref(null)
const historyRemovalConfirm = ref(false)
const historyRefreshing = ref(false)
const historyRefreshError = ref('')
const historyPending = computed(() => messages.value.some((message) => message.historyActive))
let historyPoll
const historyList = ref([])
const historySearch = ref('')
const matchingHistory = computed(() => {
  const query = historySearch.value.trim().toLocaleLowerCase()
  return historyList.value.filter((row) =>
    (row.title || '未命名对话').toLocaleLowerCase().includes(query),
  )
})
const historyLoading = ref(false)
const historyError = ref('')
const historyFetched = ref(false)
let historyGeneration = 0
const scrollEl = ref(null)
const fileInput = ref(null)
const cameraInput = ref(null)
const documentInput = ref(null)
const officeInput = ref(null)
const audioInput = ref(null)
const documents = ref([])
const transcribing = ref(false)
const documentPending = ref(false)
const MAX_MEDIA_BYTES = 8 * 1024 * 1024
const OFFICE_TYPES = /\.(pdf|docx|pptx|xlsx)$/i
const AUDIO_TYPES = /\.(wav|mp3|webm|m4a|mp4)$/i
const menu = ref(null)
const modelButton = ref(null)
const attachmentButton = ref(null)
const catalog = ref(null)
const catalogError = ref('')
const catalogLoading = ref(true)
let catalogRequest
const modelChoices = ref({})
const modelId = computed(() => modelChoices.value[conversationId.value ?? 'new'] || '')
const catalogModels = computed(() => catalog.value?.models || [])
const platform = computed(() => catalog.value?.chat_available === true)
const maxMessageChars = computed(() => catalog.value?.max_message_chars || 4000)
function messageTooLong(text) {
  return text.length > maxMessageChars.value && Array.from(text).length > maxMessageChars.value
}
function messageLimitText() {
  return `单条消息最多 ${maxMessageChars.value.toLocaleString('zh-CN')} 个字符，请分段发送`
}
const availability = ref(null)
const creditBlock = computed(() => {
  const data = availability.value
  if (!data || !isolatedText.value || data.spend_reason === 'free_mode') return ''
  if (!data.can_spend) return creditReason(data.spend_reason)
  if (!modelId.value && catalog.value?.automatic_routing) return ''
  const model = data.models.find((m) => m.model_id === currentModel.value?.id)
  return model?.credit_quotable ? '' : creditReason(model?.reason)
})
const wallet = ref(null)
const walletError = ref(false)
const walletUnavailable = ref(false)
const isolatedFree = ref(false)
const pendingWallet = ref(null)
const pendingWalletBlocksSend = computed(() => !!pendingWallet.value && !walletUnavailable.value)
const walletRecovering = ref(false)
const walletRecoveryError = ref('')
const recoveredQuoteRetry = ref(null)
let walletRecoveryController
let walletGeneration = 0
let walletExpiryTimer
function scheduleWalletExpiry(expiry) {
  clearTimeout(walletExpiryTimer)
  if (!expiry) return
  const delay = Date.parse(expiry) - Date.now()
  if (!Number.isFinite(delay) || delay <= 0) return
  // Recheck far-away dates without overflowing the browser timer.
  walletExpiryTimer = setTimeout(
    () => {
      if (!alive || !account.isCurrent() || !platform.value) return
      if (Date.parse(expiry) > Date.now()) scheduleWalletExpiry(expiry)
      else refreshWallet()
    },
    Math.min(delay + 250, 2147483647),
  )
}
watch(wallet, (summary) => scheduleWalletExpiry(summary?.next_expiry?.expires_at))
const isolatedText = computed(
  () =>
    platform.value && (wallet.value?.policy_version === 'isolated-text-v1' || walletError.value),
)
const supportsLearningOptOut = computed(() => catalog.value?.learning_records_opt_out === true)
const automaticModel = computed(() => {
  const ids = [catalog.value?.default_model_id, catalog.value?.fallback_model_id]
  for (const id of ids) {
    if (!id) continue
    const model = catalogModels.value.find((item) => item.id === id && item.available !== false)
    if (model) return model
  }
  return null
})
const currentModel = computed(() =>
  modelId.value
    ? catalogModels.value.find((model) => model.id === modelId.value)
    : automaticModel.value,
)
const modelUnavailable = computed(
  () => platform.value && (!currentModel.value || currentModel.value.available === false),
)
const platformStatus = computed(() => {
  if (catalog.value?.blocked_code === 40321)
    return '当前账号没有可用的文本模型，请联系管理员检查模型上架和授权。'
  if (catalog.value?.blocked_code === 40920) return '平台模型计量与结算尚未启用'
  return '平台模型暂不可用'
})
const modelLabel = computed(() =>
  modelId.value ? currentModel.value?.name || '所选模型不可用' : '自动选择',
)
const capabilityLabels = { text: '文本', vision: '图片', tools: '工具', reasoning: '推理' }
const canUseVision = computed(
  () =>
    !isolatedText.value &&
    !!features.value.vision &&
    (platform.value
      ? currentModel.value?.capabilities?.includes('vision') && !modelUnavailable.value
      : features.value.model_vision),
)
const canUseTools = computed(
  () =>
    !isolatedText.value &&
    !!features.value.tools &&
    (platform.value
      ? currentModel.value?.capabilities?.includes('tools') && !modelUnavailable.value
      : features.value.model_tools),
)
// The integrated backend advertises the privacy behavior for its independent public search.
const publicSearch = computed(
  () =>
    !isolatedText.value &&
    platform.value &&
    supportsLearningOptOut.value &&
    features.value.personal_api_enabled === false,
)
const canUseSearch = computed(
  () =>
    features.value.search &&
    (publicSearch.value ? !modelUnavailable.value : canUseTools.value && useLearningRecords.value),
)
const canUseDocuments = computed(
  () =>
    !isolatedText.value &&
    platform.value &&
    supportsLearningOptOut.value &&
    !modelUnavailable.value,
)
const canTranscribe = computed(
  () =>
    !isolatedText.value &&
    platform.value &&
    !modelUnavailable.value &&
    currentModel.value?.capabilities?.includes('audio_transcription'),
)
const useLearningRecords = ref(false)
const privacyLocked = computed(
  () =>
    !isolatedText.value &&
    !useLearningRecords.value &&
    (!platform.value || !supportsLearningOptOut.value),
)
const privacyMessage = computed(() =>
  platform.value
    ? '当前服务暂不支持关闭学习记录。开启后可发送。'
    : '当前可用的个人服务需要学习记录授权。开启后可发送。',
)

// 旧版没有额度状态接口。见过新协议后，本页不能因后续 404 再退回旧协议。
const legacyAvailability = Symbol('legacy availability')
let sawAvailability = false
async function refreshWallet() {
  const generation = ++walletGeneration
  const status = await aiPlatform
    .creditAvailability()
    .catch((e) => (e?.status === 404 && !sawAvailability ? legacyAvailability : null))
  if (!alive || !account.isCurrent() || generation !== walletGeneration) return
  if (status !== legacyAvailability) sawAvailability = true
  availability.value = validAvailability(status) ? status : null
  if (!platform.value) {
    wallet.value = null
    walletError.value = false
    walletUnavailable.value = false
    isolatedFree.value = false
    return
  }
  try {
    const summary = await aiPlatform.wallet()
    if (!alive || !account.isCurrent() || generation !== walletGeneration || !platform.value) return
    // 只有明确的停用响应才允许走免费通道。异常摘要不能把计量请求降级成普通对话。
    if (
      (status !== legacyAvailability && !availability.value) ||
      availability.value?.spend_reason === 'wallet_disabled' ||
      summary?.policy_version !== 'isolated-text-v1' ||
      !Number.isSafeInteger(summary.available) ||
      summary.available < 0 ||
      !Number.isSafeInteger(summary.reserved) ||
      summary.reserved < 0
    ) {
      walletUnavailable.value = false
      walletError.value = true
      return
    }
    if (availability.value) isolatedFree.value = availability.value.spend_reason === 'free_mode'
    wallet.value = summary
    walletError.value = false
    walletUnavailable.value = false
  } catch (error) {
    if (!alive || !account.isCurrent() || generation !== walletGeneration || !platform.value) return
    // free_mode 仍须经过隔离钱包。只有明确停用且两个接口一致时才走普通对话。
    const disabled =
      availability.value?.spend_reason === 'wallet_disabled' &&
      !availability.value.can_spend &&
      !availability.value.can_buy_credits &&
      availability.value.models.length === 0
    walletUnavailable.value =
      !wallet.value &&
      (status === legacyAvailability || disabled) &&
      error?.status === 409 &&
      error.code === 40920
    walletError.value = !walletUnavailable.value
  }
}

function loadCatalog() {
  if (catalogRequest) return catalogRequest
  catalogLoading.value = true
  catalogError.value = ''
  catalogRequest = aiPlatform
    .catalog()
    .then((data) => {
      if (!alive || !account.isCurrent()) return
      if (!Array.isArray(data?.models) || typeof data.chat_available !== 'boolean')
        throw new Error('模型目录数据无效')
      // Gateway 40920 also blocks legacy generation and credential writes.
      if (
        data.blocked_code === 40920 ||
        data.chat_available ||
        data.personal_api_enabled === false
      ) {
        personalApiRetired.value = true
      }
      catalog.value = data
      return refreshWallet()
    })
    .catch(() => {
      if (!alive || !account.isCurrent()) return
      // A stale directory cannot establish current authorization.
      catalog.value = null
      catalogError.value = '平台模型目录暂不可用'
    })
    .finally(() => {
      catalogRequest = null
      catalogLoading.value = false
    })
  return catalogRequest
}

function saveModel(id, key = conversationId.value ?? 'new') {
  modelChoices.value = { ...modelChoices.value, [key]: id }
  if (account.isCurrent())
    db.kv.put({ key: 'ai:model-choices', value: { ...modelChoices.value } }).catch(() => {})
}

function toggleMenu(name) {
  menu.value = menu.value === name ? null : name
  if (menu.value === 'model') loadCatalog()
}
function refreshModelCatalog() {
  modelButton.value?.focus({ preventScroll: true })
  loadCatalog()
}
function closeMenu(restoreFocus = false) {
  if (!menu.value) return
  const button = menu.value === 'model' ? modelButton.value : attachmentButton.value
  menu.value = null
  if (restoreFocus) button?.focus({ preventScroll: true })
}
function onComposerControlsKeydown(event) {
  if (event.key !== 'Escape' || !menu.value) return
  event.stopPropagation()
  closeMenu(true)
}
function onComposerControlsFocusout(event) {
  if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) closeMenu()
}
function chooseModel(id) {
  if (sending.value || loadingConversation.value) return
  if (
    id &&
    (catalogLoading.value ||
      !platform.value ||
      !catalogModels.value.some((model) => model.id === id && model.available !== false))
  )
    return
  saveModel(id)
  closeMenu(true)
}

function pickFrom(picker) {
  closeMenu(true)
  picker?.click()
}
const attachments = ref([])
const features = ref({
  v1_readonly: true,
  vision: false,
  tools: false,
  search: false,
  model_vision: false,
  model_tools: false,
})
const taskPreview = ref(null)
const importing = ref(false)
const taskSelection = ref([])
const taskEdits = ref([])
const contextWarning = ref('')
const retryingSync = ref(false)
const importSubjects = computed(() => {
  const rows = subjects.active || []
  return rows.some((s) => s.id === 'other') ? rows : [...rows, { id: 'other', name: '其他' }]
})
const importDays = computed(() => {
  const result = new Map()
  for (const i of taskSelection.value) {
    const t = taskEdits.value[i]
    if (t)
      result.set(
        t.due_date || '',
        (result.get(t.due_date || '') || 0) + Number(t.estimated_min || 0),
      )
  }
  return [...result].map(([day, minutes]) => ({
    day,
    minutes,
    existing: (tasksStore.open || [])
      .filter((t) => (t.dueDate || '') === day)
      .reduce((a, t) => a + (t.estimatedMin || 0), 0),
  }))
})

// ===== AI 快捷预填：前往专注 / 录入错题（product-v1 第二批）=====
// 草稿只存在组件内、不写库、不进同步；点确认才带查询参数跳走，
// 专注页由用户手动开始计时，错题页由用户编辑确认后才保存；取消即丢弃，无任何副作用。
// 专注沿用默认科目；错题快捷入口保留未选科目，由编辑页确认。
const quickPanel = ref(null) // 'focus' | 'mistake' | null
const qfSubject = ref('')
const qfMode = ref('timer')
const qfMinutes = ref(25)
const qfContent = ref('')
const qmSubject = ref('')
const qmContent = ref('')
const qmChapter = ref('')
const qmIdea = ref('')
const qmAnalysis = ref('')
const focusNavBusy = ref(false)
function openQuickPanel(kind) {
  quickPanel.value = quickPanel.value === kind ? null : kind
  subjects.load()
  if (quickPanel.value === 'focus' && !qfSubject.value)
    qfSubject.value = subjects.active[0]?.id || ''
}
function resolveSubjectId(name) {
  const list = subjects.active || []
  const byName = list.find((s) => s.name === name || s.id === name)
  return byName?.id || list[0]?.id || 'other'
}
async function goFocusPrefill(draft) {
  if (focusNavBusy.value) return
  focusNavBusy.value = true
  try {
    await router.push({
      path: '/focus',
      query: {
        subjectId: draft.subjectId || resolveSubjectId(draft.subject),
        mode: draft.mode === 'stopwatch' ? 'stopwatch' : 'timer',
        minutes: String(
          Math.min(240, Math.max(1, Math.round(Number(draft.duration_min ?? draft.minutes) || 25))),
        ),
        content: String(draft.content || '').slice(0, 100),
      },
    })
  } finally {
    focusNavBusy.value = false
  }
}
function goMistakePrefill() {
  if (!qmContent.value.trim()) {
    toast('请先写下题干或笔记')
    return
  }
  router.push({
    path: '/mistake/edit',
    query: {
      subjectId: qmSubject.value,
      content: qmContent.value.trim().slice(0, 4000),
      chapter: qmChapter.value.trim().slice(0, 100),
      idea: qmIdea.value.trim().slice(0, 4000),
      analysis: qmAnalysis.value.trim().slice(0, 4000),
    },
  })
}
const useTools = ref(false)
const useSearch = ref(false)
let controller
let activeRun
let activeWalletRequestId
let alive = true
let conversationGeneration = 0
const loadingConversation = ref(false)

const visualState = ref('idle')
const savedTheme = (() => {
  try {
    return localStorage.getItem('yanshi:ai-theme') || 'light'
  } catch {
    return 'light'
  }
})()
const theme = ref(['dark', 'light', 'auto'].includes(savedTheme) ? savedTheme : 'light')
const motionMedia = window.matchMedia?.('(prefers-reduced-motion: reduce)')
const colorMedia = window.matchMedia?.('(prefers-color-scheme: dark)')
const systemDark = ref(!!colorMedia?.matches)
const darkTheme = computed(
  () => theme.value === 'dark' || (theme.value === 'auto' && systemDark.value),
)
function syncAppChrome(isDark) {
  document.documentElement.classList.toggle('ai-neural-dark', Boolean(isDark))
}
watch(darkTheme, syncAppChrome, { immediate: true })
function systemThemeChanged(event) {
  systemDark.value = event.matches
}
const reducedMotion = ref(motionMedia?.matches ?? false)
const visibleHeight = ref(window.visualViewport?.height || window.innerHeight)
const viewportTop = ref(window.visualViewport?.offsetTop || 0)
const keyboardOpen = ref(false)
function motionChanged(event) {
  reducedMotion.value = event.matches
}
function viewportChanged() {
  const viewport = window.visualViewport
  visibleHeight.value = viewport?.height || window.innerHeight
  viewportTop.value = viewport?.offsetTop || 0
  keyboardOpen.value = window.innerHeight - visibleHeight.value > 140
}
const stateLabel = computed(
  () =>
    ({
      idle: '准备好了',
      listening: '正在输入',
      thinking: '正在思考',
      delivering: '正在输出',
    })[visualState.value],
)
const themeLabel = computed(() => ({ dark: '深色', light: '浅色', auto: '跟随系统' })[theme.value])
const themeIcon = computed(() =>
  theme.value === 'dark' ? Moon : theme.value === 'light' ? Sun : Monitor,
)
function cycleTheme() {
  theme.value = theme.value === 'light' ? 'dark' : theme.value === 'dark' ? 'auto' : 'light'
  try {
    localStorage.setItem('yanshi:ai-theme', theme.value)
  } catch {
    /* 隐身模式 */
  }
}
function closeOutside(event) {
  if (menu.value && !event.target.closest?.('.composer-controls')) closeMenu()
}

onBeforeUnmount(() => {
  persistDraft()
  document.documentElement.classList.remove('ai-neural-dark')
  alive = false
  clearTimeout(walletExpiryTimer)
  conversationGeneration++
  clearTimeout(draftTimer)
  window.removeEventListener('resize', viewportChanged)
  window.removeEventListener('resize', loadDesktopHistory)
  window.visualViewport?.removeEventListener('resize', viewportChanged)
  window.visualViewport?.removeEventListener('scroll', viewportChanged)
  colorMedia?.removeEventListener('change', systemThemeChanged)
  motionMedia?.removeEventListener('change', motionChanged)
  document.removeEventListener('pointerdown', closeOutside)
  document.removeEventListener('visibilitychange', scheduleHistoryRefresh)
  clearTimeout(historyPoll)
  recognition?.abort()
  controller?.abort()
  walletRecoveryController?.abort()
})

const uploadsById = new Map()
async function uploadRow(row) {
  if (!alive || !account.isCurrent() || row.key || row.uploading) return
  const upload = { conversation: conversationId.value, row }
  uploadsById.set(row.id, upload)
  row.uploading = true
  row.error = ''
  try {
    const suffix =
      { 'image/png': 'png', 'image/webp': 'webp', 'image/jpeg': 'jpg' }[row.blob.type] || 'jpg'
    const file =
      row.blob instanceof File
        ? row.blob
        : new File([row.blob], `ai-input.${suffix}`, { type: row.blob.type || 'image/jpeg' })
    const result = await attachmentApi.uploadImage(file, 'ai')
    if (!alive || !account.isCurrent()) return
    if (!result?.key) throw new Error('上传未返回附件标识，请重试')
    row.key = result.key
    row.blob = null
    if (!attachments.value.some((item) => item.id === row.id)) {
      const key = draftKey(upload.conversation)
      await db
        .transaction('rw', db.kv, async () => {
          const saved = await db.kv.get(key)
          if (!account.isCurrent() || !saved?.value?.images?.some((image) => image?.id === row.id))
            return
          const images = saved.value.images.map((image) =>
            image?.id === row.id ? { id: row.id, key: row.key, blob: null } : image,
          )
          await db.kv.put({ key, version: uid('draft-'), value: { ...saved.value, images } })
        })
        .catch(() => {})
    }
  } catch (e) {
    row.error = e.message || '图片上传失败，可重试'
  } finally {
    row.uploading = false
    uploadsById.delete(row.id)
  }
}
async function pickImages(event) {
  const files = Array.from(event.target.files || [])
  event.target.value = ''
  if (!canUseVision.value || sending.value || !account.isCurrent()) return
  for (const file of files) {
    if (attachments.value.length >= 4) {
      toast('每次最多4张图片')
      break
    }
    if (
      !['image/jpeg', 'image/png', 'image/webp'].includes(file.type) ||
      file.size > 5 * 1024 * 1024
    ) {
      toast('请使用5MB以内的JPEG、PNG或WebP图片')
      continue
    }
    attachments.value.push({ id: uid(), key: '', blob: file, uploading: false, error: '' })
  }
  await Promise.all(attachments.value.map((row) => uploadRow(row)))
}

const readingFile = ref(false)
async function readDocument(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file || readingFile.value || sending.value || !account.isCurrent()) return
  const maxBytes = maxMessageChars.value * 4
  if (!/\.(txt|md|csv)$/i.test(file.name) || file.size > maxBytes) {
    toast(`请选择 ${maxBytes / 1000} KB 以内的 TXT、Markdown 或 CSV 文件`)
    return
  }
  const generation = conversationGeneration
  readingFile.value = true
  try {
    const text = (await file.text()).trim()
    if (!alive || !account.isCurrent() || generation !== conversationGeneration) return
    if (!text || text.includes('\0') || text.includes('\uFFFD'))
      return toast('请选择含有效 UTF-8 文本的文件')
    if (!appendDraft(`文件：${file.name}\n${text}`)) return
    nextTick(() => composerEl.value?.focus())
  } catch {
    toast('文件读取失败，请重试')
  } finally {
    readingFile.value = false
  }
}

function appendDraft(text) {
  const draft = [input.value.trimEnd(), text].filter(Boolean).join('\n\n')
  if (messageTooLong(draft)) {
    toast(messageLimitText())
    return false
  }
  input.value = draft
  return true
}

function pickDocuments(event) {
  const files = Array.from(event.target.files || [])
  event.target.value = ''
  if (!files.length || !canUseDocuments.value || sending.value || !account.isCurrent()) return
  if (files.some((file) => !file.size || !OFFICE_TYPES.test(file.name))) {
    return toast('请选择有效的 PDF、Word、PowerPoint 或 Excel 文件')
  }
  const next = [
    ...documents.value,
    ...files.map((file) => ({ id: uid(), name: file.name, blob: file })),
  ]
  if (
    next.length > 2 ||
    next.reduce((size, document) => size + document.blob.size, 0) > MAX_MEDIA_BYTES
  ) {
    return toast('每次最多添加 2 个文档，合计不超过 8 MB')
  }
  documents.value = next
}

async function transcribeAudio(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (
    !file ||
    !canTranscribe.value ||
    transcribing.value ||
    dictating.value ||
    sending.value ||
    !account.isCurrent()
  )
    return
  if (!file.size || file.size > MAX_MEDIA_BYTES || !AUDIO_TYPES.test(file.name)) {
    return toast('请选择 8 MB 以内的 WAV、MP3、WebM、M4A 或 MP4 音频')
  }
  const generation = conversationGeneration
  transcribing.value = true
  try {
    const result = await aiPlatform.transcribe(file, currentModel.value.id)
    if (!alive || !account.isCurrent() || generation !== conversationGeneration) return
    if (typeof result?.text !== 'string' || !result.text.trim())
      return toast('没有识别到可用的音频文字')
    if (appendDraft(result.text.trim())) nextTick(() => composerEl.value?.focus())
  } catch (error) {
    if (alive && account.isCurrent() && generation === conversationGeneration)
      toast(error.message || '音频转写失败，请重新选择音频')
  } finally {
    transcribing.value = false
  }
}

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition
const canDictate = !!SpeechRecognition && 'processLocally' in SpeechRecognition.prototype
const dictating = ref(false)
let recognition
async function dictate() {
  closeMenu(true)
  if (dictating.value) return recognition?.stop()
  if (!canDictate || transcribing.value || sending.value) return
  const generation = conversationGeneration
  dictating.value = true
  try {
    const language = 'zh-CN'
    const status = await SpeechRecognition.available?.({ langs: [language], processLocally: true })
    if (!alive || !account.isCurrent() || generation !== conversationGeneration) return
    if (status !== 'available') return toast('此设备的离线中文语音识别不可用')
    const session = new SpeechRecognition()
    recognition = session
    session.lang = language
    session.processLocally = true
    session.onresult = (event) => {
      if (!alive || !account.isCurrent() || generation !== conversationGeneration) return
      const draft = [input.value.trimEnd(), event.results[0][0].transcript]
        .filter(Boolean)
        .join(' ')
      if (messageTooLong(draft)) return toast(messageLimitText())
      input.value = draft
    }
    session.onerror = () => {
      if (alive) toast('语音识别未完成，请检查麦克风权限后重试')
    }
    session.onend = () => {
      recognition = null
      dictating.value = false
    }
    session.start()
  } catch {
    recognition = null
    toast('无法开始语音识别')
  } finally {
    if (!recognition) dictating.value = false
  }
}

const welcome = computed(
  () =>
    ({
      general: '随便聊聊，疏解焦虑、问方法都可以。',
      kaoyan: '问数一、408、英语、政治的知识点和解题思路，我尽量讲明白。',
      essay: '把英语作文贴进来，我从语法、结构、得分点给你批改。',
      plan: '告诉我你的目标和剩余时间，帮你排复习计划。',
      review: '说说今天学了什么，帮你复盘效率和问题。',
      interview: '选择中文或英文，告诉我报考专业，逐轮练习问答。',
    })[scene.value] || '',
)

// 空态起步问题：点一下填入输入框，降低"不知道问什么"的门槛
const suggestions = computed(
  () =>
    ({
      kaoyan: [
        '等价无穷小什么时候不能直接替换？',
        '408 进程调度几种算法怎么区分？',
        '英语阅读定位题总错，怎么练？',
      ],
      general: ['最近总焦虑学不进去，怎么调整？', '每天学多久比较合理？'],
      essay: ['帮我批改一篇英语大作文', '作文开头怎么写更稳？'],
      plan: ['我 10 月才开始复习，帮我排个计划', '帮我安排这周的 408 复习'],
      review: ['帮我复盘今天的学习', '最近效率下降，帮我找原因'],
      interview: ['用中文开始复试模拟，请先问我报考专业', '用英文开始复试模拟，从自我介绍开始'],
    })[scene.value] || [],
)

const composerEl = ref(null)
function resizeComposer() {
  const el = composerEl.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = Math.max(40, Math.min(el.scrollHeight, 144)) + 'px'
}
function onComposerKeydown(event) {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
    event.preventDefault()
    send()
  }
}
function useSuggestion(text) {
  input.value = text
  nextTick(() => composerEl.value?.focus())
}

async function scrollBottom() {
  await nextTick()
  if (scrollEl.value) {
    scrollEl.value.scrollTop = scrollEl.value.scrollHeight
    atBottom.value = true
  }
}

// 是否停留在对话底部：流式输出只在底部时自动跟随，向上翻看不被抢滚动
const atBottom = ref(true)
function onScroll() {
  const el = scrollEl.value
  if (!el) return
  atBottom.value = el.scrollHeight - el.scrollTop - el.clientHeight < 64
}
function stopGeneration() {
  if (!controller || !account.isCurrent()) return
  const run = activeRun
  controller.abort()
  if (!run) {
    const pending = pendingWallet.value
    if (pending && pending.request.requestId === activeWalletRequestId)
      rememberStopBeforeRun(pending).catch(() => {})
    return
  }
  if (conversationId.value) {
    const key = 'ai:stopped:' + conversationId.value
    db.transaction('rw', db.kv, async () => {
      account.assertCurrent()
      const saved = (await db.kv.get(key))?.value || []
      await db.kv.put({ key, value: [...new Set([...saved, run.messageId])] })
    }).catch(() => {})
  }
  cancelRun(run)
}

async function cancelRun({ messageId, runId }) {
  const pending = pendingWallet.value
  try {
    const result = await aiPlatform.cancel(messageId, runId)
    if (account.isCurrent() && result?.state === 'canceled' && pending?.runId === runId) {
      await clearPendingWallet(pending.request)
    }
  } catch {
    if (alive && account.isCurrent()) toast('已停止读取，服务端停止状态暂未确认。')
  }
}
// Retry appends a new attempt, matching persistent history after reload.
async function retry(m) {
  if (sending.value || historyPending.value) return
  if (m.walletReplay && isolatedText.value) {
    return send({
      content: m.walletReplay.content,
      rows: [],
      walletRequest: m.walletReplay,
      replayReply: m,
      requote: m.walletRequote,
    })
  }
  const index = messages.value.indexOf(m)
  const prev = messages.value[index - 1]
  if (index < 0 || !prev || prev.role !== 'user') return toast('未找到对应的问题')
  await send({
    content: prev.content,
    rows: (prev.image_keys || []).map((key) => ({ key })),
    documents: prev.documents || [],
  })
}
function continueAnswer(reply) {
  if (messages.value.at(-1) !== reply) return
  return send({ content: '请从上一条回答中断的位置继续，不要重复已输出的内容。', rows: [] })
}
function wasTruncated(event) {
  return (
    event.state === 'truncated' ||
    event.truncated === true ||
    ['length', 'max_tokens'].includes(event.finish_reason) ||
    String(event.message || '').includes('回答达到模型输出上限')
  )
}

// 读取配置失败与"没有权限/没配Key"分开，前者给重试而不是误导去配 Key
const configError = ref('')
const configLoading = ref(false)
const blocked = computed(() => {
  if (platform.value) return ''
  if (personalApiRetired.value) return 'platform'
  if (configError.value) return 'error'
  if (configLoading.value && !keyReady.value) return 'loading'
  if (!access.value) return 'vip'
  if (!keyReady.value) return 'key'
  return ''
})

async function loadConfig() {
  if (configLoading.value) return
  configLoading.value = true
  configError.value = ''
  try {
    const cfg = await aiApi.enabled()
    if (!alive || !account.isCurrent()) return
    if (cfg.personal_api_enabled === false) personalApiRetired.value = true
    enabled.value = cfg.enabled
    features.value = cfg
    keyReady.value = !!cfg.enabled
    // P5：免费用户靠当日免费额度也能对话；额度用完（free_remaining=0 且无
    // VIP/授权）才进 vip 引导，不是一刀切挡在门外。
    access.value = cfg.access !== false || (cfg.free_remaining ?? 0) > 0
    if (access.value && !keyReady.value && !personalApiRetired.value && !platform.value) {
      if (catalogRequest) await catalogRequest
      if (!alive || !account.isCurrent()) return
      if (!personalApiRetired.value && !platform.value) {
        const k = await aiApi.key()
        if (!alive || !account.isCurrent()) return
        keyReady.value = !!k.configured
      }
    }
    refreshUsage()
    const sc = await aiApi.scenes()
    if (!alive || !account.isCurrent()) return
    if (Array.isArray(sc) && sc.length) {
      const iconMap = {
        general: MessageCircle,
        kaoyan: Cpu,
        essay: PenLine,
        plan: CalendarClock,
        review: RotateCcw,
        interview: GraduationCap,
      }
      scenes.value = sc.map((x) => ({ ...x, icon: iconMap[x.key] || Sparkles }))
    }
  } catch (e) {
    configError.value = e.message || 'AI 配置读取失败，请检查网络后重试'
  } finally {
    configLoading.value = false
  }
}

function pendingWalletKey(id) {
  return `ai:pending-wallet:${id}`
}

async function rememberWalletRequest(request) {
  const key = pendingWalletKey(request.conversationId)
  const saved = await db.transaction('rw', db.kv, async () => {
    account.assertCurrent()
    const existing = await db.kv.get(key)
    if (existing) return existing.value
    const value = { request: { ...request } }
    await db.kv.put({ key, value })
    return value
  })
  if (alive && account.isCurrent() && conversationId.value === request.conversationId)
    pendingWallet.value = saved
  if (saved.request.requestId !== request.requestId) throw new Error('该会话有待恢复的请求')
}

function updatePendingWalletRun(request, runId) {
  if (!account.isCurrent()) return
  const key = pendingWalletKey(request.conversationId)
  if (pendingWallet.value?.request.requestId === request.requestId) {
    pendingWallet.value = { request: { ...request }, runId }
  }
  db.transaction('rw', db.kv, async () => {
    const saved = await db.kv.get(key)
    if (account.isCurrent() && saved?.value?.request.requestId === request.requestId) {
      await db.kv.put({ key, value: { ...saved.value, runId } })
    }
  }).catch(() => {})
}

async function rememberStopBeforeRun(pending) {
  const key = pendingWalletKey(pending.request.conversationId)
  if (pendingWallet.value?.request.requestId === pending.request.requestId) {
    pendingWallet.value = { ...pendingWallet.value, stopRequested: true }
  }
  await db.transaction('rw', db.kv, async () => {
    const saved = await db.kv.get(key)
    if (account.isCurrent() && saved?.value?.request.requestId === pending.request.requestId) {
      await db.kv.put({ key, value: { ...saved.value, stopRequested: true } })
    }
  })
}

async function clearPendingWallet(request) {
  if (!account.isCurrent()) return
  const key = pendingWalletKey(request.conversationId)
  await db.transaction('rw', db.kv, async () => {
    const saved = await db.kv.get(key)
    if (account.isCurrent() && saved?.value?.request.requestId === request.requestId)
      await db.kv.delete(key)
  })
  if (
    alive &&
    account.isCurrent() &&
    pendingWallet.value?.request.requestId === request.requestId
  ) {
    pendingWallet.value = null
    walletRecoveryError.value = ''
  }
}

function reconcilePendingWallet() {
  const pending = pendingWallet.value
  if (!pending?.runId) return
  const match = messages.value.find((message) => message.runId === pending.runId)
  if (
    match &&
    !match.historyActive &&
    (match.truncated ||
      ['succeeded', 'truncated', 'failed', 'canceled', 'interrupted'].includes(match.state))
  ) {
    clearPendingWallet(pending.request).catch(() => {})
  }
}

const walletRejection = {
  40928: '当前价目或预算不可用，请稍后刷新额度。',
  42928: '当前服务预算已用尽，请稍后再试。',
  42927: '该模型渠道正在限流或冷却，请稍后重试。',
  40220: '研时额度不足，当前请求没有生成回答。',
  40421: '研时额度报价不存在，请重新发送原问题。',
  40923: '研时额度报价已失效（有效期两分钟，或会话上下文已变化），请重新获取报价后重试。',
}

const freeAIRejection = {
  40925: '免费 AI 暂不可用，请联系管理员检查免费额度配置和暂停状态。',
  42925: '今日免费 AI 用量已达上限。',
  42926: '免费 AI 服务暂时达到用量上限，请稍后再试。',
}

async function recoverWalletRequest() {
  const pending = pendingWallet.value
  if (
    !pending ||
    !isolatedText.value ||
    walletError.value ||
    walletRecovering.value ||
    sending.value ||
    loadingConversation.value ||
    historyPending.value ||
    !account.isCurrent()
  )
    return
  const generation = conversationGeneration
  walletRecoveryController = new AbortController()
  walletRecovering.value = true
  walletRecoveryError.value = ''
  let terminal = false
  try {
    await aiPlatform.chatStream(
      pending.request,
      (event) => {
        if (!alive || !account.isCurrent()) return
        if (event.type === 'status' && event.run_id)
          updatePendingWalletRun(pending.request, event.run_id)
        if (event.type === 'done' || event.type === 'error') terminal = true
      },
      { signal: walletRecoveryController.signal },
    )
    if (!alive || !account.isCurrent()) return
    if (terminal) {
      await clearPendingWallet(pending.request)
      if (generation === conversationGeneration)
        await openConversation(pending.request.conversationId)
      refreshWallet()
    }
  } catch (error) {
    if (!alive || !account.isCurrent() || generation !== conversationGeneration) return
    const rejection = freeAIRejection[error.code] || walletRejection[error.code]
    // The gateway checks for an existing run before validating the quote or reserving credits.
    if (rejection && !pendingWallet.value?.runId) {
      await clearPendingWallet(pending.request)
      if (!alive || !account.isCurrent() || generation !== conversationGeneration) return
      if (error.code === 40923 || error.code === 40421) recoveredQuoteRetry.value = pending.request
      if (!input.value && !attachments.value.length && !documents.value.length) {
        input.value = pending.request.content
        persistDraft()
      }
      refreshWallet()
      toast(rejection)
      return
    }
    walletRecoveryError.value = error.message || '恢复请求失败，请稍后重试'
  } finally {
    walletRecovering.value = false
    walletRecoveryController = null
  }
}

async function send(attempt) {
  const draftSend = !attempt
  const draftText = input.value
  const selected = attempt?.rows || [...attachments.value]
  const files = attempt?.documents || (draftSend ? [...documents.value] : [])
  const content =
    attempt?.content ||
    input.value.trim() ||
    (files.length
      ? '请概括这些文档的要点。'
      : selected.length
        ? '请分析这些题目图片，并讲解思路与易错点。'
        : '')
  if (
    !content ||
    sending.value ||
    transcribing.value ||
    loadingConversation.value ||
    historyPending.value ||
    blocked.value ||
    !account.isCurrent()
  )
    return
  if (walletRecovering.value || (pendingWalletBlocksSend.value && !attempt?.walletRequest))
    return toast('请先恢复当前会话的上一条请求')
  if (messageTooLong(content)) return toast(messageLimitText())
  if (files.length && !canUseDocuments.value)
    return toast('当前文档问答不可用，请移除文档或稍后再试')
  if (walletError.value) return toast('暂时无法确认研时额度，请刷新模型目录')
  if (creditBlock.value && !attempt?.walletRequest) return toast(creditBlock.value)
  if (privacyLocked.value) return toast(privacyMessage.value)
  if (catalogLoading.value || modelUnavailable.value || (modelId.value && !platform.value)) {
    return toast('所选模型暂不可用，请检查模型目录')
  }
  if (!platform.value && !enabled.value) return toast('请先配置现有 AI 服务')
  if (selected.length && !canUseVision.value)
    return toast('当前模型不可发送图片，请切换模型或移除题图')
  if (selected.some((row) => !row.key)) return toast('有图片尚未上传成功，请重试或移除该图片')
  const imageKeys = selected.map((row) => row.key)
  const usingPlatform = platform.value
  const useWallet = isolatedText.value
  const learningRecords = !useWallet && !files.length && useLearningRecords.value
  const useLearningOptOut = supportsLearningOptOut.value
  const manualModelId = modelId.value
  const selectedModelId =
    useWallet && !manualModelId && catalog.value?.automatic_routing
      ? 'auto'
      : currentModel.value?.id
  const sendTools = learningRecords && canUseTools.value && useTools.value
  const independentSearch = publicSearch.value
  const sendSearch = (independentSearch || learningRecords) && canUseSearch.value && useSearch.value
  const recovered = recoveredQuoteRetry.value
  const reuseRecovered =
    draftSend &&
    useWallet &&
    recovered?.conversationId === conversationId.value &&
    recovered.content === content &&
    recovered.modelId === selectedModelId &&
    recovered.scene === scene.value
  const quoteRetry = attempt?.requote || reuseRecovered
  const replayRequest = attempt?.walletRequest || (reuseRecovered ? recovered : null)
  const selectedScene = replayRequest?.scene || attempt?.scene || scene.value
  scene.value = selectedScene
  closeMenu()
  if (draftSend) {
    input.value = ''
    attachments.value = []
    documents.value = []
    persistDraft()
  }
  visualState.value = 'thinking'
  const question = reactive({ role: 'user', content, image_keys: imageKeys, documents: files })
  if (!attempt?.replayReply) messages.value.push(question)
  sending.value = true
  documentPending.value = !!files.length
  const reply =
    attempt?.replayReply || reactive({ role: 'assistant', content: '', tools: [], sources: [] })
  const previousReply = attempt?.replayReply ? { ...reply } : null
  let declinedCoverage = false
  Object.assign(reply, {
    streaming: true,
    provisional: false,
    failed: false,
    aborted: false,
    error: '',
    walletReplay: null,
    walletRequote: false,
  })
  if (!attempt?.replayReply) messages.value.push(reply)
  controller = new AbortController()
  const { signal } = controller
  let completed = false
  let walletRequest
  let requestDispatched = false
  let walletTerminal = false
  let replayedText = false
  scrollBottom()
  try {
    contextWarning.value = ''
    if (learningRecords) {
      await waitForSync()
      signal.throwIfAborted()
      const synced = await syncNow()
      contextWarning.value =
        synced === true
          ? ''
          : '学习数据未完整同步，本次回答可能没有包含你刚做的修改。可以重试同步后重新提问。'
    }
    signal.throwIfAborted()
    if (!alive || !account.isCurrent()) return
    if (!conversationId.value) {
      const title = useWallet ? Array.from(content.trim()).slice(0, 20).join('') : ''
      const convo = await aiApi.createConversation({
        scene: selectedScene,
        ...(title ? { title } : {}),
      })
      if (!alive || !account.isCurrent()) return
      moveDraftTo(convo.id)
      if (title) conversationTitle.value = convo.title || title
      if (manualModelId) saveModel(manualModelId, convo.id)
      if (modelChoices.value.new) saveModel('', 'new')
    }
    signal.throwIfAborted()
    const onEvent = (evt) => {
      if (!alive || !account.isCurrent() || signal.aborted) return
      if (evt.run_id) reply.runId = evt.run_id
      if (evt.receipt) reply.receipt = evt.receipt
      if (evt.type === 'status' && evt.message_id && evt.run_id) {
        activeRun = { messageId: evt.message_id, runId: evt.run_id }
        reply.id = evt.message_id
        if (walletRequest) {
          updatePendingWalletRun(walletRequest, evt.run_id)
          refreshWallet()
        }
      } else if (evt.type === 'delta') {
        visualState.value = 'delivering'
        if (attempt?.replayReply && !replayedText) reply.content = ''
        replayedText = true
        if (evt.provisional === true) reply.provisional = true
        reply.content += evt.text
        if (atBottom.value) scrollBottom()
      } else if (evt.type === 'error') {
        walletTerminal = true
        if (evt.discard_provisional || reply.provisional) {
          reply.content = ''
          reply.provisional = false
        }
        reply.truncated = wasTruncated(evt)
        reply.aborted = evt.state === 'canceled'
        reply.failed = !reply.truncated && !reply.aborted
        reply.error = reply.failed ? evt.message : ''
        if (evt.message_id) reply.id = evt.message_id
      } else if (evt.type === 'done') {
        walletTerminal = true
        completed = true
        if (reply.provisional && typeof evt.reply === 'string') reply.content = evt.reply
        reply.provisional = false
        reply.streaming = false
        Object.assign(reply, {
          id: evt.message_id,
          truncated: wasTruncated(evt),
          suggested_tasks: evt.suggested_tasks || [],
          draft_tasks: evt.draft_tasks || [],
          suggested_focus: evt.suggested_focus || null,
          task_source: evt.task_source || (evt.suggested_tasks?.length ? 'code_block' : 'none'),
          tools: evt.tools || [],
          sources: evt.sources || [],
        })
        if (evt.conversation_id) moveDraftTo(evt.conversation_id)
        if (evt.title) conversationTitle.value = evt.title
      }
    }
    if (usingPlatform) {
      const payload = replayRequest
        ? {
            ...replayRequest,
            imageKeys: [...(replayRequest.imageKeys || [])],
          }
        : {
            modelId: selectedModelId,
            learningRecords,
            supportsLearningOptOut: useLearningOptOut,
            scene: selectedScene,
            content,
            conversationId: conversationId.value,
            imageKeys,
            useTools: sendTools,
            useSearch: sendSearch,
            publicSearch: independentSearch,
            ...(useWallet ? { requestId: crypto.randomUUID() } : {}),
          }
      if (useWallet) {
        if (quoteRetry || !replayRequest) {
          walletRequest = payload
          delete payload.quoteId
          const quote = await aiPlatform.quote(payload)
          signal.throwIfAborted()
          if (!alive || !account.isCurrent()) return
          if (quote) {
            const coverage = quote.history_coverage
            if (
              ['byte_limit', 'turn_limit', 'scan_limit'].includes(coverage?.omitted_by) &&
              Number.isInteger(coverage.included_turns) &&
              coverage.included_turns >= 0
            ) {
              const kept = coverage.included_turns
              const notice =
                coverage.omitted_by === 'scan_limit'
                  ? `本次带入 ${kept} 轮问答，历史扫描达到上限，可能有更早的问答未带入。`
                  : kept
                    ? `报价检查时，本次仅带入最近 ${kept} 轮完整问答，部分旧问答未带入。`
                    : '报价检查时，本次未带入之前的问答。'
              const proceed = await askConfirm(notice + ' 可以返回补充需要沿用的条件。', {
                confirmLabel: '继续发送',
                cancelLabel: '返回补充',
              })
              signal.throwIfAborted()
              if (!alive || !account.isCurrent()) return
              if (!proceed) {
                declinedCoverage = true
                return
              }
            }
            if (Date.parse(quote.expires_at) <= Date.now()) {
              throw Object.assign(new Error(walletRejection[40923]), { status: 409, code: 40923 })
            }
            payload.quoteId = quote.quote_id
            isolatedFree.value = quote.policy_version === 'isolated-free-text-v1'
          }
        }
        await rememberWalletRequest(payload)
        walletRequest = payload
        if (reuseRecovered) recoveredQuoteRetry.value = null
        signal.throwIfAborted()
      }
      activeWalletRequestId = walletRequest?.requestId
      requestDispatched = true
      if (files.length) {
        const result = await aiPlatform.documentChat(payload, files)
        if (!alive || !account.isCurrent()) return
        if (typeof result?.reply !== 'string') throw new Error('文档问答未返回有效回答')
        reply.content = result.reply
        onEvent({ ...result, type: 'done' })
        question.documents = files.map(({ id, name }) => ({ id, name }))
      } else {
        await aiPlatform.chatStream(payload, onEvent, { signal })
      }
    } else {
      requestDispatched = true
      await aiApi.chatStream(
        {
          scene: selectedScene,
          content,
          image_keys: imageKeys,
          conversation_id: conversationId.value,
          use_tools: sendTools,
          use_search: sendSearch,
        },
        onEvent,
        { signal },
      )
    }
    signal.throwIfAborted()
  } catch (e) {
    if (!completed) {
      if (signal.aborted || e?.name === 'AbortError') {
        reply.aborted = true
        if (walletRequest && !requestDispatched && (!replayRequest || quoteRetry))
          walletTerminal = true
        const pending = pendingWallet.value
        if (
          requestDispatched &&
          walletRequest &&
          pending?.request.requestId === walletRequest.requestId &&
          pending.stopRequested &&
          !pending.runId
        )
          reply.walletReplay = walletRequest
      } else {
        reply.failed = true
        const rejection =
          (usingPlatform && freeAIRejection[e.code]) || (useWallet && walletRejection[e.code])
        reply.error = rejection || e.message || '请求未完成'
        if (walletRequest) {
          if (rejection && !pendingWallet.value?.runId) {
            walletTerminal = true
            if ([40421, 40923].includes(e.code)) {
              reply.walletReplay = walletRequest
              reply.walletRequote = true
            }
          } else if (
            !requestDispatched ||
            replayRequest ||
            !e.status ||
            e.status >= 500 ||
            e.code === 40922
          ) {
            reply.walletReplay = walletRequest
            reply.walletRequote = !requestDispatched
            if (!requestDispatched) walletTerminal = true
          } else walletTerminal = true
        }
        if (usingPlatform && (e.status === 403 || e.status === 404 || e.status === 409))
          loadCatalog()
      }
    }
  } finally {
    if (walletRequest && walletTerminal) await clearPendingWallet(walletRequest).catch(() => {})
    if (reply.provisional && !completed) {
      reply.content = ''
      reply.provisional = false
      if (reply.aborted) reply.error = '未确认的回复未保存，免费用量与供应商费用待核对'
      if (!reply.failed && !reply.aborted) {
        reply.failed = true
        reply.error = '未收到完整回复与用量确认，请重试'
      }
    }
    reply.streaming = false
    controller = null
    activeRun = null
    activeWalletRequestId = null
    documentPending.value = false
    sending.value = false
    visualState.value = 'idle'
    if (alive && account.isCurrent()) {
      refreshUsage()
      if (useWallet) refreshWallet()
      if (reply.truncated && reply.id && conversationId.value) {
        const key = 'ai:truncation:' + conversationId.value
        db.transaction('rw', db.kv, async () => {
          const saved = (await db.kv.get(key))?.value || []
          await db.kv.put({ key, value: [...new Set([...saved, reply.id])] })
        }).catch(() => {})
      }
      if (declinedCoverage) {
        if (previousReply) Object.assign(reply, previousReply)
        else
          messages.value = messages.value.filter(
            (message) => message !== question && message !== reply,
          )
      }
      const stoppedBeforeDispatch = (declinedCoverage || reply.aborted) && !requestDispatched
      if (
        draftSend &&
        (reply.failed || stoppedBeforeDispatch) &&
        !input.value &&
        !attachments.value.length &&
        !documents.value.length
      ) {
        input.value = stoppedBeforeDispatch ? draftText : content
        attachments.value = selected
        documents.value = files
        if (stoppedBeforeDispatch)
          messages.value = messages.value.filter(
            (message) => message !== question && message !== reply,
          )
        persistDraft()
      }
      if (conversationId.value) {
        historyFetched.value = false
        loadDesktopHistory()
      }
      if (atBottom.value) scrollBottom()
    }
  }
}

async function newChat(s) {
  if (sending.value) return
  closeMenu()
  recognition?.abort()
  const generation = ++conversationGeneration
  taskPreview.value = null
  historyRefreshError.value = ''
  clearTimeout(historyPoll)
  if (conversationId.value !== null) {
    loadingConversation.value = true
    const draft = await readDraft(null)
    if (!alive || !account.isCurrent() || generation !== conversationGeneration) return
    switchDraft(null, draft)
  }
  loadingConversation.value = false
  if (s) scene.value = s
  conversationTitle.value = ''
  parentConversationId.value = null
  pendingWallet.value = null
  walletRecoveryError.value = ''
  messages.value = []
  closeHistory()
  visualState.value = 'idle'
}
function changeScene(s) {
  if (sending.value || loadingConversation.value) return
  scene.value = s
  // P3-c：复盘优先走今日总结工具；工具可用时切到复盘自动勾选，用户可再取消。
  if (s === 'review' && useLearningRecords.value && canUseTools.value) useTools.value = true
}
async function retryContextSync() {
  if (retryingSync.value) return
  retryingSync.value = true
  try {
    await waitForSync()
    contextWarning.value =
      (await syncNow()) === true
        ? '同步已恢复；已有回答可能基于旧摘要，请重新提问以使用最新数据。'
        : '同步仍未完成，账号摘要可能不是最新。'
  } finally {
    retryingSync.value = false
  }
}

function closeHistory() {
  if (!showHistory.value) return
  showHistory.value = false
  nextTick(() => historyTrigger.value?.focus({ preventScroll: true }))
}
function onHistoryKeydown(event) {
  if (historyRemovalConfirm.value) return
  if (event.key === 'Escape') {
    event.stopPropagation()
    closeHistory()
  }
  if (event.key !== 'Tab') return
  const buttons = event.currentTarget.querySelectorAll(
    'button:not([disabled]), input:not([disabled])',
  )
  const first = buttons[0]
  const last = buttons[buttons.length - 1]
  if (event.shiftKey ? event.target !== first : event.target !== last) return
  event.preventDefault()
  const next = event.shiftKey ? last : first
  next?.focus({ preventScroll: true })
}

async function loadHistory(open = true) {
  if (open === true && !showHistory.value) {
    closeMenu()
    showHistory.value = true
    nextTick(() => historyCloseButton.value?.focus({ preventScroll: true }))
  }
  if (historyLoading.value) return
  const generation = ++historyGeneration
  historyLoading.value = true
  historyError.value = ''
  try {
    const rows = await aiApi.conversations()
    if (!alive || !account.isCurrent() || generation !== historyGeneration) return
    if (!Array.isArray(rows)) throw new Error('历史会话数据无效，请重试')
    historyList.value = rows
    historyFetched.value = true
  } catch (e) {
    if (alive && generation === historyGeneration)
      historyError.value = e.message || '历史会话读取失败'
  } finally {
    if (generation === historyGeneration) historyLoading.value = false
  }
}
function loadDesktopHistory() {
  if (window.matchMedia?.('(min-width: 960px)').matches && !historyFetched.value) loadHistory(false)
}

async function openConversation(id) {
  if (sending.value) return
  closeMenu()
  recognition?.abort()
  const generation = ++conversationGeneration
  loadingConversation.value = true
  taskPreview.value = null
  try {
    const [data, localTruncation, savedWallet, localStops] = await Promise.all([
      aiApi.conversation(id),
      db.kv.get('ai:truncation:' + id).catch(() => null),
      db.kv.get(pendingWalletKey(id)).catch(() => null),
      db.kv.get('ai:stopped:' + id).catch(() => null),
    ])
    if (!alive || !account.isCurrent() || generation !== conversationGeneration) return
    if (id !== conversationId.value) {
      const draft = await readDraft(id)
      if (!alive || !account.isCurrent() || generation !== conversationGeneration) return
      switchDraft(data.id, draft)
    }
    parentConversationId.value = data.parent_id ?? null
    conversationTitle.value = data.title
    scene.value = data.scene || 'general'
    messages.value = historyMessages(data.messages || [], localTruncation?.value, localStops?.value)
    pendingWallet.value = savedWallet?.value ?? null
    for (const message of messages.value) {
      if (message.aborted && message.historyActive && message.runId)
        cancelRun({ messageId: message.id, runId: message.runId })
    }
    walletRecoveryError.value = ''
    reconcilePendingWallet()
    historyRefreshError.value = ''
    closeHistory()
    visualState.value = 'idle'
    scrollBottom()
    return true
  } catch (e) {
    if (alive && generation === conversationGeneration) toast(e.message)
  } finally {
    if (generation === conversationGeneration) {
      loadingConversation.value = false
      scheduleHistoryRefresh()
    }
  }
}

async function branchFrom(message) {
  if (branchBusy.value || sending.value || loadingConversation.value) return
  const cid = conversationId.value
  const generation = conversationGeneration
  const selectedModel = modelId.value
  const key = `${cid}/${message.id}`
  branchBusy.value = true
  try {
    if (!branchRequests.has(key)) branchRequests.set(key, crypto.randomUUID())
    const branch = await aiApi.branchConversation(cid, {
      message_id: message.id,
      request_id: branchRequests.get(key),
    })
    if (!alive || !account.isCurrent()) return
    // A list request started before creation can otherwise erase the new entry.
    ++historyGeneration
    historyLoading.value = false
    historyList.value = [branch, ...historyList.value.filter((row) => row.id !== branch.id)]
    if (selectedModel) saveModel(selectedModel, branch.id)
    if (generation !== conversationGeneration || sending.value) return
    if (await openConversation(branch.id)) branchRequests.delete(key)
  } catch (error) {
    if (alive && account.isCurrent() && generation === conversationGeneration) {
      toast(error.message || '分支创建失败，请重试')
    }
  } finally {
    branchBusy.value = false
  }
}

function historyMessages(rows, truncatedIds = [], stoppedIds = []) {
  return rows.map((m) => {
    const aborted = !!m.aborted || m.state === 'canceled' || stoppedIds.includes(m.id)
    const truncated = !aborted && (wasTruncated(m) || truncatedIds.includes(m.id))
    const historyActive =
      m.role === 'assistant' && ['waiting_first_token', 'streaming', 'reserved'].includes(m.state)
    return {
      state: m.state,
      inherited: !!m.inherited,
      historyActive,
      runId: m.run_id,
      failed:
        !aborted && !truncated && (m.failed || m.state === 'failed' || m.state === 'interrupted'),
      aborted,
      truncated,
      error: !aborted && (m.failed || m.state === 'interrupted') ? m.reason : '',
      task_import: m.task_import || { state: 'not_imported' },
      id: m.id,
      suggested_tasks: m.suggested_tasks || [],
      suggested_focus: m.draft_focus || null,
      draft_tasks: m.draft_tasks || [],
      task_source: m.task_source || (m.suggested_tasks?.length ? 'code_block' : 'none'),
      role: m.role,
      content: m.content,
      image_keys: m.image_keys || [],
      tools: m.tools || [],
      sources: m.sources || [],
    }
  })
}

function scheduleHistoryRefresh() {
  clearTimeout(historyPoll)
  if (alive && !document.hidden && !loadingConversation.value && historyPending.value) {
    historyPoll = setTimeout(refreshHistoryStatus, 3000)
  }
}
async function refreshHistoryStatus() {
  if (
    historyRefreshing.value ||
    sending.value ||
    loadingConversation.value ||
    !historyPending.value ||
    !account.isCurrent()
  )
    return
  const id = conversationId.value
  const generation = conversationGeneration
  historyRefreshing.value = true
  historyRefreshError.value = ''
  try {
    const data = await aiApi.conversation(id)
    if (
      !alive ||
      !account.isCurrent() ||
      generation !== conversationGeneration ||
      id !== conversationId.value
    )
      return
    const truncated = messages.value
      .filter((message) => message.truncated)
      .map((message) => message.id)
    const stopped = messages.value.filter((message) => message.aborted).map((message) => message.id)
    messages.value = historyMessages(data.messages || [], truncated, stopped)
    reconcilePendingWallet()
    if (!historyPending.value && isolatedText.value) refreshWallet()
    if (atBottom.value) scrollBottom()
  } catch (error) {
    if (!alive || generation !== conversationGeneration) return
    historyRefreshError.value = error.message || '暂时无法读取生成状态'
  } finally {
    historyRefreshing.value = false
    scheduleHistoryRefresh()
  }
}

async function loadReceipt(message) {
  if (!message.runId || message.receiptLoading || !account.isCurrent()) return
  message.receiptLoading = true
  try {
    const receipt = await aiPlatform.receipt(message.runId)
    if (alive && account.isCurrent()) message.receipt = receipt
  } catch (error) {
    if (alive && account.isCurrent()) toast(error.message || '收据暂不可用')
  } finally {
    message.receiptLoading = false
  }
}

async function removeConversation(id) {
  if (historyRemovalConfirm.value) return
  historyRemovalConfirm.value = true
  let confirmed
  try {
    confirmed = await askConfirm('删除这条对话？分支中引用的本对话消息也会移除，此操作无法撤销。')
  } finally {
    historyRemovalConfirm.value = false
  }
  if (!confirmed || !alive || !account.isCurrent()) return
  try {
    await aiApi.deleteConversation(id)
    if (!alive || !account.isCurrent()) return
    nextTick(() => historyCloseButton.value?.focus({ preventScroll: true }))
    historyList.value = historyList.value.filter((c) => c.id !== id)
    if (Object.hasOwn(modelChoices.value, id)) {
      const choices = { ...modelChoices.value }
      delete choices[id]
      modelChoices.value = choices
      if (account.isCurrent())
        db.kv.put({ key: 'ai:model-choices', value: choices }).catch(() => {})
    }
    db.kv.delete('ai:truncation:' + id).catch(() => {})
    db.kv.delete('ai:stopped:' + id).catch(() => {})
    db.kv.delete(pendingWalletKey(id)).catch(() => {})
    if (conversationId.value === id) {
      clearTimeout(draftTimer)
      draftChanged = false
      newChat()
    } else if (parentConversationId.value === id || messages.value.some((m) => m.inherited)) {
      await openConversation(conversationId.value)
    }
    deleteDraft(id)
  } catch (e) {
    toast(e.message)
  }
}

// 复制回答：Markdown 原文复制，便于贴到笔记里
function copyAnswer(m) {
  if (!m?.content) return
  copyToClipboard(m.content, '回答已复制')
}

onMounted(async () => {
  colorMedia?.addEventListener('change', systemThemeChanged)
  motionMedia?.addEventListener('change', motionChanged)
  window.visualViewport?.addEventListener('resize', viewportChanged)
  window.visualViewport?.addEventListener('scroll', viewportChanged)
  window.addEventListener('resize', viewportChanged)
  window.addEventListener('resize', loadDesktopHistory)
  document.addEventListener('pointerdown', closeOutside)
  document.addEventListener('visibilitychange', scheduleHistoryRefresh)
  viewportChanged()
  loadCatalog()
  loadConfig()
  loadDesktopHistory()
  try {
    const [draft, models] = await Promise.all([readDraft(null), db.kv.get('ai:model-choices')])
    if (!alive || !account.isCurrent()) return
    if (models?.value) modelChoices.value = { ...models.value, ...modelChoices.value }
    if (!draftChanged && conversationId.value === null) applyDraft(draft)
  } catch {
    /* 本地数据读取失败不影响正常对话 */
  }
})

let draftTimer
let draftChanged = false
let applyingDraft = false

function draftKey(id) {
  return id === null ? 'ai:draft' : `ai:draft:${id}`
}
function draftTextKey(id) {
  return id === null ? draftSessionPrefix : `${draftSessionPrefix}:${id}`
}
async function readDraft(id) {
  const saved = (await db.kv.get(draftKey(id)).catch(() => null))?.value
  let text
  try {
    text = sessionStorage.getItem(draftTextKey(id))
  } catch {
    /* 使用 IndexedDB 草稿 */
  }
  // Session text is tab-local. Never attach another tab's files to a different prompt.
  if (text != null && text !== (saved?.content ?? '')) return { content: text }
  return { ...saved, content: text ?? saved?.content ?? '' }
}
function applyDraft(draft) {
  applyingDraft = true
  input.value = draft?.content ?? ''
  attachments.value = (draft?.images || []).slice(0, 4).map((image) => {
    if (image?.id)
      return uploadsById.get(image.id)?.row || { ...image, uploading: false, error: '' }
    return {
      id: uid(),
      key: typeof image === 'string' ? image : '',
      blob: typeof image === 'string' ? null : image,
      uploading: false,
      error: '',
    }
  })
  documents.value = (draft?.documents || []).slice(0, 2)
  applyingDraft = false
}
function deleteDraft(id) {
  try {
    sessionStorage.removeItem(draftTextKey(id))
  } catch {
    /* 无可用的会话存储 */
  }
  db.kv.delete(draftKey(id)).catch(() => {})
}
function storeDraftText() {
  try {
    sessionStorage.setItem(draftTextKey(conversationId.value), input.value)
  } catch {
    /* 使用 IndexedDB 草稿 */
  }
}
function persistDraft() {
  clearTimeout(draftTimer)
  if (!draftChanged || !account.isCurrent()) return
  draftChanged = false
  const images = attachments.value.map(({ id, key, blob }) => ({ id, key, blob }))
  const content = input.value
  const files = documents.value.map(({ id, name, blob }) => ({ id, name, blob }))
  const key = draftKey(conversationId.value)
  if (content.trim() || images.length || files.length) {
    db.kv
      .put({ key, version: uid('draft-'), value: { content, images, documents: files } })
      .catch(() => {})
  } else {
    db.kv.delete(key).catch(() => {})
  }
}
function switchDraft(id, draft) {
  persistDraft()
  conversationId.value = id
  applyDraft(draft)
}
function moveDraftTo(id) {
  const previous = conversationId.value
  if (id === previous || !account.isCurrent()) return
  conversationId.value = id
  for (const row of attachments.value) {
    const upload = uploadsById.get(row.id)
    if (upload) upload.conversation = id
  }
  // A first send can create its conversation after the user has started typing the next message.
  storeDraftText()
  draftChanged = true
  persistDraft()
  deleteDraft(previous)
}
watch(
  [input, documents, () => attachments.value.map((row) => row.key || row.blob)],
  () => {
    if (applyingDraft) return
    draftChanged = true
    clearTimeout(draftTimer)
    draftTimer = setTimeout(persistDraft, 400)
  },
  { flush: 'sync' },
)
watch(
  input,
  () => {
    if (!applyingDraft && account.isCurrent()) storeDraftText()
  },
  { flush: 'sync' },
)
watch(input, (value) => {
  nextTick(resizeComposer)
  if (!sending.value)
    visualState.value =
      value.trim() || document.activeElement === composerEl.value ? 'listening' : 'idle'
})
watch(useLearningRecords, (allowed) => {
  if (!allowed) {
    useTools.value = false
    if (!publicSearch.value) useSearch.value = false
    contextWarning.value = ''
  } else if (scene.value === 'review' && canUseTools.value) useTools.value = true
})
function previewTasks(message) {
  taskSelection.value = message.suggested_tasks.map((_, i) => i)
  taskEdits.value = message.suggested_tasks.map((task, index) => {
    const match =
      importSubjects.value.find((s) => s.id === task.subject_id) ||
      importSubjects.value.find((s) => s.name === task.subject_id)
    return {
      due_date: '',
      estimated_min: 0,
      accept_criteria: '',
      ...task,
      index,
      subject_id: match?.id || 'other',
    }
  })
  taskPreview.value = message
}
async function undoTasks(message) {
  if (
    importing.value ||
    !(await askConfirm('撤销本次导入？仅删除未修改、未完成的任务，其他任务保留。'))
  )
    return
  importing.value = true
  try {
    message.task_import = await aiApi.undoTasks(message.id)
    await waitForSync()
    await syncNow()
    toast(
      `已撤销${message.task_import.undo.deleted}项，保留${message.task_import.undo.kept.length}项（已修改、完成或删除）`,
    )
  } catch (e) {
    toast(e.message)
  } finally {
    importing.value = false
  }
}
function regenerateTasks(message) {
  const instructions =
    '请把上面的建议转换为可导入的任务清单，直接输出 yanshi_tasks JSON 代码块，字段为 title、accept_criteria、estimated_min、subject_id、due_date。未设日期可留空。参考内容：'
  return send({ scene: 'plan', content: instructions + message.content.slice(0, 2000), rows: [] })
}
async function importTasks() {
  if (!taskPreview.value || importing.value || !taskSelection.value.length) return
  const message = taskPreview.value
  const selected = [...taskSelection.value]
  importing.value = true
  try {
    const edits = selected.map((i) => ({ ...taskEdits.value[i] }))
    if (
      edits.some(
        (t) =>
          !t.title.trim() ||
          !Number.isInteger(t.estimated_min) ||
          t.estimated_min < 0 ||
          t.estimated_min > 1440,
      )
    )
      throw new Error('请检查任务标题和预计分钟（0–1440的整数）')
    const result = await aiApi.importTasks(message.id, selected, edits)
    message.task_import = result
    if (taskPreview.value === message) taskPreview.value = null
    await waitForSync()
    const synced = await syncNow()
    if (synced === true) toast('任务已导入，可在任务清单查看；重复确认不会重复新增')
    else {
      contextWarning.value =
        '任务已保存到云端，本机同步未完成。请重试同步后查看任务清单，不要重复导入。'
      toast('任务已导入云端；本机尚未同步，请重试同步')
    }
  } catch (e) {
    toast(e.message)
  } finally {
    importing.value = false
  }
}
</script>

<template>
  <div
    class="ai-wrap ai-assistant"
    :data-theme="darkTheme ? 'dark' : 'light'"
    :class="[
      'theme-' + theme,
      'state-' + visualState,
      { 'keyboard-open': keyboardOpen, 'reduce-motion': reducedMotion },
    ]"
    :style="{
      '--ai-visible-height': visibleHeight + 'px',
      '--ai-viewport-top': viewportTop + 'px',
      '--ai-bottom-gap': keyboardOpen ? '0px' : undefined,
    }"
  >
    <CopyFallback v-model="manualCopy" />
    <aside class="ai-history-panel" aria-label="会话列表" :inert="showHistory">
      <div class="ai-history-heading">
        <strong>我的对话</strong
        ><button
          class="icon-btn"
          title="刷新会话列表"
          aria-label="刷新会话列表"
          @click="loadHistory(false)"
        >
          <History :size="16" />
        </button>
      </div>
      <button class="btn btn-outline btn-block" :disabled="sending" @click="newChat()">
        <Plus :size="16" />新建对话
      </button>
      <input
        v-model="historySearch"
        type="search"
        class="ai-history-search"
        aria-label="搜索对话标题"
        placeholder="搜索对话标题"
      />
      <p v-if="historyLoading" role="status">正在读取…</p>
      <div v-else-if="historyError">
        <p>{{ historyError }}</p>
        <button class="btn btn-outline btn-sm" @click="loadHistory(false)">重试</button>
      </div>
      <p v-else-if="!historyList.length" class="msg-usage">还没有历史对话</p>
      <p v-else-if="!matchingHistory.length" class="msg-usage">没有匹配的对话</p>
      <div
        v-for="c in matchingHistory"
        :key="c.id"
        class="ai-history-entry"
        :class="{ on: c.id === conversationId }"
      >
        <button :disabled="sending" class="ai-history-select" @click="openConversation(c.id)">
          {{ c.title || '未命名对话' }}
        </button>
        <button
          class="hist-del"
          :disabled="sending"
          :aria-label="'删除对话：' + (c.title || '未命名对话')"
          @click="removeConversation(c.id)"
        >
          ×
        </button>
      </div>
      <p class="msg-usage">聊天记录仅本人可见</p>
    </aside>

    <div class="ai-workspace" :inert="showHistory">
      <div class="nav ai-nav">
        <div class="nav-brand">
          <span class="ai-brand-icon" aria-hidden="true"><Sparkles :size="22" /></span>
          <div class="nav-copy">
            <h1 class="nav-title">{{ appearance.config.brand_name }} AI</h1>
            <div class="nav-sub">{{ conversationTitle || '新对话' }}</div>
          </div>
        </div>
        <div class="nav-actions">
          <button
            v-if="parentConversationId"
            type="button"
            class="act-btn"
            :disabled="sending"
            @click="openConversation(parentConversationId)"
          >
            原对话
          </button>
          <button
            v-if="isolatedText"
            type="button"
            class="unbound-ai-wallet-summary"
            :class="{ 'wallet-low': !walletError && !isolatedFree && wallet?.available === 0 }"
            aria-label="刷新平台额度"
            @click="refreshWallet"
          >
            <span>{{
              walletError ? '额度暂不可读' : isolatedFree ? '免费使用' : '平台可用额度'
            }}</span>
            <strong v-if="!walletError && !isolatedFree && wallet?.available != null">{{
              wallet.available
            }}</strong>
          </button>
          <button
            class="icon-btn"
            title="新建对话"
            aria-label="新建对话"
            :disabled="sending"
            @click="newChat()"
          >
            <Plus :size="18" />
          </button>
          <button
            ref="historyTrigger"
            class="icon-btn history-trigger"
            title="历史对话"
            aria-label="历史对话"
            aria-controls="ai-history-dialog"
            :aria-expanded="showHistory"
            @click="loadHistory()"
          >
            <History :size="18" />
          </button>
          <button
            class="icon-btn"
            :title="`主题：${themeLabel}（点击切换）`"
            :aria-label="`切换主题，当前：${themeLabel}`"
            @click="cycleTheme"
          >
            <component :is="themeIcon" :size="17" />
          </button>
        </div>
      </div>

      <div class="scene-bar">
        <button
          v-for="s in scenes"
          :key="s.key"
          class="scene-chip"
          :class="{ on: s.key === scene }"
          :aria-pressed="s.key === scene"
          :title="`在当前对话中切换为${s.label}，保留聊天上下文`"
          :disabled="sending"
          @click="changeScene(s.key)"
        >
          <component :is="s.icon" :size="13" />{{ s.label }}
        </button>
      </div>

      <div v-if="contextWarning" class="context-warning" role="status">
        {{ contextWarning }}
        <button :disabled="retryingSync || sending" @click="retryContextSync">
          {{ retryingSync ? '同步中…' : '重试同步' }}
        </button>
      </div>

      <div ref="scrollEl" class="chat-scroll" @scroll.passive="onScroll">
        <div v-if="blocked && !messages.length" class="ai-guide">
          <p v-if="blocked === 'loading'" role="status">正在连接 AI 服务…</p>
          <div v-else-if="blocked === 'platform'">
            <p>{{ platformStatus }}</p>
            <p v-if="personalEntryDisabled">
              个人 API 密钥入口已停用，请联系管理员确认平台模型权限。
              <button
                type="button"
                class="act-btn"
                :disabled="checkingCredential"
                @click="checkLegacyCredential"
              >
                {{ checkingCredential ? '核对中…' : '检查并清除历史密钥' }}
              </button>
              <span role="status">{{ credentialNotice }}</span>
            </p>
            <button class="btn btn-outline" :disabled="catalogLoading" @click="loadCatalog">
              刷新模型目录
            </button>
          </div>
          <template v-else>
            <div class="guide-badge">
              <RefreshCw v-if="blocked === 'error'" :size="26" />
              <Crown v-else :size="26" />
            </div>
            <div class="guide-title">
              {{
                blocked === 'vip'
                  ? '今日免费次数已用完'
                  : blocked === 'error'
                    ? 'AI 服务暂时连不上'
                    : 'AI 服务暂不可用'
              }}
            </div>
            <div class="guide-desc">
              <template v-if="blocked === 'vip'">
                今日免费 AI 次数已用完，次日北京时间零点重置；开通
                VIP（月/季/年）可继续使用，开通走兑换码或管理员发放，不会自动扣费。
              </template>
              <template v-else-if="blocked === 'error'">
                {{ configError }}。网络恢复后点下方重新连接，不会影响已有历史对话。
              </template>
              <template v-else>
                AI 服务由平台统一配置。请联系管理员确认当前账号的服务权限。
              </template>
            </div>
            <button
              v-if="blocked === 'vip'"
              class="btn btn-accent btn-block"
              @click="router.push('/vip')"
            >
              <Crown :size="17" />开通 VIP
            </button>
            <button
              v-else-if="blocked === 'error'"
              class="btn btn-primary btn-block"
              :disabled="configLoading"
              @click="loadConfig"
            >
              <RefreshCw :size="17" />{{ configLoading ? '重新连接中…' : '重新连接' }}
            </button>
            <button v-else class="btn btn-primary btn-block" @click="router.push('/support')">
              联系客服
            </button>
            <button v-if="blocked === 'vip'" class="guide-link" @click="router.push('/requests')">
              没有邀请码？提交功能申请<ChevronRight :size="15" />
            </button>
          </template>
        </div>

        <div v-if="loadingConversation && !messages.length" class="skeleton-list" role="status">
          <span class="sr-only">正在读取所选对话，请稍候…</span>
          <div class="sk-msg">
            <div class="sk-ava"></div>
            <div class="sk-lines"><i></i><i></i><i class="short"></i></div>
          </div>
          <div class="sk-msg mine">
            <div class="sk-lines"><i class="short"></i></div>
          </div>
        </div>

        <div v-if="!messages.length && !blocked && !loadingConversation" class="chat-empty">
          <UnboundFluidVisual
            :mode="attachments.some((row) => row.uploading) ? 6 : transcribing ? 11 : 0"
          />
          <h2 class="empty-title">今天想先解决什么？</h2>
          <p class="empty-desc">{{ welcome }}</p>
          <div v-if="platform" class="empty-capabilities" aria-label="当前可用能力">
            <span class="empty-cap-chip">文本精讲</span>
            <span v-if="canUseVision" class="empty-cap-chip">图题识读</span>
            <span v-if="canUseDocuments" class="empty-cap-chip">PDF/文档解析</span>
            <span v-if="canUseSearch" class="empty-cap-chip">联网检索</span>
            <span v-if="canTranscribe" class="empty-cap-chip">音频转写</span>
          </div>
          <div v-if="suggestions.length" class="starter-list">
            <button
              v-for="text in suggestions"
              :key="text"
              class="starter"
              @click="useSuggestion(text)"
            >
              <span>{{ text }}</span><ChevronRight :size="14" class="starter-arrow" />
            </button>
          </div>
        </div>
        <div v-for="(m, i) in messages" :key="i" class="chat-msg" :class="m.role">
          <div v-if="m.role === 'assistant'" class="msg-ava" aria-hidden="true">
            <Sparkles :size="17" />
          </div>
          <div class="msg-main">
            <ul v-if="m.documents?.length" class="ai-document-list" aria-label="本次发送的文档">
              <li v-for="document in m.documents" :key="document.id">
                <FileText :size="15" />{{ document.name }}
              </li>
            </ul>
            <div v-if="m.image_keys?.length" class="ai-images">
              <BlobImage v-for="key in m.image_keys" :key="key" :src="key" alt="题目图片" />
            </div>
            <div
              v-if="m.content"
              class="bubble"
              :class="{
                answer: m.role === 'assistant',
                err: m.failed,
                muted: m.aborted,
                delivering: m.streaming && visualState === 'delivering',
              }"
            >
              <AiAnswer
                v-if="m.role === 'assistant' && m.content"
                :content="m.content"
                :streaming="m.streaming"
                :reduced="reducedMotion"
              />
              <div v-else-if="m.content" class="md" v-html="renderMarkdown(m.content)"></div>
              <span v-if="m.streaming" class="caret">▍</span>
            </div>
            <span v-if="m.provisional" class="msg-usage" role="status"
              >实时生成中 · 尚未确认完整用量</span
            >
            <span v-if="m.inherited" class="msg-usage">来自原对话</span>
            <button
              v-if="
                conversationId &&
                m.id &&
                m.role === 'assistant' &&
                m.content &&
                !m.streaming &&
                !m.historyActive &&
                !m.failed &&
                !m.aborted &&
                !m.truncated
              "
              type="button"
              class="act-btn"
              :disabled="branchBusy || sending || loadingConversation"
              @click="branchFrom(m)"
            >
              从这里分支
            </button>
            <div v-if="m.historyActive && !m.aborted" class="msg-usage retry-row" role="status">
              <span>{{ m.state === 'streaming' ? '该会话仍在生成' : '等待模型返回' }}</span>
              <span v-if="historyRefreshError">{{ historyRefreshError }}</span>
              <button
                type="button"
                class="btn btn-outline btn-sm"
                :disabled="historyRefreshing"
                @click="refreshHistoryStatus"
              >
                刷新状态
              </button>
            </div>
            <div
              v-if="m.failed || m.aborted || m.truncated"
              class="msg-usage retry-row"
              :class="m.truncated ? 'is-truncated' : m.aborted ? 'is-stopped' : 'is-failed'"
              :role="m.failed ? 'alert' : 'status'"
            >
              <span class="retry-row-main">
                <Scissors
                  v-if="m.truncated"
                  :size="14"
                  class="retry-state-icon"
                  aria-hidden="true"
                />
                <PauseCircle
                  v-else-if="m.aborted"
                  :size="14"
                  class="retry-state-icon"
                  aria-hidden="true"
                />
                <AlertTriangle v-else :size="14" class="retry-state-icon" aria-hidden="true" />
                <strong class="retry-state-title">{{
                  m.truncated
                    ? '回复已达到模型输出上限'
                    : m.aborted
                      ? '已停止生成'
                      : '回复中断，可重试'
                }}</strong>
                <span v-if="m.error" class="retry-state-detail">{{ m.error }}</span>
              </span>
              <span v-if="!m.inherited" class="retry-row-actions">
                <button
                  v-if="m.truncated && i === messages.length - 1"
                  class="btn btn-outline btn-sm retry-continue-btn"
                  :disabled="sending || historyPending || pendingWalletBlocksSend || !!blocked"
                  @click="continueAnswer(m)"
                >
                  继续回答
                </button>
                <button
                  v-else-if="m.aborted && (!isolatedText || m.content) && i === messages.length - 1"
                  class="btn btn-outline btn-sm retry-continue-btn"
                  :disabled="
                    sending ||
                    historyPending ||
                    (pendingWalletBlocksSend && !m.walletReplay) ||
                    !!blocked
                  "
                  @click="continueAnswer(m)"
                >
                  继续回答
                </button>
                <button
                  v-if="m.failed || m.aborted"
                  class="btn btn-outline btn-sm"
                  :disabled="
                    sending ||
                    historyPending ||
                    (pendingWalletBlocksSend && !m.walletReplay) ||
                    !!blocked
                  "
                  @click="retry(m)"
                >
                  重试
                </button>
              </span>
            </div>
            <button
              v-if="
                (platform || access) &&
                m.id &&
                m.suggested_tasks?.length &&
                !m.streaming &&
                !m.aborted &&
                (!m.task_import || m.task_import.state === 'not_imported')
              "
              class="btn btn-outline"
              @click="previewTasks(m)"
            >
              一键导入为系统任务
            </button>
            <div
              v-if="
                m.task_source === 'tool' &&
                m.suggested_tasks?.length &&
                !m.streaming &&
                !m.aborted &&
                (!m.task_import || m.task_import.state === 'not_imported')
              "
              class="msg-usage"
            >
              AI 工具已生成
              {{ m.suggested_tasks.length }} 项任务草稿，待你预览确认后才导入，未写入任务清单。
            </div>
            <div v-if="m.id && m.task_import?.state === 'imported'" class="msg-usage">
              已导入 {{ m.task_import.imported_count }} 项任务
              <button class="btn btn-outline" :disabled="importing" @click="undoTasks(m)">
                撤销本次导入
              </button>
            </div>
            <div v-if="m.task_import?.state === 'undone'" class="msg-usage">
              已撤销 {{ m.task_import.undo?.deleted }} 项；保留
              {{ m.task_import.undo?.kept?.length }} 项（已修改、完成或删除）
            </div>
            <div
              v-if="m.suggested_focus && !m.streaming && !m.aborted && !m.focusDismissed"
              class="focus-suggest"
            >
              <div class="focus-suggest-title">
                ⏱ 确认开启专注：{{ m.suggested_focus.subject }} ·
                {{ m.suggested_focus.duration_min }} 分钟<template
                  v-if="m.suggested_focus.mode === 'stopwatch'"
                  >（正向计时）</template
                ><template v-if="m.suggested_focus.content">
                  · {{ m.suggested_focus.content }}</template
                >
              </div>
              <div class="focus-suggest-actions">
                <button
                  class="btn btn-primary btn-sm"
                  :disabled="focusNavBusy"
                  @click="goFocusPrefill(m.suggested_focus)"
                >
                  立即前往专注
                </button>
                <button class="btn btn-outline btn-sm" @click="m.focusDismissed = true">
                  暂不
                </button>
              </div>
              <div class="msg-usage">
                只预填科目、方式与时长，不会自动开始计时；开始由你在专注页手动点。
              </div>
            </div>
            <div
              v-if="
                !blocked &&
                !m.inherited &&
                m.id &&
                m.role === 'assistant' &&
                !m.streaming &&
                !m.failed &&
                !m.aborted &&
                !m.truncated &&
                !m.suggested_tasks?.length
              "
              class="msg-usage"
            >
              <button class="act-btn" :disabled="sending" @click="regenerateTasks(m)">
                将建议转为练习任务
              </button>
            </div>
            <div v-if="m.receipt" class="msg-usage receipt-card" aria-label="用量收据">
              <span class="receipt-badge" :class="{ free: m.receipt.billing_mode === 'free' }">
                <span v-if="m.receipt.billing_mode === 'free'">本次免费</span>
                <span v-else>{{
                  m.receipt.debited_units == null
                    ? '研时额度待结算'
                    : '研时额度消耗 ' + m.receipt.debited_units
                }}</span>
              </span>
              <span v-if="m.receipt.routing_mode === 'auto' && m.receipt.model_name">
                {{ m.receipt.fallback_used ? '已切换至备用模型' : '自动选择' }} ·
                {{ m.receipt.model_name }}
              </span>
              <details class="ai-receipt-details">
                <summary>供应商明细</summary>
                <div>
                  供应商用量：输入 {{ m.receipt.input_tokens ?? '未报告' }}，输出
                  {{ m.receipt.output_tokens ?? '未报告' }} Token
                </div>
                <div>供应商成本：未提供</div>
                <div>已核账单：未提供</div>
              </details>
            </div>
            <button
              v-else-if="isolatedText && m.runId && !m.historyActive && !m.streaming"
              type="button"
              class="act-btn"
              :disabled="m.receiptLoading"
              @click="loadReceipt(m)"
            >
              查看用量收据
            </button>
            <div v-if="m.tools?.length" class="msg-usage">
              已调用：{{
                m.tools
                  .map((t) => `${t.name}${t.status === 'failed' ? '（失败）' : ''}`)
                  .join('、')
              }}<template
                v-if="m.tools.some((t) => t.name === 'create_tasks' && t.status === 'done')"
                >；任务草稿 {{ m.suggested_tasks?.length || 0 }} 项待确认，未写入任务清单</template
              >
            </div>
            <details v-if="m.sources?.length" class="ai-sources">
              <summary>参考资料 {{ m.sources.length }} 条</summary>
              <a
                v-for="source in m.sources"
                :key="source.url"
                :href="source.url"
                target="_blank"
                rel="noopener noreferrer"
                >{{ source.title || '查看来源' }}</a
              >
            </details>
            <div
              v-if="m.role === 'assistant' && m.content && !m.streaming && !m.failed && !m.aborted"
              class="msg-actions"
            >
              <button class="act-btn" title="复制 Markdown 原文" @click="copyAnswer(m)">
                <Copy :size="13" />复制回答
              </button>
            </div>
          </div>
        </div>
        <div v-if="visualState === 'thinking'" class="thinking-row" role="status">
          <UnboundFluidVisual :mode="documentPending ? 7 : 2" compact />
          {{ documentPending ? '正在处理文档请求…' : '正在整理思路…' }}
        </div>
        <div v-else-if="visualState === 'delivering' && sending" class="thinking-row" role="status">
          <UnboundFluidVisual :mode="16" compact />正在输出回答…
        </div>
      </div>

      <div v-if="!atBottom && messages.length" class="jump-row">
        <button class="btn btn-outline btn-sm jump-btn" @click="scrollBottom">
          <ArrowDown :size="16" />回到底部
        </button>
      </div>
      <div class="composer-dock">
        <div
          v-if="pendingWallet && isolatedText && !sending"
          class="composer-status wallet-recovery"
          role="status"
        >
          <span>{{
            walletRecovering
              ? '正在恢复上一条请求…'
              : walletRecoveryError ||
                (pendingWallet.stopRequested
                  ? '已停止生成，服务端状态未确认'
                  : '上一条请求的结果还未确认')
          }}</span>
          <button
            type="button"
            class="act-btn"
            :disabled="walletRecovering || historyPending || walletError"
            @click="recoverWalletRequest"
          >
            {{ pendingWallet.stopRequested ? '重试' : '恢复请求' }}
          </button>
        </div>
        <p
          v-else-if="pendingWallet && platform && walletUnavailable && !historyPending && !sending"
          class="composer-status"
          role="status"
        >
          上一条隔离请求尚未确认，免费问答可继续。
        </p>
        <div
          v-if="
            availability &&
            (!isolatedText || isolatedFree) &&
            (availability.balance.available || availability.balance.reserved)
          "
          class="composer-status"
          role="status"
        >
          <span
            >账户余额 {{ availability.balance.available }} · 预占 {{ availability.balance.reserved
            }}<template v-if="!availability.can_spend">
              · {{ creditReason(availability.spend_reason) }}</template
            ></span
          >
        </div>
        <div v-if="isolatedText" class="composer-status telemetry-pill" role="status">
          <span
            class="telemetry-dot"
            :class="{ error: walletError, free: isolatedFree }"
            aria-hidden="true"
          ></span>
          <span v-if="walletError">研时额度暂不可读</span>
          <span v-else-if="isolatedFree">隔离免费验收</span>
          <span v-else
            >隔离文本验收 · 研时额度可用 {{ wallet.available }} · 预占 {{ wallet.reserved }}
            <span v-if="wallet.next_expiry">
              · 其中 {{ wallet.next_expiry.available }} 点将于
              {{ fmtDateTime(wallet.next_expiry.expires_at) }} 到期（本地时间）</span
            >
            <span v-if="wallet.reserved"> · 已过期的预占余额不会退回</span>
          </span>
          <span v-if="!walletError && creditBlock"> · {{ creditBlock }}，暂不能使用额度</span>
          <button
            v-if="walletError || creditBlock"
            class="act-btn"
            type="button"
            @click="refreshWallet"
          >
            刷新额度
          </button>
        </div>
        <div v-if="blocked && messages.length && blocked !== 'loading'" class="composer-status">
          <span>{{
            blocked === 'vip'
              ? '今日免费次数已用完'
              : blocked === 'error'
                ? configError
                : blocked === 'platform'
                  ? platformStatus
                  : 'AI 服务暂不可用，请联系管理员'
          }}</span>
          <button v-if="blocked === 'error'" class="act-btn" @click="loadConfig">重新连接</button>
          <button
            v-if="blocked === 'platform'"
            class="act-btn"
            :disabled="catalogLoading"
            @click="loadCatalog"
          >
            刷新
          </button>
          <button v-if="blocked === 'key'" class="act-btn" @click="router.push('/support')">
            联系客服
          </button>
        </div>
        <input
          ref="fileInput"
          type="file"
          accept="image/jpeg,image/png,image/webp"
          multiple
          hidden
          @change="pickImages"
        />
        <input
          ref="cameraInput"
          type="file"
          accept="image/jpeg,image/png,image/webp"
          capture="environment"
          hidden
          @change="pickImages"
        />
        <input
          ref="documentInput"
          type="file"
          accept=".txt,.md,.csv"
          hidden
          @change="readDocument"
        />
        <input
          ref="officeInput"
          type="file"
          accept=".pdf,.docx,.pptx,.xlsx"
          multiple
          hidden
          @change="pickDocuments"
        />
        <input
          ref="audioInput"
          type="file"
          accept=".wav,.mp3,.webm,.m4a,.mp4"
          hidden
          @change="transcribeAudio"
        />
        <div class="ai-options">
          <label
            ><input
              type="checkbox"
              :checked="!isolatedText && useLearningRecords"
              :disabled="isolatedText || sending || !!blocked || !!documents.length"
              @change="useLearningRecords = $event.target.checked"
            />使用我的学习记录</label
          >
          <label v-if="features.tools"
            ><input
              v-model="useTools"
              type="checkbox"
              :disabled="
                sending || !!blocked || !!documents.length || !useLearningRecords || !canUseTools
              "
            />学习工具</label
          >
          <button
            type="button"
            class="act-btn search-btn"
            :aria-pressed="useSearch && canUseSearch"
            :disabled="sending || !!blocked || !canUseSearch"
            :title="canUseSearch ? '本次问题的搜索关键词会发送给搜索服务' : '联网搜索暂不可用'"
            @click="useSearch = !useSearch"
          >
            <Globe :size="15" />联网搜索
          </button>
        </div>
        <p v-if="!blocked && privacyLocked" id="ai-privacy-status" class="composer-status">
          {{ privacyMessage }}
        </p>
        <p v-else-if="!blocked && documents.length" id="ai-privacy-status" class="composer-status">
          文档仅用于本次问答。再次引用原文时，请重新添加。
        </p>
        <p
          v-else-if="!blocked && !isolatedText && useLearningRecords"
          id="ai-privacy-status"
          class="composer-status"
        >
          学习摘要或工具结果将发送给当前 AI 服务。
        </p>
        <div
          v-if="!blocked && (dictating || readingFile || transcribing)"
          class="composer-status"
          role="status"
        >
          {{ transcribing ? '正在转写音频…' : dictating ? '正在离线识别语音…' : '正在读取文件…' }}
          <button v-if="dictating" type="button" class="act-btn" @click="recognition?.stop()">
            停止录音
          </button>
        </div>
        <div v-if="attachments.length" class="ai-images pending-images">
          <div v-for="row in attachments" :key="row.id">
            <BlobImage :blob="row.key ? null : row.blob" :src="row.key" alt="待发送题图" />
            <button
              type="button"
              class="act-btn"
              :disabled="sending || row.uploading"
              @click="attachments = attachments.filter((x) => x.id !== row.id)"
            >
              移除
            </button>
            <button
              v-if="!row.key"
              type="button"
              class="act-btn"
              :disabled="row.uploading"
              @click="uploadRow(row)"
            >
              {{ row.uploading ? '上传中' : '上传/重试' }}
            </button>
            <small v-if="row.error" role="status">{{ row.error }}</small>
          </div>
        </div>
        <ul v-if="documents.length" class="ai-document-list" aria-label="待发送文档">
          <li v-for="document in documents" :key="document.id">
            <FileText :size="15" /><span>{{ document.name }}</span>
            <button
              class="act-btn"
              type="button"
              :aria-label="'移除文档：' + document.name"
              :disabled="sending"
              @click="documents = documents.filter((item) => item.id !== document.id)"
            >
              移除
            </button>
          </li>
        </ul>
        <div class="composer">
          <textarea
            ref="composerEl"
            v-model="input"
            aria-label="向 AI 助教提问"
            :aria-describedby="
              !blocked && (privacyLocked || useLearningRecords || documents.length)
                ? 'ai-privacy-status'
                : undefined
            "
            placeholder="输入你的问题…"
            rows="1"
            :readonly="loadingConversation"
            @focus="!sending && (visualState = 'listening')"
            @blur="!sending && (visualState = input.trim() ? 'listening' : 'idle')"
            @keydown="onComposerKeydown"
          />
          <div
            class="composer-controls"
            @keydown="onComposerControlsKeydown"
            @focusout="onComposerControlsFocusout"
          >
            <button
              ref="attachmentButton"
              type="button"
              class="composer-control attachment-trigger"
              :aria-expanded="menu === 'attachments'"
              aria-controls="ai-attachment-menu"
              :disabled="sending || loadingConversation"
              @click="toggleMenu('attachments')"
            >
              <Plus :size="19" />附件
            </button>
            <div
              v-if="menu === 'attachments'"
              id="ai-attachment-menu"
              class="composer-popover"
              aria-label="附件选项"
            >
              <div class="popover-head"><span>输入与附件</span></div>
              <button
                v-if="canUseVision && !blocked"
                type="button"
                class="popover-option"
                @click="pickFrom(cameraInput)"
              >
                <span class="popover-icon-tile"><Camera :size="16" /></span>
                <span class="popover-copy"><strong>拍照</strong><small>拍摄题目或笔记</small></span>
              </button>
              <button
                v-if="canUseVision && !blocked"
                type="button"
                class="popover-option"
                @click="pickFrom(fileInput)"
              >
                <span class="popover-icon-tile"><Image :size="16" /></span>
                <span class="popover-copy"><strong>相册</strong><small>选择本地图片</small></span>
              </button>
              <button
                type="button"
                class="popover-option"
                :disabled="readingFile"
                @click="pickFrom(documentInput)"
              >
                <span class="popover-icon-tile"><FileText :size="16" /></span>
                <span class="popover-copy"
                  ><strong>文件</strong><small>TXT、Markdown、CSV</small></span
                >
              </button>
              <button
                v-if="canUseDocuments"
                type="button"
                class="popover-option"
                @click="pickFrom(officeInput)"
              >
                <span class="popover-icon-tile"><FileText :size="16" /></span>
                <span class="popover-copy"
                  ><strong>文档</strong><small>PDF、Word、PPT、Excel</small></span
                >
              </button>
              <button
                v-if="canTranscribe"
                type="button"
                class="popover-option"
                :disabled="transcribing || dictating"
                @click="pickFrom(audioInput)"
              >
                <span class="popover-icon-tile"><Mic :size="16" /></span>
                <span class="popover-copy"
                  ><strong>上传音频转文字</strong><small>语音转写题目内容</small></span
                >
              </button>
              <button
                v-if="canDictate"
                type="button"
                class="popover-option"
                :disabled="transcribing"
                @click="dictate"
              >
                <span class="popover-icon-tile"><Mic :size="16" /></span>
                <span class="popover-copy"
                  ><strong>{{ dictating ? '停止录音' : '语音输入' }}</strong
                  ><small>实时语音转文字</small></span
                >
              </button>
              <button
                v-if="canUseSearch"
                type="button"
                class="popover-option popover-search-toggle"
                :class="{ active: useSearch }"
                :disabled="sending || !!blocked"
                @click="useSearch = !useSearch"
              >
                <span class="popover-icon-tile"><Globe :size="16" /></span>
                <span class="popover-copy"
                  ><strong>联网搜索</strong><small>检索公开资料辅助回答</small></span
                >
                <span class="mini-switch" :class="{ on: useSearch }" aria-hidden="true"
                  ><span class="mini-switch-knob"></span
                ></span>
              </button>
            </div>
            <button
              ref="modelButton"
              type="button"
              class="composer-control model-trigger"
              :aria-expanded="menu === 'model'"
              aria-controls="ai-model-menu"
              :aria-label="'当前模型：' + modelLabel"
              :disabled="sending || loadingConversation"
              @click="toggleMenu('model')"
            >
              <span>{{ modelLabel }}</span><ChevronDown :size="16" />
            </button>
            <div
              v-if="menu === 'model'"
              id="ai-model-menu"
              class="composer-popover model-popover"
              aria-label="模型选项"
              :aria-busy="catalogLoading"
            >
              <div class="popover-head">
                <span>已授权模型</span>
                <span v-if="catalogModels.length" class="popover-count"
                  >{{ catalogModels.filter((m) => m.available !== false).length }} /
                  {{ catalogModels.length }}</span
                >
              </div>
              <p v-if="personalEntryDisabled" class="msg-usage">
                个人 API 密钥入口已停用，模型由平台统一配置。
                <button
                  type="button"
                  class="act-btn"
                  :disabled="checkingCredential"
                  @click="checkLegacyCredential"
                >
                  {{ checkingCredential ? '核对中…' : '检查并清除历史密钥' }}
                </button>
                <span role="status">{{ credentialNotice }}</span>
              </p>
              <p v-if="catalogLoading" class="msg-usage" role="status">正在读取授权模型…</p>
              <div v-else-if="catalogError" class="composer-status">
                <span>{{ catalogError }}</span><button class="act-btn" @click="refreshModelCatalog">
                  刷新
                </button>
              </div>
              <p v-else-if="!platform" class="msg-usage">平台模型调用暂未开放</p>
              <button
                type="button"
                class="popover-option model-option"
                :aria-pressed="!modelId"
                @click="chooseModel('')"
              >
                <span class="popover-icon-tile is-auto"><Sparkles :size="16" /></span>
                <span class="popover-copy">
                  <strong>自动选择</strong>
                  <small v-if="catalog?.automatic_routing && catalog?.fallback_model_id"
                    >主渠道不可用时可切换到授权的备用模型</small
                  >
                  <small>{{
                    platform
                      ? automaticModel?.name || '平台暂无可用的默认或备用模型'
                      : personalApiRetired
                        ? platformStatus
                        : '使用已配置的个人服务'
                  }}</small>
                </span>
                <span class="model-check" :class="{ checked: !modelId }" aria-hidden="true"
                  ><Check v-if="!modelId" :size="12" :stroke-width="2.8"
                /></span>
              </button>
              <p v-if="!catalogLoading && !catalogError && !catalogModels.length" class="msg-usage">
                当前没有可选的授权模型
              </p>
              <button
                v-for="model in catalogModels"
                :key="model.id"
                type="button"
                class="popover-option model-option"
                :disabled="catalogLoading || !platform || model.available === false"
                :aria-pressed="modelId === model.id"
                @click="chooseModel(model.id)"
              >
                <span class="popover-icon-tile"><Cpu :size="16" /></span>
                <span class="popover-copy">
                  <strong>{{ model.name }}</strong>
                  <small
                    >{{
                      (model.capabilities || [])
                        .map((capability) => capabilityLabels[capability])
                        .filter(Boolean)
                        .join(' · ')
                    }}{{
                      platform && Number.isInteger(model.max_output_tokens)
                        ? ` · 单次最多 ${model.max_output_tokens.toLocaleString('zh-CN')} Token`
                        : ''
                    }}{{ model.native_stream ? ' · 实时流式' : ''
                    }}{{
                      !platform || model.available === false
                        ? ` · ${model.unavailable_reason || '暂不可用'}`
                        : ''
                    }}</small
                  >
                </span>
                <span
                  class="model-check"
                  :class="{ checked: modelId === model.id }"
                  aria-hidden="true"
                  ><Check v-if="modelId === model.id" :size="12" :stroke-width="2.8"
                /></span>
              </button>
            </div>
            <span v-if="documentPending" class="composer-control" role="status">文档处理中</span>
            <button
              v-else-if="sending"
              type="button"
              class="send-btn stop"
              title="停止生成"
              aria-label="停止生成"
              @click="stopGeneration"
            >
              <Square :size="15" fill="currentColor" />
            </button>
            <button
              v-else
              type="button"
              class="send-btn"
              aria-label="发送问题"
              :aria-busy="loadingConversation"
              :disabled="
                !!blocked ||
                walletError ||
                !!creditBlock ||
                pendingWalletBlocksSend ||
                walletRecovering ||
                historyPending ||
                privacyLocked ||
                catalogLoading ||
                modelUnavailable ||
                (!!modelId && !platform) ||
                loadingConversation ||
                dictating ||
                readingFile ||
                transcribing ||
                (!!documents.length && !canUseDocuments) ||
                (!input.trim() && !attachments.length && !documents.length)
              "
              @click="send()"
            >
              <Send :size="18" />
            </button>
          </div>
        </div>
        <div class="composer-meta">
          <span class="composer-state">{{ stateLabel }}</span><span v-if="usageText">{{
            usageText
          }}</span>
          <span v-if="modelUnavailable || (modelId && !platform)" role="status"
            >所选模型暂不可用</span
          >
          <span
            v-if="catalog?.chat_available === false && !modelId && !blocked"
            class="legacy-status"
            >个人服务</span
          >
          <span class="composer-shortcut">Enter 发送 · Shift+Enter 换行</span>
        </div>
      </div>

      <div v-if="!blocked" class="quick-prefill" aria-label="学习快捷操作">
        <button
          class="act-btn"
          :aria-expanded="quickPanel === 'focus'"
          @click="openQuickPanel('focus')"
        >
          前往专注
        </button>
        <button
          class="act-btn"
          :aria-expanded="quickPanel === 'mistake'"
          @click="openQuickPanel('mistake')"
        >
          录入错题
        </button>
      </div>
      <div v-if="quickPanel === 'focus'" class="quick-panel">
        <div class="sheet-title">前往专注（仅预填，不开始计时）</div>
        <label
          >科目<select v-model="qfSubject" class="select">
            <option v-for="s in importSubjects" :key="s.id" :value="s.id">{{ s.name }}</option>
          </select></label
        >
        <label
          >方式<select v-model="qfMode" class="select">
            <option value="timer">番茄计时</option>
            <option value="stopwatch">正向计时</option>
          </select></label
        >
        <label
          >时长（分钟）<input
            v-model.number="qfMinutes"
            class="input"
            type="number"
            min="1"
            max="240"
            step="5"
        /></label>
        <label
          >学什么（可选）<input
            v-model="qfContent"
            class="input"
            maxlength="100"
            placeholder="如：高数第三章课后题"
        /></label>
        <div class="task-actions">
          <button class="btn btn-outline" @click="quickPanel = null">取消</button>
          <button
            class="btn btn-primary"
            :disabled="focusNavBusy"
            @click="
              goFocusPrefill({
                subjectId: qfSubject,
                duration_min: qfMinutes,
                mode: qfMode,
                content: qfContent,
              })
            "
          >
            前往专注页
          </button>
        </div>
      </div>
      <div v-if="quickPanel === 'mistake'" class="quick-panel">
        <div class="sheet-title">录入错题（仅预填草稿，到错题页确认后才保存）</div>
        <label
          >科目<select v-model="qmSubject" class="select">
            <option value="">到错题页选择</option>
            <option v-for="s in subjects.active" :key="s.id" :value="s.id">{{ s.name }}</option>
          </select></label
        >
        <label
          >题干或笔记<textarea
            v-model="qmContent"
            class="input"
            maxlength="4000"
            rows="3"
            placeholder="写下题目或笔记…"
          />
        </label>
        <label>章节（可选）<input v-model="qmChapter" class="input" maxlength="100" /></label>
        <label
          >我的思路（可选）<textarea v-model="qmIdea" class="input" maxlength="4000" rows="2" />
        </label>
        <label
          >解析（可选）<textarea v-model="qmAnalysis" class="input" maxlength="4000" rows="2" />
        </label>
        <div class="task-actions">
          <button class="btn btn-outline" @click="quickPanel = null">取消</button>
          <button class="btn btn-primary" @click="goMistakePrefill">去错题页确认</button>
        </div>
      </div>
    </div>

    <div v-if="taskPreview" class="mask" @click.self="!importing && (taskPreview = null)">
      <div class="sheet" style="max-height: 75vh; overflow: auto">
        <div class="sheet-title">导入任务前请确认</div>
        <p v-if="taskPreview.task_source === 'tool'">
          来自 AI 工具 create_tasks 的草稿：仅待确认，未写入任务清单；确认后才批量导入。
        </p>
        <p v-else-if="taskPreview.task_source === 'code_block'">
          来自回复末尾 yanshi_tasks 代码块（降级路线）。
        </p>
        <p>
          下列任务将写入你的任务清单，并遵循小组共享与隐私模式规则。同一回复只能确认一组选项；撤销后不能再次导入这批任务。如需补充或重导，请重新向AI生成清单。
        </p>
        <p>可以先修正内容再确认。未设日期的任务保留在“其他待办”；同一回复只能导入一次。</p>
        <div v-for="(task, i) in taskEdits" :key="i" class="card import-task-editor">
          <label
            ><input v-model="taskSelection" type="checkbox" :value="i" :disabled="importing" />
            导入第{{ i + 1 }}项</label
          >
          <label
            >标题<input v-model="task.title" class="input" maxlength="200" :disabled="importing"
          /></label>
          <label
            >科目<select v-model="task.subject_id" class="select" :disabled="importing">
              <option v-for="s in importSubjects" :key="s.id" :value="s.id">{{ s.name }}</option>
            </select></label
          >
          <label
            >截止日期（可不设）<input
              v-model="task.due_date"
              class="input"
              type="date"
              :disabled="importing"
          /></label>
          <label
            >预计分钟<input
              v-model.number="task.estimated_min"
              class="input"
              type="number"
              min="0"
              max="1440"
              step="1"
              :disabled="importing"
          /></label>
          <label
            >做完的标准<textarea
              v-model="task.accept_criteria"
              class="input"
              maxlength="500"
              :disabled="importing"
            ></textarea>
          </label>
        </div>
        <div class="import-load">
          <p v-for="day in importDays" :key="day.day">
            {{ day.day || '未设日期' }}：本次 {{ day.minutes }} 分钟，已有待办
            {{ day.existing }} 分钟，合计 {{ day.minutes + day.existing }} 分钟。<strong
              v-if="day.minutes + day.existing > 480"
              >任务较多，请结合可用时间调整。</strong
            >
          </p>
        </div>
        <div class="task-actions">
          <button class="btn btn-outline" :disabled="importing" @click="taskPreview = null">
            取消
          </button>
          <button
            class="btn btn-primary"
            :disabled="importing || !taskSelection.length"
            @click="importTasks"
          >
            {{ importing ? '导入中…' : '确认批量导入' }}
          </button>
        </div>
      </div>
    </div>
    <!-- 历史会话 -->
    <div v-if="showHistory" class="mask" @click.self="closeHistory">
      <div
        id="ai-history-dialog"
        class="sheet hist-sheet"
        role="dialog"
        :aria-modal="!historyRemovalConfirm"
        aria-labelledby="ai-history-title"
        @keydown="onHistoryKeydown"
      >
        <div class="sheet-head">
          <h2 id="ai-history-title" class="sheet-title">历史对话</h2>
          <button
            ref="historyCloseButton"
            type="button"
            class="sheet-close"
            aria-label="关闭历史对话"
            @click="closeHistory"
          >
            <X :size="18" />
          </button>
        </div>
        <input
          v-model="historySearch"
          type="search"
          class="ai-history-search"
          aria-label="搜索对话标题"
          placeholder="搜索对话标题"
        />
        <div v-if="historyLoading" class="hist-loading" role="status">
          <span class="sr-only">正在读取历史对话，请稍候…</span>
          <div v-for="i in 3" :key="i" class="hist-sk"><i></i><i class="short"></i></div>
        </div>
        <div v-else-if="historyError" class="hist-error">
          <span>{{ historyError }}</span>
          <button class="btn btn-outline btn-sm" @click="loadHistory">重试</button>
        </div>
        <div v-else-if="!historyList.length" class="hist-empty">还没有历史对话</div>
        <div v-else-if="!matchingHistory.length" class="hist-empty">没有匹配的对话</div>
        <div
          v-for="c in matchingHistory"
          :key="c.id"
          class="hist-row"
          :class="{ on: c.id === conversationId }"
          @click="openConversation(c.id)"
        >
          <MessageCircle :size="16" class="hist-ic" />
          <button
            type="button"
            class="hist-meta"
            :disabled="sending"
            :aria-current="c.id === conversationId ? 'true' : undefined"
          >
            <span class="hist-title">{{ c.title || '未命名对话' }}</span>
            <span class="hist-scene">{{
              scenes.find((x) => x.key === c.scene)?.label || c.scene
            }}</span>
          </button>
          <button
            class="hist-del"
            :disabled="sending"
            :aria-label="'删除对话：' + (c.title || '未命名对话')"
            @click.stop="removeConversation(c.id)"
          >
            ×
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style src="../assets/styles/ai-neural.css"></style>
