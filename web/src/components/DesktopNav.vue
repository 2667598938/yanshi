<script setup>
import { computed, onMounted } from 'vue'
import BrandLockup from './BrandLockup.vue'
import { useRoute } from 'vue-router'
import { useAppearanceStore } from '../stores/appearance'
import { Compass, Search, ShieldCheck, Target, Bell } from 'lucide-vue-next'
import { useAuthStore } from '../stores/auth'
import { useNotificationsStore } from '../stores/notifications'
import { useTimerStore } from '../stores/timer'
import { useLearningSettingsStore } from '../stores/learningSettings'
import { goalCompletionPercent, useDailyGoalMinutes } from '../composables/useStudyGoal'
import { MAJOR_TRACKS } from '../data/subjects'
import { activeNavigation, desktopLinks } from '../router/navigation'

defineEmits(['search'])
const route = useRoute()
const appearance = useAppearanceStore()
const auth = useAuthStore()
const notifications = useNotificationsStore()
const timer = useTimerStore()
const settings = useLearningSettingsStore()
const active = computed(() => activeNavigation(route))

const goalMin = useDailyGoalMinutes()
const progress = computed(() => goalCompletionPercent(timer.todayMin, goalMin.value))
const progressFill = computed(() => Math.min(100, progress.value ?? 0))
const trackLabel = computed(
  () => MAJOR_TRACKS[settings.value.majorTrack]?.label || '通用考研（全学科）',
)
onMounted(() => {
  settings.load().catch(() => {})
  timer.load?.().catch(() => {})
})
</script>

<template>
  <aside class="desktop-nav" aria-label="电脑端导航">
    <BrandLockup />
    <nav aria-label="主要功能">
      <router-link
        v-for="link in desktopLinks"
        :key="link.id"
        :to="link.to"
        class="desktop-link"
        :class="{ active: active === link.id }"
        :aria-current="active === link.id ? 'page' : undefined"
      >
        <component :is="link.icon" :size="18" aria-hidden="true" />
        <span
          >{{ link.label.slice(0, 2)
          }}<span v-if="link.label.length > 2" :class="{ 'visually-hidden': link.id !== 'ai' }">{{
            link.label.slice(2)
          }}</span></span
        >
        <span
          v-if="link.id === 'me' && notifications.unread"
          class="desktop-count"
          :aria-label="`${notifications.unread} 条未读消息`"
          >{{ notifications.unread > 99 ? '99+' : notifications.unread }}</span
        >
      </router-link>
    </nav>
    <router-link
      v-if="auth.isAdmin"
      to="/admin"
      class="desktop-link desktop-admin-link"
      :class="{ active: active === 'admin' }"
      :aria-current="active === 'admin' ? 'page' : undefined"
      ><ShieldCheck :size="18" /><span>管理后台</span></router-link
    >
    <div class="top-tools">
      <button
        class="desktop-search"
        type="button"
        aria-haspopup="dialog"
        aria-label="页面搜索"
        title="页面搜索 (Ctrl / ⌘ K)"
        @click="$emit('search', $event.currentTarget)"
      >
        <Search :size="17" aria-hidden="true" /><span>搜索</span><kbd>⌘ K</kbd>
      </button>
      <router-link to="/spaces" aria-label="切换学习空间" title="切换学习空间"
        ><Compass :size="20"
      /></router-link>
      <router-link
        to="/messages"
        aria-label="消息中心"
        title="消息中心"
        :class="{ 'has-unread': notifications.unread }"
        ><Bell :size="20"
      /></router-link>
      <details
        class="goal-popover"
        @keydown.esc="$event.currentTarget.open = false"
        @focusout="
          !$event.currentTarget.contains($event.relatedTarget) &&
          ($event.currentTarget.open = false)
        "
      >
        <summary aria-label="今日目标进度" title="今日目标进度">
          <Target :size="18" /><span>{{ progress === null ? '目标' : progress + '%' }}</span>
        </summary>
        <div class="desktop-nav-foot">
          <div class="desktop-progress-card">
            <div class="desktop-progress-top">
              <span>今日目标进度</span>
              <strong v-if="progress !== null" class="tnum">{{ progress }}%</strong>
              <strong v-else>{{ goalMin === 0 ? '休息日' : '目标待设置' }}</strong>
            </div>
            <div
              v-if="progress !== null"
              class="desktop-progress-track"
              role="progressbar"
              :aria-valuenow="progressFill"
              :aria-valuetext="progress > 100 ? `${progress}%` : undefined"
              aria-valuemin="0"
              aria-valuemax="100"
              aria-label="今日目标完成进度"
            >
              <span :style="{ width: progressFill + '%' }"></span>
            </div>
            <router-link
              to="/focus"
              @click="$event.currentTarget.closest('details').open = false"
              class="desktop-quick-focus"
              >进入专注 →</router-link
            >
          </div>
          <div class="desktop-track-card">
            <span>当前备考方向</span><strong>{{ trackLabel }}</strong>
          </div>
        </div>
      </details>
    </div>
  </aside>
</template>
