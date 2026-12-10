<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowLeft,
  Bell,
  Crown,
  ClipboardCheck,
  FileWarning,
  CheckCheck,
  ChevronRight,
} from 'lucide-vue-next'
import { messageApi } from '../api'
import { fmtShort, fmtDateTime } from '../utils/time'
import { useToast } from '../composables/useToast'
import { useNotificationsStore } from '../stores/notifications'
import { useLiveEventsStore } from '../stores/liveEvents'

const router = useRouter()
const notifications = useNotificationsStore()
const live = useLiveEventsStore()
const { toast } = useToast()

const rows = ref([])
const loading = ref(true)
const loadingMore = ref(false)
const refreshing = ref(false)
const hasMore = ref(false)
const detail = ref(null)
const PAGE_SIZE = 50
let refreshPending = false
let active = true
const loadedUnread = computed(() => rows.value.filter((m) => !m.is_read).length)
const unreadHint = computed(() => notifications.unread > loadedUnread.value)

const KIND = {
  apply: { icon: ClipboardCheck, cls: 'k-apply' },
  vip: { icon: Crown, cls: 'k-vip' },
  content: { icon: FileWarning, cls: 'k-content' },
  system: { icon: Bell, cls: 'k-system' },
}

function fmtTime(v) {
  return fmtDateTime(v)
}

async function refreshWhenIdle() {
  if (!active || !refreshPending || detail.value || loadingMore.value || refreshing.value) return
  refreshPending = false
  refreshing.value = true
  try {
    const next = await messageApi.list(PAGE_SIZE)
    const readIds = new Set(rows.value.filter((row) => row.is_read).map((row) => row.id))
    for (const row of next) {
      if (readIds.has(row.id)) row.is_read = true
    }
    rows.value = next
    hasMore.value = next.length === PAGE_SIZE
  } catch (e) {
    toast(e.message)
  } finally {
    loading.value = false
    refreshing.value = false
    void refreshWhenIdle()
  }
}

function requestRefresh() {
  refreshPending = true
  void refreshWhenIdle()
}

async function loadEarlier() {
  if (!rows.value.length || refreshing.value || loadingMore.value || !hasMore.value) return
  loadingMore.value = true
  try {
    const before = rows.value[rows.value.length - 1].id
    const older = await messageApi.list(PAGE_SIZE, before)
    const known = new Set(rows.value.map((m) => m.id))
    rows.value.push(...older.filter((m) => !known.has(m.id)))
    hasMore.value = older.length === PAGE_SIZE
  } catch (e) {
    toast(e.message)
  } finally {
    loadingMore.value = false
    void refreshWhenIdle()
  }
}

async function open(row) {
  detail.value = row
  if (!row.is_read) {
    try {
      const next = await messageApi.read(row.id)
      Object.assign(row, next)
      const current = rows.value.find((item) => item.id === row.id)
      if (current && current !== row) Object.assign(current, next)
      await notifications.refresh()
    } catch {
      /* 已读失败不阻断查看 */
    }
  }
}

async function readAll() {
  try {
    await messageApi.readAll()
    rows.value.forEach((r) => {
      r.is_read = true
    })
    await notifications.refresh()
    toast('已全部标为已读（含未加载的更早消息）')
  } catch (e) {
    toast(e.message)
  }
}

function goLink() {
  const link = detail.value?.link
  if (!link) return
  detail.value = null
  router.push(link)
}

onMounted(requestRefresh)
onBeforeUnmount(() => {
  active = false
})
watch(() => live.messagesSeq, requestRefresh)
watch(detail, refreshWhenIdle)
</script>

<template>
  <div class="b-root">
    <div class="b-nav">
      <button class="ub-icon-btn" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div class="b-nav-title">消息中心</div>
      <button class="ub-btn ub-btn--ghost ub-btn--sm b-read-all" @click="readAll"><CheckCheck :size="15" />全部已读</button>
    </div>

    <div class="ub-page ub-page--narrow b-page">
      <p class="ub-alert b-msg-scope">
        当前显示最近 {{ rows.length }} 条{{
          hasMore ? '，更早消息可继续加载' : ''
        }}。未读数统计账号内全部消息{{
          unreadHint ? '，其中包含尚未加载的更早消息' : ''
        }}。“全部已读”会标记账号内全部消息（含未加载）。
      </p>
      <div v-if="loading" class="ub-empty">读取中…</div>
      <div v-else-if="!rows.length" class="ub-empty">还没有消息</div>
      <div v-else class="ub-card b-list">
        <div v-for="m in rows" :key="m.id" class="msg-row" :class="{ 'ub-unread': !m.is_read }" role="button" tabindex="0" :aria-label="`${m.is_read ? '已读' : '未读'}：${m.title}`" @keydown.enter.self.prevent="open(m)" @keydown.space.self.prevent="open(m)" @click="open(m)">
          <span class="msg-ic" :class="KIND[m.kind]?.cls">
            <component :is="KIND[m.kind]?.icon || Bell" :size="17" />
          </span>
          <div class="msg-main">
            <div class="msg-head">
              <span class="msg-title">{{ m.title }}</span>
              <span class="msg-time">{{ fmtShort(m.created_at) }}</span>
            </div>
            <div class="msg-preview">{{ m.content }}</div>
          </div>
          <span v-if="!m.is_read" class="unread-dot"></span>
        </div>
        <button
          v-if="hasMore"
          class="ub-btn ub-btn--ghost ub-btn--sm b-load-earlier"
          :disabled="loadingMore || refreshing"
          @click="loadEarlier"
        >
          {{ loadingMore ? '加载中…' : '加载更早消息' }}
        </button>
      </div>
    </div>

    <div v-if="detail" class="b-mask" @click.self="detail = null">
      <div class="b-sheet">
        <div class="ub-tag ub-tag--blue">
          {{
            detail.kind === 'apply'
              ? '功能申请'
              : detail.kind === 'vip'
                ? '会员通知'
                : detail.kind === 'content'
                  ? '内容通知'
                  : '系统消息'
          }}
        </div>
        <div class="detail-title">{{ detail.title }}</div>
        <div class="detail-time">{{ fmtTime(detail.created_at) }}</div>
        <div class="detail-content">{{ detail.content }}</div>
        <button v-if="detail.link" class="ub-btn ub-btn--primary ub-btn--block" @click="goLink">
          去看看<ChevronRight :size="16" />
        </button>
        <button class="ub-btn ub-btn--ghost ub-btn--block b-mt8" @click="detail = null">关闭</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
