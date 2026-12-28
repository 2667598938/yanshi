<script setup>
import { watch, ref, computed, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { GUEST_TASK_PATH, PUBLIC_PAGES } from './router/access'
import InfinityMark from '../shared/ui/InfinityMark.vue'
import TabBar from './components/TabBar.vue'
import DesktopNav from './components/DesktopNav.vue'
import ToastLayer from '../shared/ui/ToastLayer.vue'
import ConfirmDialog from '../shared/ui/ConfirmDialog.vue'
import ConflictDialog from '../platform/sync/components/ConflictDialog.vue'
import CommunityIssues from '../features/community/components/CommunityIssues.vue'
import OfflineBanner from '../platform/sync/components/OfflineBanner.vue'
import { useTimerStore } from '../features/study/stores/timer'
import { useAppStore } from './stores/app'
import { useSubjectsStore } from '../features/study/stores/subjects'
import { useAuthStore } from '../features/account/stores/auth'
import { useTimerOwnership } from '../features/study/composables/useTimerOwnership'
import SessionIssues from '../features/account/components/SessionIssues.vue'
import { useGroupPresence } from '../features/rooms/composables/useGroupPresence'
import { useNotificationsStore } from '../features/notifications/stores/notifications'
import { useClockStore } from '../shared/stores/clock'
import WorkspaceGate from '../admin/components/WorkspaceGate.vue'
import AdminNav from '../admin/components/AdminNav.vue'
import StudyStatusBar from '../features/study/components/StudyStatusBar.vue'
import NoticePopup from '../features/notifications/components/NoticePopup.vue'
import SiteFooter from './components/SiteFooter.vue'
import { useAppearanceStore } from '../features/operations/stores/appearance'
import { Search } from 'lucide-vue-next'
import PageSearch from './components/PageSearch.vue'
import { useLiveEventsStore } from '../features/notifications/stores/liveEvents'

const workspaceReady = ref(false)
const timer = useTimerStore()
const appearance = useAppearanceStore()
const liveEvents = useLiveEventsStore()
const app = useAppStore()
const subjects = useSubjectsStore()
const route = useRoute()
const categoryTitles = { learning: '学习设置', content: '学习内容', account: '账号与会员', group: '一起学', data: '数据与关于' }
watch(
  () => [route.path, route.meta.title, appearance.config?.brand_name],
  () => {
    const label = categoryTitles[route.params?.category] || route.meta.title || '考研学习平台'
    document.title = `${label} · ${appearance.config?.brand_name || 'Unbound'}`
  },
  { immediate: true, flush: 'post' },
)
watch(() => route.path, async (path, old) => {
  if (!old || !path || path === old) return
  await nextTick()
  const active = document.activeElement
  if (active?.closest('input, textarea, select, [role="dialog"], [contenteditable="true"]')) return
  document.getElementById('main-content')?.focus({ preventScroll: true })
}, { flush: 'post' })
const router = useRouter()
const showDesktopNav = computed(
  () =>
    auth.isLoggedIn !== false &&
    !auth.isSuperAdmin &&
    !PUBLIC_PAGES.has(route.path) &&
    route.name !== 'onboarding',
)
const auth = useAuthStore()
const isLearner = computed(() => auth.isLoggedIn && !auth.isSuperAdmin)
const mayRenderRoute = computed(() => PUBLIC_PAGES.has(route.path) || auth.isLoggedIn !== false)
const pageSearch = ref(null)
const searchAvailable = computed(
  () => auth.isLoggedIn && !PUBLIC_PAGES.has(route.path) && route.name !== 'onboarding',
)
const notifications = useNotificationsStore()
const clock = useClockStore()
watch(
  () => auth.isLoggedIn,
  (loggedIn) => {
    if (loggedIn === false && !PUBLIC_PAGES.has(route.path)) {
      router.replace({ path: '/login', query: { redirect: route.fullPath } })
    }
  },
)
const noticeStack = ref(null)
const noticeH = ref(0)
let noticeObserver = null
function measureNotices() {
  noticeH.value = noticeStack.value?.offsetHeight || 0
}
onMounted(() => {
  if (typeof ResizeObserver !== 'undefined') {
    noticeObserver = new ResizeObserver(measureNotices)
    if (noticeStack.value) noticeObserver.observe(noticeStack.value)
  }
  measureNotices()
  window.addEventListener('resize', measureNotices)
})
watch(
  () => [auth.user?.is_private_mode, timer.remoteLease, timer.leaseLost],
  () => nextTick(measureNotices),
)
clock.start()
useGroupPresence()
useTimerOwnership()
watch(
  () => auth.user?.id,
  (id) => {
    if (id) {
      notifications.start()
      liveEvents.start()
    } else {
      notifications.stop()
      liveEvents.stop()
    }
  },
  { immediate: true },
)
onBeforeUnmount(() => {
  notifications.stop()
  liveEvents.stop()
  clock.stop()
  noticeObserver?.disconnect()
  window.removeEventListener('resize', measureNotices)
})

// 番茄完成提示音（Web Audio 合成，无需音频文件）
function playChime() {
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext
    const ctx = new Ctx()
    const notes = [523.25, 659.25, 783.99] // C5-E5-G5 上行音
    notes.forEach((f, i) => {
      const osc = ctx.createOscillator()
      const gain = ctx.createGain()
      osc.type = 'sine'
      osc.frequency.value = f
      const t = ctx.currentTime + i * 0.18
      gain.gain.setValueAtTime(0, t)
      gain.gain.linearRampToValueAtTime(0.22, t + 0.03)
      gain.gain.exponentialRampToValueAtTime(0.001, t + 1.2)
      osc.connect(gain)
      gain.connect(ctx.destination)
      osc.start(t)
      osc.stop(t + 1.25)
    })
    setTimeout(() => ctx.close().catch(() => {}), 2000)
  } catch {
    /* 音频不可用时静默 */
  }
}

