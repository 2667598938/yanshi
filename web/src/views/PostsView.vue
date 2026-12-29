<script setup>
import { ref, onMounted, onBeforeUnmount, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, Plus, MessageCircle, ChevronRight, Check } from 'lucide-vue-next'
import { postApi } from '../api'
import { fmtShort } from '../utils/time'
import BlobImage from '../components/BlobImage.vue'
import { useToast } from '../composables/useToast'
import { useAuthStore } from '../stores/auth'
import { localAccountScope } from '../db'
import {
  pendingPosts,
  queuePost,
  cachedPosts,
  pullCommunityMirrors,
  SYNCED_EVENT,
} from '../sync/community'
import { scheduleSync } from '../sync/engine'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const { toast } = useToast()

const tab = ref('all')
const rows = ref([])
const pending = ref([])
const loading = ref(true)
const loadError = ref('')
const showCompose = ref(false)
const draft = ref('')
const posting = ref(false)
let requestId = 0

function fmtTime(v) {
  return fmtShort(v)
}

function fmtLocal(ms) {
  return fmtShort(new Date(ms).toISOString())
}

async function load() {
  const id = ++requestId
  const owner = auth.user?.id
  const scope = localAccountScope()
  const path = route.path
  const selectedTab = tab.value
  const sameRequest = () =>
    id === requestId && owner === auth.user?.id && path === route.path && selectedTab === tab.value
  const isCurrent = () => sameRequest() && scope.isCurrent()

  rows.value = []
  loadError.value = ''
  loading.value = Boolean(owner)
  if (!owner) return

  try {
    const drafts = await pendingPosts()
    if (!isCurrent()) return
    pending.value = drafts

    let result
    if (selectedTab === 'mine') {
      await pullCommunityMirrors().catch(() => {})
      if (!isCurrent()) return
      result = await cachedPosts()
    } else result = await postApi.list()
    if (isCurrent()) rows.value = result
  } catch (e) {
    if (isCurrent()) loadError.value = e.message || '动态加载失败，请重试'
  } finally {
    if (sameRequest()) {
      loading.value = false
      if (!scope.isCurrent()) loadError.value = '账号数据已切换，请重新加载'
    }
  }
}

function switchTab(t) {
  tab.value = t
  load()
}

async function saveLocal(text) {
  const row = await queuePost(text)
  pending.value.unshift(row)
  draft.value = ''
  showCompose.value = false
  toast('已保存到本机，联网后自动上传')
  scheduleSync(0)
}

async function publish() {
  const text = draft.value.trim()
  if (!text) return toast('写点什么再发布')
  posting.value = true
  try {
    await saveLocal(text)
  } finally {
    posting.value = false
  }
}

onMounted(() => {
  load()
  window.addEventListener(SYNCED_EVENT, load)
})
watch(
  () => auth.user?.id,
  () => {
    pending.value = []
    load()
  },
)
onBeforeUnmount(() => {
  requestId += 1
  window.removeEventListener(SYNCED_EVENT, load)
})
</script>

