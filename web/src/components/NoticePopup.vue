<script setup>
import { computed, nextTick, onMounted, ref, shallowRef, watch } from 'vue'
import { isNavigationFailure, NavigationFailureType, useRouter } from 'vue-router'
import { X } from 'lucide-vue-next'
import { authorizeRoute } from '../router/access'
import { messageApi, noticeApi } from '../api'
import { useAuthStore } from '../stores/auth'
import { useLiveEventsStore } from '../stores/liveEvents'

const auth = useAuthStore()
const live = useLiveEventsStore()
const router = useRouter()
const items = ref([])
const busy = ref(false)
let loading = false

function key(item) {
  return `yanshi.notice-popup.${auth.user?.id || 0}.${item.id}.${item.version || 0}`
}
function seen(item) {
  try {
    return localStorage.getItem(key(item)) === '1'
  } catch {
    return false
  }
}
function remember(item) {
  try {
    localStorage.setItem(key(item), '1')
  } catch {
    /* 本地存储不可用时只在本次页面显示 */
  }
}
const current = computed(() => {
  const rows = items.value.filter((item) => !seen(item))
  const first = rows.sort(
    (a, b) =>
      Number(b.force) - Number(a.force) ||
      Number(b.pinned) - Number(a.pinned) ||
      Number(b.priority || 0) - Number(a.priority || 0) ||
      Number(b.id) - Number(a.id),
  )[0]
  if (first?.force && router.currentRoute.value.path === '/onboarding') {
    const target = router.resolve(first.link || '/messages')
    if (target.path !== '/onboarding' && authorizeRoute(target, auth)?.path === '/onboarding')
      return null
  }
  return first
})
// Cache only the formatter, never HTML from a previous item or account.
const formatter = shallowRef(null)
const formatFailed = ref(false)
const formatRetry = ref(0)
watch(
  [
    () => current.value?.content_format,
    () => current.value?.id,
    () => current.value?.version,
    () => auth.user?.id,
    formatRetry,
  ],
  async ([format], _, onCleanup) => {
    let currentRequest = true
    onCleanup(() => {
      currentRequest = false
    })
    formatFailed.value = false
    if (format !== 'markdown' || formatter.value) return
    try {
      const { renderMarkdown } = await import('../utils/markdown')
      if (currentRequest) formatter.value = renderMarkdown
    } catch {
      if (currentRequest) formatFailed.value = true
    }
  },
  { immediate: true },
)
const bodyHtml = computed(() => {
  const item = current.value
  if (!item) return ''
  if (item.content_format === 'html') return item.content
  if (item.content_format === 'markdown') return formatter.value?.(item.content) || ''
  return ''
})

async function load() {
  if (loading || !auth.user?.id) return
  loading = true
  try {
    items.value = await noticeApi.active('popup')
  } catch {
    items.value = []
  } finally {
    loading = false
  }
}
async function close() {
  const item = current.value
  if (!item || busy.value) return
  busy.value = true
  try {
    if (item.message_id && !item.is_read) await messageApi.read(item.message_id)
  } catch {
    /* 已读上报失败不阻断关闭，下次仍可再次提示 */
  } finally {
    remember(item)
    items.value = items.value.filter((row) => row.id !== item.id)
    busy.value = false
  }
}
const goButton = ref(null)
const errorText = ref('')
watch(
  () => current.value?.id,
  () => {
    errorText.value = ''
  },
)

async function go() {
  const item = current.value
  if (!item || busy.value) return
  const owner = auth.user?.id
  // Live refresh may replace the same row object while its read acknowledgment is in flight.
  const same = () =>
    owner === auth.user?.id &&
    current.value?.id === item.id &&
    current.value.version === item.version &&
    current.value.message_id === item.message_id
  busy.value = true
  errorText.value = ''
  let arrived = false
  try {
    const target = router.resolve(item.link || '/messages')
    if (target.name === 'not-found') {
      errorText.value = '未打开公告详情，请重试。'
      return
    }
    const failure = await router.push(target.fullPath)
    if (!same()) return
    if (
      (failure && !isNavigationFailure(failure, NavigationFailureType.duplicated)) ||
      router.currentRoute.value.fullPath !== target.fullPath
    ) {
      errorText.value = '未打开公告详情，请重试。'
      return
    }
    arrived = true
    if (item.message_id && !item.is_read) await messageApi.read(item.message_id)
    if (!same()) return
    remember(item)
    items.value = items.value.filter((row) => row.id !== item.id)
  } catch {
    if (same())
      errorText.value = arrived
        ? '详情已打开，已读状态未确认，请重试。'
        : '未打开公告详情，请重试。'
  } finally {
    busy.value = false
    if (same() && errorText.value) {
      await nextTick()
      goButton.value?.focus()
    }
  }
}
onMounted(load)
watch(() => [auth.user?.id, live.noticesSeq], load)
</script>