let lastHandled = 0
watch(
  () => timer.lastFinished?.at,
  (at) => {
    if (!at || at === lastHandled) return
    lastHandled = at
    const { session, auto } = timer.lastFinished
    if (!auto || session.status !== 'done') return
    const subj = subjects.byId[session.subjectId]?.name || ''
    playChime()
    if (app.notifyEnabled && 'Notification' in window && Notification.permission === 'granted') {
      new Notification(`${appearance.config.brand_name} · 一次专注完成`, {
        body: `${subj} ${Math.round(session.actualSec / 60)} 分钟，大雪深埋，静候春来。`,
      })
    }
  },
)
</script>

<template>
  <div
    class="app-shell"
    :class="{
      'with-desktop-nav': showDesktopNav,
      'auth-shell': !showDesktopNav && !auth.isSuperAdmin,
      'admin-shell': auth.isSuperAdmin,
      'with-admin-nav': auth.isSuperAdmin && route.meta.requiresAdmin,
      'login-shell': route.name === 'login',
      'onboarding-shell': route.name === 'onboarding',
    }"
    :style="{ '--notice-h': noticeH + 'px' }"
    :data-live="liveEvents.connected ? 'sse' : 'poll'"
  >
    <a href="#main-content" class="skip-link">跳到主要内容</a>
    <DesktopNav v-if="showDesktopNav" @search="pageSearch?.open($event)" />
    <AdminNav
      v-if="workspaceReady && auth.isSuperAdmin && route.meta.requiresAdmin"
      @search="pageSearch?.open($event)"
    />
    <div ref="noticeStack" class="notice-stack">
      <div v-if="searchAvailable && !auth.isSuperAdmin" class="mobile-page-search">
        <router-link class="mobile-brand" to="/">
          <InfinityMark aria-hidden="true" /><span>{{ appearance.config.brand_name }}</span>
        </router-link>
        <button
          type="button"
          aria-haspopup="dialog"
          @click="pageSearch?.open($event.currentTarget)"
        >
          <Search :size="17" aria-hidden="true" /> 页面搜索
        </button>
      </div>
      <div v-if="isLearner && auth.user?.is_private_mode" class="privacy-banner">
        隐私模式已开启，小组内其他人看不到你的学习数据
      </div>
      <div v-if="isLearner && timer.remoteLease && !timer.current" class="privacy-banner">
        另一设备正在主计时：{{ timer.remoteLease.label || '专注中' }}，本机仅查看。
      </div>
      <div v-if="isLearner && timer.leaseLost" class="privacy-banner">
        本机已失去主计时权限并暂停。<button @click="timer.abort()">
          结束本机记录并同步检查冲突
        </button>
      </div>
      <OfflineBanner v-if="route.path !== GUEST_TASK_PATH" />
      <StudyStatusBar v-if="isLearner" />
    </div>
    <SessionIssues v-if="isLearner" />
    <CommunityIssues v-if="isLearner" />
    <main
      id="main-content"
      class="app-main"
      :class="{ 'no-tab': route.meta.hideTabbar }"
      :data-view="route.path.split('/')[1] || 'home'"
      :data-page="route.name"
      tabindex="-1"
    >
      <WorkspaceGate v-if="mayRenderRoute && route.meta.requiresAdmin" :key="auth.user?.id" @ready="workspaceReady = $event">
        <router-view :key="route.meta.workspace || route.path" />
      </WorkspaceGate>
      <router-view v-else-if="mayRenderRoute" :key="[auth.user?.id, route.meta.workspace || route.path].join(':')" />
      <SiteFooter v-if="mayRenderRoute" />
    </main>
    <TabBar v-if="mayRenderRoute && !auth.isSuperAdmin && !route.meta.hideTabbar" />
    <PageSearch v-if="searchAvailable" ref="pageSearch" />
    <ToastLayer />
    <NoticePopup v-if="isLearner" />
    <ConfirmDialog />
    <ConflictDialog v-if="isLearner" />
  </div>
