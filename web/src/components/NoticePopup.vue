<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { X } from 'lucide-vue-next'
import { messageApi, noticeApi } from '../api'
import { useAuthStore } from '../stores/auth'
import { useLiveEventsStore } from '../stores/liveEvents'
import { renderMarkdown } from '../utils/markdown'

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
  return rows.sort(
    (a, b) =>
      Number(b.force) - Number(a.force) ||
      Number(b.pinned) - Number(a.pinned) ||
      Number(b.priority || 0) - Number(a.priority || 0) ||
      Number(b.id) - Number(a.id),
  )[0]
})
const bodyHtml = computed(() => {
  const item = current.value
  if (!item) return ''
  if (item.content_format === 'html') return item.content
  if (item.content_format === 'markdown') return renderMarkdown(item.content)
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
async function go() {
  const item = current.value
  if (!item || busy.value) return
  busy.value = true
  try {
    if (item.message_id && !item.is_read) await messageApi.read(item.message_id)
  } catch {
    /* 已读上报失败不阻断跳转 */
  } finally {
    remember(item)
    const link = item.link || '/messages'
    items.value = items.value.filter((row) => row.id !== item.id)
    busy.value = false
    router.push(link)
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
        <div class="notice-popup-actions">
          <button v-if="!current.force" class="ghost" :disabled="busy" @click="close()">
            稍后再说
          </button>
          <button class="primary" :disabled="busy" @click="go">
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
  background: rgba(16, 24, 40, 0.45);
  backdrop-filter: blur(3px);
}
.notice-popup {
  position: relative;
  width: min(420px, 100%);
  border-radius: var(--ub-radius-xl);
  border: 1px solid var(--ub-border);
  color: var(--ub-ink);
  padding: 22px 18px 16px;
  background: var(--ub-surface);
  box-shadow: var(--ub-shadow-raised);
  animation: notice-in 220ms var(--ub-ease-control) both;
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
  width: 44px;
  height: 44px;
  border-radius: var(--ub-radius-md);
  display: grid;
  place-items: center;
  border: 0;
  background: none;
  color: var(--ub-faint);
  cursor: pointer;
}
.notice-popup-kicker {
  color: var(--ub-link);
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
  color: var(--ub-sub);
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
  color: var(--ub-ink);
}
.notice-popup-rich :deep(ul),
.notice-popup-rich :deep(ol) {
  padding-left: 20px;
}
.notice-popup-rich :deep(blockquote) {
  margin: 8px 0;
  padding: 6px 10px;
  border-left: 3px solid var(--ub-border-strong);
  background: var(--ub-blue-soft);
}
.notice-popup-rich :deep(a) {
  color: var(--ub-link);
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
  border: 1px solid var(--ub-border);
  border-radius: var(--ub-radius-md);
  min-height: var(--ub-btn-h);
  padding: 0 18px;
  font: inherit;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
}
.notice-popup-actions .ghost {
  background: var(--ub-surface);
  color: var(--ub-ink);
}
.notice-popup-actions .primary {
  border-color: transparent;
  background: var(--ub-blue);
  color: #fff;
  box-shadow: var(--ub-shadow-primary);
}
@media (prefers-color-scheme: dark) {
  .notice-popup-actions .primary {
    background: var(--ub-blue-deep);
  }
}
@media (prefers-reduced-motion: reduce) {
  .notice-popup {
    animation: none;
  }
}
button:disabled {
  opacity: 0.55;
}
</style>