@media (min-width: 960px) {
  .b-nav,
  .b-page {
    max-width: 900px;
    margin: 0 auto;
    padding-left: 0;
    padding-right: 0;
  }
  .b-nav {
    padding-top: 28px;
    padding-bottom: 8px;
  }
}
.b-read-all { margin-left: auto; color: var(--ub-link); }
.b-list { padding-block: var(--ub-space-1); }
.b-msg-scope {
  margin: 0 0 12px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--ub-faint);
}
.b-load-earlier { width: 100%; color: var(--ub-link); }
.msg-row {
  display: flex;
  align-items: flex-start;
  gap: 11px;
  min-height: 56px;
  padding: var(--ub-space-3) var(--ub-space-2);
  border-radius: var(--ub-radius-sm);
  border-bottom: 1px solid var(--ub-hairline);
  cursor: pointer;
}
.msg-row:last-child {
  border-bottom: none;
}
.msg-ic {
  width: 36px;
  height: 36px;
  border-radius: 11px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.k-apply {
  background: var(--ub-blue-soft);
  color: var(--ub-link);
}
.k-vip {
  background: var(--ub-warning-soft);
  color: var(--ub-warning);
}
.k-content {
  background: var(--ub-danger-soft);
  color: var(--ub-danger);
}
.k-system {
  background: var(--ub-blue-soft);
  color: var(--ub-blue);
}
.msg-main {
  flex: 1;
  min-width: 0;
}
.msg-head {
  display: flex;
  align-items: baseline;
  gap: 8px;
}
.msg-title {
  font-size: 14px;
  font-weight: 650;
  flex: 1;
}
.msg-time {
  font-size: 12px;
  color: var(--ub-faint);
  flex-shrink: 0;
}
.msg-preview {
  margin-top: 3px;
  font-size: 14px;
  color: var(--ub-faint);
  line-height: 1.55;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.unread-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--ub-danger);
  margin-top: 6px;
  flex-shrink: 0;
}
.detail-title {
  font-size: 16px;
  font-weight: 650;
  margin-top: 4px;
}
.detail-time {
  font-size: 12px;
  color: var(--ub-faint);
  margin-top: 4px;
}
.detail-content {
  margin: 14px 0 18px;
  font-size: 14px;
  color: var(--ub-sub);
  line-height: 1.8;
  white-space: pre-wrap;
}

@media (hover: hover) and (pointer: fine) { .msg-row:hover { background: var(--ub-blue-soft); } }
.msg-row.ub-unread { background: var(--ub-blue-soft); }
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
.b-sheet-title{font-size:var(--ub-text-xl);font-weight:var(--ub-weight-heading);letter-spacing:var(--ub-tracking-tight);margin-bottom:var(--ub-space-4);}
.b-sheet-tip{color:var(--ub-sub);font-size:var(--ub-text-sm);line-height:var(--ub-leading-normal);}
.b-sheet-foot{display:flex;gap:var(--ub-space-3);justify-content:flex-end;flex-wrap:wrap;margin-top:var(--ub-space-5);}
@keyframes ub-b-sheet-in{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:none}}
.b-root :is(a,button,input,textarea,select,[tabindex]):focus-visible{outline:2px solid var(--ub-focus);outline-offset:3px;}
.b-root :is(button,a,[role='button']){-webkit-tap-highlight-color:transparent;}
.b-root input[type='checkbox'],.b-root input[type='radio']{width:20px;height:20px;accent-color:var(--ub-blue);flex-shrink:0;}
@media (max-width:720px){.b-nav{padding-inline:var(--ub-space-4);}.b-sheet{padding:var(--ub-space-5);border-radius:var(--ub-radius-xl);}}
@media (prefers-reduced-motion:reduce){.b-root :where(*,*::before,*::after){animation:none!important;transition:none!important;}}
</style>