</template>

<style>
.mobile-page-search {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-inline: 14px;
  gap: 12px;
  background: var(--bg);
}
.mobile-brand {
  display: flex;
  align-items: center;
  gap: 6px;
  min-height: 44px;
  min-width: 0;
  font-weight: 750;
  font-size: 16px;
  color: var(--ink);
  text-decoration: none;
}
.mobile-page-search .mobile-brand .infinity-mark {
  width: 32px;
  height: 24px;
  flex: none;
}
.mobile-brand span {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.mobile-page-search button {
  flex: none;
  font-size: 13px;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 44px;
  padding-inline: 9px;
  color: var(--ink);
  background: transparent;
  border: 0;
  cursor: pointer;
}
@media (min-width: 960px) {
  .mobile-page-search {
    display: none;
  }
}
.app-shell.admin-shell {
  max-width: none;
  box-shadow: none;
}
.admin-shell .app-main {
  padding-bottom: 24px;
}
.admin-shell .page {
  max-width: 1400px;
  margin: auto;
}
/* 新手引导不进入工作台侧栏，独立居中，避免桌面被侧栏切成两半。 */
@media (min-width: 960px) {
  .app-shell.auth-shell.onboarding-shell {
    max-width: 760px;
    margin: 0 auto;
    box-shadow: none;
  }
  .app-shell.onboarding-shell .app-main {
    max-width: none;
    padding-bottom: 0;
    min-height: calc(100dvh - var(--notice-h, 0px));
  }
  .app-shell.onboarding-shell .page {
    max-width: 640px;
    margin: 0 auto;
    padding: 40px 0 32px;
  }
}
.privacy-banner {
  position: sticky;
  top: 0;
  z-index: 220;
  background: #eee9f5;
  color: #67527d;
  font-size: 14px;
  padding: 7px 12px;
  text-align: center;
}
</style>
