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
  <div class="b-root">
    <div class="b-nav">
      <button class="ub-icon-btn" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div class="b-nav-title">动态</div>
      <button class="ub-btn ub-btn--primary b-compose" @click="showCompose = true"><Plus :size="16" />发动态</button>
    </div>

    <div class="ub-page ub-page--narrow b-page">
      <div class="ub-segmented b-tabs">
        <button :class="{ 'is-active': tab === 'all' }" @click="switchTab('all')">全部动态</button>
        <button :class="{ 'is-active': tab === 'mine' }" @click="switchTab('mine')">我的帖子</button>
      </div>

      <div v-if="loadError" class="ub-empty b-empty-card" role="status">
        <div class="ub-empty__title">{{ loadError }}</div>
        <button class="ub-btn ub-btn--secondary ub-btn--sm" @click="load">重新加载</button>
      </div>
      <div v-if="loading" class="ub-empty">读取中…</div>
      <div v-else-if="!loadError && !rows.length && !pending.length" class="ub-empty b-empty-card">
        <div class="ub-empty__title">{{ tab === 'mine' ? '你还没有发过动态' : '这里还是空的' }}</div>
        <div class="ub-empty__sub">
          {{
            tab === 'mine'
              ? '发一条，记录今天学了什么、卡在哪里，或一点小进展。'
              : '动态是研友们的学习记录：今天学了什么、卡在哪里、一点小进展，都可以发一条。'
          }}
        </div>
        <button class="ub-btn ub-btn--primary ub-btn--sm" @click="showCompose = true">
          <Plus :size="14" />发第一条动态
        </button>
      </div>
      <div v-else-if="rows.length || pending.length" class="post-list">
        <div v-for="p in pending" :key="p.id" class="ub-card ub-card--interactive b-post-card is-pending">
          <div class="post-head">
            <BlobImage class="p-avatar" :src="auth.user?.avatar_key" :fallback="''" />
            <span class="p-name">{{ auth.user?.nickname || '我' }}</span>
            <span class="p-time">{{ fmtLocal(p.createdAt) }}</span>
          </div>
          <div class="p-content">{{ p.content }}</div>
          <div class="p-foot">
            <span class="ub-tag ub-tag--warning">待上传 · 仅本机可见</span>
          </div>
        </div>
        <button
          v-for="p in rows"
          :key="p.id"
          class="ub-card ub-card--interactive b-post-card"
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
            <span v-if="p.mine" class="ub-tag ub-tag--blue">我发布的</span>
          </div>
        </button>
      </div>
    </div>

    <div v-if="showCompose" class="b-mask" @click.self="showCompose = false">
      <div class="b-sheet">
        <div class="b-sheet-title">发动态</div>
        <textarea
          v-model="draft"
          class="ub-textarea"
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
          <button class="ub-btn ub-btn--primary ub-btn--sm" :disabled="posting" @click="publish">
            <Check :size="15" />{{ posting ? '发布中…' : '发布' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
@media (min-width: 960px) {
  .b-nav,
  .b-page {
    max-width: 960px;
    margin: 0 auto;
    padding-left: 0;
    padding-right: 0;
  }
  .b-nav {
    padding-top: 28px;
    padding-bottom: 8px;
  }
}
.b-compose { margin-left: auto; }
.b-tabs { margin-bottom: var(--ub-space-4); }
.b-empty-card {
  text-align: center;
  padding: 30px 18px;
  background: var(--ub-surface);
  border-radius: var(--ub-radius-xl);
  box-shadow: var(--ub-shadow-card);
}
.post-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.b-post-card {
  text-align: left;
  background: var(--ub-surface);
  font: inherit;
  width: 100%;
  padding: var(--ub-space-5);
  box-shadow: var(--ub-shadow-card);
  color: var(--ub-ink);
  cursor: pointer;
}
.b-post-card.is-pending {
  border: 1px dashed var(--ub-warning);
  background: var(--ub-warning-soft);
  cursor: default;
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
  background: var(--ub-surface-soft);
  flex-shrink: 0;
}
.p-name {
  font-size: 14px;
  font-weight: 650;
}
.p-time {
  margin-left: auto;
  font-size: 12px;
  color: var(--ub-faint);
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
  color: var(--ub-faint);
}
.p-foot span {
  display: inline-flex;
  align-items: center;
  gap: 3px;
}
.compose-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 10px;
  font-size: 12px;
  color: var(--ub-faint);
}
.compose-legal {
  margin-top: 10px;
  font-size: 12px;
  color: var(--ub-faint);
  line-height: 1.6;
}
.compose-legal a {
  color: var(--ub-link);
  cursor: pointer;
  text-decoration: none;
}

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