<template>
  <Teleport to="body">
    <div v-if="current" class="notice-popup-mask" role="presentation">
      <div
        class="notice-popup"
        role="dialog"
        aria-modal="true"
        aria-labelledby="notice-popup-title"
      >
        <button
          v-if="!current.force"
          class="notice-popup-close"
          aria-label="关闭公告"
          :disabled="busy"
          @click="close()"
        >
          <X :size="18" />
        </button>
        <div class="notice-popup-kicker">
          {{ current.kind === 'urgent' ? '重要公告' : '站内公告' }}
        </div>
        <h2 id="notice-popup-title">{{ current.title }}</h2>
        <div v-if="bodyHtml" class="notice-popup-body notice-popup-rich" v-html="bodyHtml" />
        <p v-else class="notice-popup-body">
          {{ current.content_text || current.content }}
        </p>
        <button
          v-if="current.content_format === 'markdown' && formatFailed"
          type="button"
          @click="formatRetry++"
        >
          重试排版
        </button>
        <p v-if="errorText" role="alert">{{ errorText }}</p>
        <div class="notice-popup-actions">
          <button v-if="!current.force" class="ghost" :disabled="busy" @click="close()">
            稍后再说
          </button>
          <button ref="goButton" class="primary" :disabled="busy" @click="go">
            {{ current.button_label || '查看详情' }}
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.notice-popup-mask {
  position: fixed;
  inset: 0;
  z-index: 900;
  display: grid;
  place-items: center;
  padding: 22px;
  background: rgba(18, 28, 23, 0.42);
  backdrop-filter: blur(3px);
}
.notice-popup {
  position: relative;
  width: min(420px, 100%);
  border-radius: 18px;
  padding: 22px 18px 16px;
  background: #fff;
  box-shadow: 0 24px 70px rgba(18, 28, 23, 0.28);
  animation: notice-in 0.18s ease-out;
}
@keyframes notice-in {
  from {
    opacity: 0;
    transform: translateY(8px) scale(0.98);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
.notice-popup-close {
  position: absolute;
  right: 10px;
  top: 10px;
  width: 32px;
  height: 32px;
  display: grid;
  place-items: center;
  border: 0;
  background: none;
  color: #6b7280;
  cursor: pointer;
}
.notice-popup-kicker {
  color: #2f6b4f;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.08em;
}
.notice-popup h2 {
  margin: 7px 34px 8px 0;
  font-size: 19px;
  line-height: 1.45;
}
.notice-popup-body {
  margin: 0;
  max-height: 45dvh;
  overflow: auto;
  color: #4b5563;
  font-size: 13px;
  line-height: 1.75;
  white-space: pre-wrap;
}
.notice-popup-rich {
  white-space: normal;
}
.notice-popup-rich :deep(h2),
.notice-popup-rich :deep(h3) {
  margin: 8px 0 4px;
  color: #1f2937;
}
.notice-popup-rich :deep(ul),
.notice-popup-rich :deep(ol) {
  padding-left: 20px;
}
.notice-popup-rich :deep(blockquote) {
  margin: 8px 0;
  padding: 6px 10px;
  border-left: 3px solid #9fc3aa;
  background: #f6f9f4;
}
.notice-popup-rich :deep(a) {
  color: #2f6b4f;
}
.notice-popup-rich :deep(img) {
  max-width: 100%;
  border-radius: 8px;
}
.notice-popup-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 18px;
}
.notice-popup-actions button {
  border: 1px solid #e6e8e2;
  border-radius: 10px;
  padding: 9px 14px;
  font: inherit;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
}
.notice-popup-actions .ghost {
  background: #fff;
  color: #4b5563;
}
.notice-popup-actions .primary {
  border-color: #2f6b4f;
  background: #2f6b4f;
  color: #fff;
}
button:disabled {
  opacity: 0.55;
}
</style>
