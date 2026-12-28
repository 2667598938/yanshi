<script setup>
import { computed, onMounted } from 'vue'
import InfinityMark from '../../shared/ui/InfinityMark.vue'
import { useRoute } from 'vue-router'
import { useAppearanceStore } from '../../features/operations/stores/appearance'
import { Compass, Search, ShieldCheck } from 'lucide-vue-next'
import { useAuthStore } from '../../features/account/stores/auth'
import { useNotificationsStore } from '../../features/notifications/stores/notifications'
import { useTimerStore } from '../../features/study/stores/timer'
import { useLearningSettingsStore } from '../../features/study/stores/learningSettings'
import { goalCompletionPercent, useDailyGoalMinutes } from '../../features/study/composables/useStudyGoal'
import { MAJOR_TRACKS } from '../../features/study/data/subjects'
import { activeNavigation, desktopLinks } from '../router/navigation'

defineEmits(['search'])
const route = useRoute()
const appearance = useAppearanceStore()
const auth = useAuthStore()
const notifications = useNotificationsStore()
const timer = useTimerStore()
const settings = useLearningSettingsStore()
const active = computed(() => activeNavigation(route))
// 侧栏底部“今日目标进度”卡：接真实数据（今日分钟 / 每日目标），非原型演示数字。
const goalMin = useDailyGoalMinutes()
const progress = computed(() => goalCompletionPercent(timer.todayMin, goalMin.value))
const progressFill = computed(() => Math.min(100, progress.value ?? 0))
const trackLabel = computed(
  () => {
    const plan = settings.value.examPlan
    if (plan?.major && plan.schoolKey === (auth.user?.target_school || '')) return plan.major
    return MAJOR_TRACKS[settings.value.majorTrack]?.label || '通用考研（全学科）'
  },
)
onMounted(() => {
  settings.load().catch(() => {})
  timer.load?.().catch(() => {})
})
</script>

<template>
  <aside class="desktop-nav" aria-label="电脑端导航">
    <router-link to="/" class="desktop-brand"
      ><span class="brand-mark" aria-hidden="true"><InfinityMark /></span
      ><span
        >{{ appearance.config.brand_name }}<small>{{ appearance.config.nav_subtitle }}</small></span
      ></router-link
    >
    <router-link to="/spaces" class="desktop-link desktop-space-link">
      <Compass :size="18" aria-hidden="true" /><span>切换学习空间</span>
    </router-link>
    <button
      type="button"
      class="desktop-link desktop-search"
      aria-haspopup="dialog"
      @click="$emit('search', $event.currentTarget)"
    >
      <Search :size="18" aria-hidden="true" /><span>页面搜索</span>
    </button>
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
        <router-link to="/focus" class="desktop-quick-focus">{{ timer.current ? '返回计时' : '专注 ' + settings.value.focusMin + ' 分钟' }} →</router-link>
      </div>
      <router-link to="/plan" class="desktop-track-card">
        <span>分科周计划 →</span><strong>{{ trackLabel }}</strong>
      </router-link>
    </div>
  </aside>
</template>

<style scoped>
.desktop-track-card {
  text-decoration: none;
}
.desktop-track-card strong {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.desktop-search {
  min-height: 44px;
  width: 100%;
  border: 1px solid var(--line);
  background: transparent;
  cursor: pointer;
  text-align: left;
  margin-bottom: 12px;
}
.desktop-space-link {
  margin-bottom: 12px;
  border: 1px solid var(--line);
  border-radius: 12px;
}
</style>
