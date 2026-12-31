<script setup>
import { watch, ref, computed, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { GUEST_TASK_PATH, PUBLIC_PAGES } from './router/access'
import TabBar from './components/TabBar.vue'
import DesktopNav from './components/DesktopNav.vue'
import ToastLayer from './components/ToastLayer.vue'
import ConfirmDialog from './components/ConfirmDialog.vue'
import ConflictDialog from './components/ConflictDialog.vue'
import CommunityIssues from './components/CommunityIssues.vue'
import OfflineBanner from './components/OfflineBanner.vue'
import { useTimerStore } from './stores/timer'
import { useAppStore } from './stores/app'
import { useSubjectsStore } from './stores/subjects'
import { useAuthStore } from './stores/auth'
import { useTimerOwnership } from './composables/useTimerOwnership'
import SessionIssues from './components/SessionIssues.vue'
import { useGroupPresence } from './composables/useGroupPresence'
import { useNotificationsStore } from './stores/notifications'
import { useClockStore } from './stores/clock'
import AdminNav from './components/AdminNav.vue'
import StudyStatusBar from './components/StudyStatusBar.vue'
import NoticeBar from './components/NoticeBar.vue'
import NoticePopup from './components/NoticePopup.vue'
import SiteFooter from './components/SiteFooter.vue'
import { useAppearanceStore } from './stores/appearance'
import { Search, Bell, Compass } from 'lucide-vue-next'
import BrandLockup from './components/BrandLockup.vue'
import SectionNav from './components/SectionNav.vue'
import { sectionFor } from './router/sections'
import PageSearch from './components/PageSearch.vue'
import { useLiveEventsStore } from './stores/liveEvents'

const timer = useTimerStore()
const appearance = useAppearanceStore()
const liveEvents = useLiveEventsStore()
const app = useAppStore()
const subjects = useSubjectsStore()
const route = useRoute()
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
const section = computed(() => (showDesktopNav.value ? sectionFor(route.path) : null))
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
    class="app-shell campus"
    :class="{
      'with-desktop-nav': showDesktopNav,
      'campus-default': appearance.isDefault && !appearance.version,
      'auth-shell': !showDesktopNav && !auth.isSuperAdmin,
      'admin-shell': auth.isSuperAdmin,
      'login-shell': route.name === 'login',
      'guest-shell': route.path === GUEST_TASK_PATH,
      'onboarding-shell': route.name === 'onboarding',
    }"
    :style="{ '--notice-h': noticeH + 'px' }"
    :data-live="liveEvents.connected ? 'sse' : 'poll'"
  >
    <a href="#main-content" class="skip-link">跳到主要内容</a>
    <AdminNav
      v-if="auth.isSuperAdmin && route.meta.requiresAdmin"
      @search="pageSearch?.open($event)"
    />
    <div ref="noticeStack" class="notice-stack">
      <DesktopNav v-if="showDesktopNav" @search="pageSearch?.open($event)" />
      <div v-if="searchAvailable && !auth.isSuperAdmin" class="mobile-page-search">
        <BrandLockup />
        <router-link to="/spaces" aria-label="切换学习空间"><Compass :size="20" /></router-link>
        <router-link
          to="/messages"
          aria-label="消息中心"
          :class="{ 'has-unread': notifications.unread }"
          ><Bell :size="20"
        /></router-link>
        <button
          type="button"
          aria-haspopup="dialog"
          aria-label="页面搜索"
          @click="pageSearch?.open($event.currentTarget)"
        >
          <Search :size="20" aria-hidden="true" />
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
      <StudyStatusBar v-if="isLearner && !auth.activatingAccount" />
    </div>
    <SessionIssues v-if="isLearner && !auth.activatingAccount" />
    <CommunityIssues v-if="isLearner" />
    <main
      id="main-content"
      class="app-main"
      :class="{ 'no-tab': route.meta.hideTabbar }"
      :data-view="route.path.split('/')[1] || 'home'"
      :data-page="route.name"
      tabindex="-1"
    >
      <NoticeBar
        v-if="
          mayRenderRoute &&
          isLearner &&
          ['home', 'me', 'vip', 'activities', 'messages'].includes(route.name)
        "
        :key="'top-' + auth.user.id + '-' + route.name"
        placement="top"
        :page="route.name"
      />
      <NoticeBar
        v-if="mayRenderRoute && isLearner && route.name === 'messages'"
        :key="'messages-' + auth.user.id"
        placement="message"
      />
      <div v-if="mayRenderRoute && section" class="section-frame">
        <SectionNav :section="section" />
        <div class="section-body"><router-view :key="route.path" /></div>
      </div>
      <router-view v-else-if="mayRenderRoute" :key="route.meta.workspace || route.path" />
      <SiteFooter v-if="mayRenderRoute" />
    </main>
    <TabBar v-if="mayRenderRoute && !auth.isSuperAdmin && !route.meta.hideTabbar" />
    <PageSearch v-if="searchAvailable" ref="pageSearch" />
    <ToastLayer />
    <NoticePopup v-if="isLearner" />
    <ConfirmDialog />
    <ConflictDialog v-if="isLearner && !auth.activatingAccount" />
  </div>
</template>

<style>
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
