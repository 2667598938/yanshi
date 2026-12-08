<script setup>
import { computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { ShieldCheck } from 'lucide-vue-next'
import { useAuthStore } from '../stores/auth'
import { useNotificationsStore } from '../stores/notifications'
import { useTimerStore } from '../stores/timer'
import { useAppStore } from '../stores/app'
import { useLearningSettingsStore } from '../stores/learningSettings'
import { MAJOR_TRACKS } from '../data/subjects'
import { activeNavigation, desktopLinks } from '../router/navigation'

const route = useRoute()
const auth = useAuthStore()
const notifications = useNotificationsStore()
const timer = useTimerStore()
const app = useAppStore()
const settings = useLearningSettingsStore()
const active = computed(() => activeNavigation(route))
// 侧栏底部“今日目标进度”卡：接真实数据（今日分钟 / 每日目标），非原型演示数字。
const goalMin = computed(() =>
  Math.max(1, Number(auth.user?.daily_goal_min || app.dailyGoalMin || 300)),
)
const progress = computed(() => Math.min(100, Math.round((timer.todayMin / goalMin.value) * 100)))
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
    <router-link to="/" class="desktop-brand"
      ><span class="brand-mark" aria-hidden="true">研</span
      ><span>研时<small>沉潜一日，功不唐捐</small></span></router-link
    >
    <div class="desktop-nav-label">学习空间</div>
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
        <span>{{ link.label }}</span>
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
    <div class="desktop-nav-foot">
      <div class="desktop-progress-card">
        <div class="desktop-progress-top">
          <span>今日目标进度</span><strong class="tnum">{{ progress }}%</strong>
        </div>
        <div
          class="desktop-progress-track"
          role="progressbar"
          :aria-valuenow="progress"
          aria-valuemin="0"
          aria-valuemax="100"
          aria-label="今日目标完成进度"
        >
          <span :style="{ width: progress + '%' }"></span>
        </div>
        <router-link to="/focus" class="desktop-quick-focus">快速专注 25m →</router-link>
      </div>
      <div class="desktop-track-card">
        <span>当前备考方向</span><strong>{{ trackLabel }}</strong>
      </div>
    </div>
  </aside>
</template>