<template>
  <div class="ub-r2">
    <div class="nav">
      <button class="back" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div class="nav-title">动态</div>
      <button class="compose-btn" @click="showCompose = true"><Plus :size="16" />发动态</button>
    </div>

    <div class="page">
      <div class="tabs">
        <button :class="{ on: tab === 'all' }" @click="switchTab('all')">全部动态</button>
        <button :class="{ on: tab === 'mine' }" @click="switchTab('mine')">我的帖子</button>
      </div>

      <div v-if="loadError" class="empty-guide" role="status">
        <div class="empty-title">{{ loadError }}</div>
        <button class="btn btn-outline btn-sm" @click="load">重新加载</button>
      </div>
      <div v-if="loading" class="empty">读取中…</div>
      <div v-else-if="!loadError && !rows.length && !pending.length" class="empty-guide">
        <div class="empty-title">{{ tab === 'mine' ? '你还没有发过动态' : '这里还是空的' }}</div>
        <div class="empty-sub">
          {{
            tab === 'mine'
              ? '发一条，记录今天学了什么、卡在哪里，或一点小进展。'
              : '动态是研友们的学习记录：今天学了什么、卡在哪里、一点小进展，都可以发一条。'
          }}
        </div>
        <button class="btn btn-primary btn-sm" @click="showCompose = true">
          <Plus :size="14" />发第一条动态
        </button>
      </div>
      <div v-else-if="rows.length || pending.length" class="post-list">
        <div v-for="p in pending" :key="p.id" class="post-card is-pending">
          <div class="post-head">
            <BlobImage class="p-avatar" :src="auth.user?.avatar_key" :fallback="''" />
            <span class="p-name">{{ auth.user?.nickname || '我' }}</span>
            <span class="p-time">{{ fmtLocal(p.createdAt) }}</span>
          </div>
          <div class="p-content">{{ p.content }}</div>
          <div class="p-foot">
            <span class="p-pending">待上传 · 仅本机可见</span>
          </div>
        </div>
        <button
          v-for="p in rows"
          :key="p.id"
          class="post-card"
          @click="router.push(`/posts/${p.id}`)"
        >
          <div class="post-head">
            <BlobImage class="p-avatar" :src="p.author?.avatar_key" :fallback="''" />
            <span class="p-name">{{ p.author?.nickname || '研友' }}</span>
            <span class="p-time">{{ fmtTime(p.created_at) }}</span>
          </div>
          <div class="p-content">{{ p.content }}</div>
          <div class="p-foot">
            <span><MessageCircle :size="13" />{{ p.comment_count }} 条评论</span>
            <span v-if="p.mine" class="p-mine">我发布的</span>
          </div>
        </button>
      </div>
    </div>

    <div v-if="showCompose" class="mask" @click.self="showCompose = false">
      <div class="sheet">
        <div class="sheet-title">发动态</div>
        <textarea
          v-model="draft"
          class="ta"
          rows="5"
          maxlength="2000"
          placeholder="记录今天的学习、困惑或一点小进展…"
        ></textarea>
        <div class="compose-legal">
          发布即表示同意
          <a @click.prevent="router.push('/disclaimer')">《免责声明》</a>
          ，请勿发布违规或侵权内容
        </div>
        <div class="compose-foot">
          <span>{{ draft.trim().length }}/2000</span>
          <button class="btn btn-primary btn-sm" :disabled="posting" @click="publish">
            <Check :size="15" />{{ posting ? '发布中…' : '发布' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
@media (min-width: 960px) {
  .nav,
  .page {
    max-width: 960px;
    margin: 0 auto;
    padding-left: 0;
    padding-right: 0;
  }
  .nav {
    padding-top: 28px;
    padding-bottom: 8px;
  }
}
.back {
  border: none;
  background: #fff;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--sub);
  cursor: pointer;
  box-shadow: var(--shadow-soft);
}
.compose-btn {
  margin-left: auto;
  border: none;
  border-radius: 10px;
  background: var(--primary);
  color: #fff;
  font-size: 14px;
  font-weight: 600;
  padding: 9px 13px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  cursor: pointer;
}
.tabs {
  display: flex;
  gap: 6px;
  background: #fff;
  border-radius: 12px;
  padding: 4px;
  margin-bottom: 12px;
  box-shadow: var(--shadow-soft);
}
.tabs button {
  flex: 1;
  border: none;
  background: transparent;
  padding: 9px 0;
  border-radius: 9px;
  font-size: 14px;
  color: var(--sub);
  cursor: pointer;
}
.tabs button.on {
  background: var(--primary);
  color: #fff;
  font-weight: 600;
}
.empty-guide {
  text-align: center;
  padding: 30px 18px;
  background: #fff;
  border-radius: var(--radius);
  box-shadow: var(--shadow-soft);
}
.empty-title {
  font-size: 16px;
  font-weight: 800;
}
.empty-sub {
  margin: 7px 0 14px;
  font-size: 14px;
  color: var(--sub);
  line-height: 1.7;
}
.post-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.post-card {
  text-align: left;
  background: #fff;
  border: none;
  border-radius: var(--radius);
  padding: 14px 16px;
  box-shadow: var(--shadow-soft);
  color: var(--ink);
  cursor: pointer;
}
.post-card.is-pending {
  border: 1px dashed #e6c98a;
  background: #fffdf7;
  cursor: default;
}
.p-pending {
  color: #a5781f;
  font-weight: 600;
}
.post-head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.p-avatar {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  object-fit: cover;
  background: #eef3f9;
  flex-shrink: 0;
}
.p-name {
  font-size: 14px;
  font-weight: 700;
}
.p-time {
  margin-left: auto;
  font-size: 12px;
  color: var(--faint);
}
.p-content {
  margin-top: 9px;
  font-size: 14px;
  line-height: 1.72;
  white-space: pre-wrap;
  word-break: break-word;
}
.p-foot {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 10px;
  font-size: 12px;
  color: var(--faint);
}
.p-foot span {
  display: inline-flex;
  align-items: center;
  gap: 3px;
}
.p-mine {
  color: var(--primary);
}
.mask {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.45);
  display: flex;
  align-items: flex-end;
  justify-content: center;
  z-index: 150;
}
.sheet {
  width: 100%;
  max-width: 520px;
  background: #fff;
  border-radius: 22px 22px 0 0;
  padding: 22px 18px calc(22px + env(safe-area-inset-bottom));
}
.sheet-title {
  font-size: 16px;
  font-weight: 800;
  text-align: center;
  margin-bottom: 12px;
}
.ta {
  width: 100%;
  box-sizing: border-box;
  border: 1.5px solid var(--line);
  border-radius: 12px;
  padding: 12px 14px;
  font-size: 14px;
  font-family: inherit;
  background: #fafbfe;
  resize: vertical;
  outline: none;
}
.ta:focus {
  border-color: var(--primary);
}
.compose-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 10px;
  font-size: 12px;
  color: var(--faint);
}
.compose-legal {
  margin-top: 10px;
  font-size: 12px;
  color: var(--faint);
  line-height: 1.6;
}
.compose-legal a {
  color: var(--primary);
  cursor: pointer;
  text-decoration: none;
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
.ub-r2 .post-card {
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 16px;
  box-shadow: 0 4px 16px #243a5e08;
}
.ub-r2 .p-content {
  line-height: 1.85;
  overflow-wrap: anywhere;
}
.ub-r2 .post-card.is-pending {
  border-inline-start: 3px solid #d99a45;
}
.ub-r2 .p-foot {
  flex-wrap: wrap;
  gap: 10px;
}
.ub-r2 .compose-btn {
  min-height: 40px;
}
.ub-r2 .tab {
  min-height: 40px;
  transition:
    background 0.18s,
    color 0.18s;
}
.ub-r2 .compose-foot {
  flex-wrap: wrap;
  gap: 8px;
}
</style>
