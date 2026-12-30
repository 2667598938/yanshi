<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { Bell, ChevronRight, X } from 'lucide-vue-next'
import { noticeApi } from '../api'
import { useLiveEventsStore } from '../stores/liveEvents'
import { useAuthStore } from '../stores/auth'

const props = defineProps({ placement: { type: String, default: 'home' }, page: String })
const expanded = ref(null)
let timer
const router = useRouter()
const live = useLiveEventsStore()
const auth = useAuthStore()
const items = ref([])
const storageKey = `unbound:${props.placement}-notices:dismissed:${auth.user?.id}`
const dismissed = new Set()
try {
  const saved = JSON.parse(sessionStorage.getItem(storageKey) || '[]')
  if (Array.isArray(saved)) saved.forEach((id) => dismissed.add(id))
} catch {
  // The current page can still hide notices when session storage is unavailable.
}
let loading = false
let reloadPending = false
let active = true
const visible = computed(() => items.value.slice(0, 3))
async function load() {
  if (!active) return
  if (loading) {
    reloadPending = true
    return
  }
  loading = true
  try {
    const rows = await noticeApi.active(props.placement)
    if (!active) return
    items.value = rows.filter((x) => {
      if (dismissed.has(x.id)) return false
      if (props.placement === 'message' && x.message_id) return false
      if (props.placement === 'top' && props.page === 'home' && x.placements?.includes('home'))
        return false
      if (
        props.placement === 'top' &&
        props.page === 'messages' &&
        (x.message_id || x.placements?.includes('message'))
      )
        return false
      return true
    })
  } catch {
    items.value = []
  } finally {
    loading = false
    if (reloadPending) {
      reloadPending = false
      void load()
    }
  }
}
function refreshVisible() {
  if (!document.hidden) load()
}
onMounted(() => {
  load()
  timer = setInterval(refreshVisible, 60000)
  document.addEventListener('visibilitychange', refreshVisible)
})
onBeforeUnmount(() => {
  active = false
  clearInterval(timer)
  document.removeEventListener('visibilitychange', refreshVisible)
})
watch(() => live.noticesSeq, load)
function hide(item) {
  dismissed.add(item.id)
  try {
    sessionStorage.setItem(storageKey, JSON.stringify([...dismissed]))
  } catch {
    // Keep the in-memory dismissal for this visit.
  }
  items.value = items.value.filter((x) => x.id !== item.id)
}
function open(item) {
  if (!item.link || (item.link === '/messages' && !item.message_id)) {
    expanded.value = expanded.value === item.id ? null : item.id
    return
  }
  if (item.link) router.push(item.link)
  else router.push('/messages')
}
</script>

<template>
  <div
    v-if="visible.length"
    class="notice-stack"
    :class="{ board: placement !== 'home' }"
    role="status"
  >
    <div v-for="item in visible" :key="item.id" class="notice-bar">
      <div class="notice-icon"><Bell :size="17" /></div>
      <button class="notice-body" @click="open(item)">
        <strong>{{ item.pinned ? '置顶 · ' : '' }}{{ item.title }}</strong>
        <span :class="{ expanded: expanded === item.id }">{{
          item.content_text || item.content
        }}</span>
      </button>
      <button v-if="item.link" class="notice-more" @click="open(item)">
        {{ expanded === item.id ? '收起' : item.button_label || '查看' }}<ChevronRight :size="15" />
      </button>
      <button class="notice-close" aria-label="隐藏这条公告" @click="hide(item)">
        <X :size="15" />
      </button>
    </div>
  </div>
</template>

<style scoped>
.notice-stack {
  display: grid;
  gap: 8px;
  margin: 10px 0 14px;
}
.notice-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid rgba(47, 107, 79, 0.18);
  border-left: 3px solid #2f6b4f;
  border-radius: 12px;
  background: rgba(47, 107, 79, 0.06);
}
.notice-icon {
  color: #2f6b4f;
  flex: none;
}
.notice-body {
  flex: 1;
  min-width: 0;
  display: grid;
  gap: 3px;
  border: 0;
  background: none;
  text-align: left;
  color: inherit;
  cursor: pointer;
}
.notice-body strong {
  font-size: 13px;
}
.notice-body span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12px;
  color: var(--muted, #6b7280);
}
.notice-more {
  flex: none;
  display: inline-flex;
  align-items: center;
  gap: 2px;
  border: 0;
  background: none;
  color: #2f6b4f;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.notice-close {
  flex: none;
  border: 0;
  background: none;
  color: var(--muted, #6b7280);
  padding: 2px;
  cursor: pointer;
}
.board {
  margin-inline: auto;
  width: min(94%, 58rem);
}
.notice-body span.expanded {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.notice-body strong {
  overflow-wrap: anywhere;
}
</style>
