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
import { messageApi } from '../../../api'
import { fmtShort, fmtDateTime } from '../../../shared/utils/time'
import { useToast } from '../../../shared/composables/useToast'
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
const listError = ref('')
let retryTimer = null
let failures = 0
function cancelRetry() {
  clearTimeout(retryTimer)
  retryTimer = null
}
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
  cancelRetry()
  refreshing.value = true
  try {
    const next = await messageApi.list(PAGE_SIZE)
    if (!active) return
    failures = 0
    listError.value = ''
    const readIds = new Set(rows.value.filter((row) => row.is_read).map((row) => row.id))
    for (const row of next) {
      if (readIds.has(row.id)) row.is_read = true
    }
    rows.value = next
    hasMore.value = next.length === PAGE_SIZE
  } catch (e) {
    if (!active) return
    listError.value = e.message || '消息加载失败'
    if ((!e.status || e.status >= 500 || e.status === 408) && failures < 4) {
      retryTimer = setTimeout(requestRefresh, 2000 * 2 ** failures++)
    }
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

onMounted(() => {
  requestRefresh()
  window.addEventListener('online', requestRefresh)
})
onBeforeUnmount(() => {
  active = false
  cancelRetry()
  window.removeEventListener('online', requestRefresh)
})
watch(() => live.messagesSeq, requestRefresh)
watch(detail, refreshWhenIdle)
</script>

<template>
  <div class="ub-r2">
    <div class="nav">
      <button aria-label="返回" class="back" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div class="nav-title">消息中心</div>
      <button class="read-all" @click="readAll"><CheckCheck :size="15" />全部已读</button>
    </div>

    <div class="page">
      <p class="msg-scope">
        当前显示最近 {{ rows.length }} 条{{
          hasMore ? '，更早消息可继续加载' : ''
        }}。未读数统计账号内全部消息{{
          unreadHint ? '，其中包含尚未加载的更早消息' : ''
        }}。“全部已读”会标记账号内全部消息（含未加载）。
      </p>
      <div v-if="listError" role="status">
        {{ listError }}
        <button class="btn btn-outline" :disabled="refreshing" @click="requestRefresh">重新加载消息</button>
      </div>
      <div v-if="loading" class="empty">读取中…</div>
      <div v-else-if="!rows.length && !listError" class="empty">还没有消息</div>
      <div v-else class="card list">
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
          class="load-earlier"
          :disabled="loadingMore || refreshing"
          @click="loadEarlier"
        >
          {{ loadingMore ? '加载中…' : '加载更早消息' }}
        </button>
      </div>
    </div>

    <div v-if="detail" class="mask" @click.self="detail = null">
      <div class="sheet">
        <div class="detail-kind">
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
        <button v-if="detail.link" class="btn btn-primary btn-block" @click="goLink">
          去看看<ChevronRight :size="16" />
        </button>
        <button class="btn btn-ghost btn-block mt8" @click="detail = null">关闭</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
@media (min-width: 960px) {
  .nav,
  .page {
    max-width: 900px;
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
.read-all {
  margin-left: auto;
  border: none;
  background: none;
  color: var(--primary);
  font-size: 14px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  gap: 3px;
  cursor: pointer;
}
.list {
  padding: 2px 16px;
}
.msg-scope {
  margin: 0 0 12px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--faint);
}
.load-earlier {
  display: block;
  width: 100%;
  border: none;
  background: transparent;
  color: var(--primary);
  font-size: 14px;
  padding: 14px 0;
  cursor: pointer;
}
.load-earlier:disabled {
  color: var(--faint);
  cursor: default;
}
.msg-row {
  display: flex;
  align-items: flex-start;
  gap: 11px;
  padding: 13px 0;
  border-bottom: 1px solid var(--line);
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
  background: #eef0fe;
  color: var(--purple);
}
.k-vip {
  background: #fff3df;
  color: var(--accent-deep);
}
.k-content {
  background: #fdecec;
  color: var(--red);
}
.k-system {
  background: #e6f0fb;
  color: var(--primary);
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
  font-weight: 700;
  flex: 1;
}
.msg-time {
  font-size: 12px;
  color: var(--faint);
  flex-shrink: 0;
}
.msg-preview {
  margin-top: 3px;
  font-size: 14px;
  color: var(--faint);
  line-height: 1.55;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.unread-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--tomato);
  margin-top: 6px;
  flex-shrink: 0;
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
.detail-kind {
  font-size: 12px;
  color: var(--faint);
}
.detail-title {
  font-size: 16px;
  font-weight: 800;
  margin-top: 4px;
}
.detail-time {
  font-size: 12px;
  color: var(--faint);
  margin-top: 4px;
}
.detail-content {
  margin: 14px 0 18px;
  font-size: 14px;
  color: var(--sub);
  line-height: 1.8;
  white-space: pre-wrap;
}
</style>

<style scoped>
.ub-r2{min-width:0;}.ub-r2 :is(a,button,input,textarea,select,[tabindex]):focus-visible{outline:2px solid var(--primary,#2866d2);outline-offset:3px;}.ub-r2 .tnum{font-variant-numeric:tabular-nums;}@keyframes ub-local-in{from{opacity:.5;transform:translateY(4px)}to{opacity:1;transform:none}}@media(prefers-reduced-motion:reduce){.ub-r2 :where(*,*::before,*::after){animation:none!important;transition:none!important;}}
.ub-r2 .msg-row{border-radius:11px;padding-block:14px;cursor:pointer;transition:background .2s;}.ub-r2 .msg-row.ub-unread{background:#3478eb09;}.ub-r2 .msg-row.ub-unread .msg-title{font-weight:650;}.ub-r2 .msg-main{min-width:0;}.ub-r2 :is(.msg-title,.msg-preview){overflow-wrap:anywhere;}.ub-r2 .unread-dot{flex-shrink:0;animation:ub-local-in .22s both;}.ub-r2 .detail-content{line-height:1.85;overflow-wrap:anywhere;}.ub-r2 :is(.load-earlier,.read-all){min-height:40px;}@media(hover:hover){.ub-r2 .msg-row:hover{background:#3478eb12;}}
</style>
