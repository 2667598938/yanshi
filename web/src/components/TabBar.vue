<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { enterPrimaryPage } from '../router/primaryKeyboard'
import { useTimerStore } from '../stores/timer'
import { useNotificationsStore } from '../stores/notifications'
import { activeNavigation, mobileLinks } from '../router/navigation'

const route = useRoute()
const router = useRouter()
const timer = useTimerStore()
const notifications = useNotificationsStore()
const active = computed(() => activeNavigation(route))
</script>

<template>
  <nav class="tabbar" aria-label="移动端主要功能" :style="{ '--tab-count': mobileLinks.length }">
    <router-link
      v-for="link in mobileLinks"
      :key="link.id"
      :to="link.to"
      @keydown.enter="enterPrimaryPage($event, router, link.to)"
      class="tab-item"
      :class="{ 'is-active': active === link.id, 'tab-focus': link.id === 'focus' }"
      :aria-current="active === link.id ? 'page' : undefined"
    >
      <span v-if="link.id === 'focus'" class="tab-fab">
        <component :is="link.icon" :size="24" :stroke-width="2.1" />
        <span v-if="timer.current" class="run-dot" aria-label="当前有专注记录正在计时" />
      </span>
      <component v-else :is="link.icon" :size="21" :stroke-width="2.1" />
      <span :class="{ 'tab-label-hidden': link.id === 'focus' }">{{ link.label }}</span>
      <span
        v-if="link.id === 'me' && notifications.unread"
        class="notification-count"
        :aria-label="`${notifications.unread} 条未读消息`"
        >{{ notifications.unread > 99 ? '99+' : notifications.unread }}</span
      >
    </router-link>
  </nav>
</template>

<style scoped>
body .tabbar {
  grid-template-columns: repeat(var(--tab-count), minmax(0, 1fr));
}
.tab-item {
  position: relative;
  min-width: 0;
  white-space: nowrap;
}
.tab-item.tab-focus {
  color: var(--faint);
  padding-top: 0;
}
/* 原型中央专注钮：渐变圆角胶囊（无文字），重置 main.css 中的浮动定位 */
.tab-item.tab-focus .tab-fab {
  position: static;
  top: auto;
  left: auto;
  width: auto;
  height: auto;
  transform: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 7px clamp(8px, 3vw, 15px);
  border-radius: 999px;
  background: var(--primary-grad);
  color: #fff;
  box-shadow: 0 8px 22px rgba(79, 70, 229, 0.28);
  transition:
    transform 150ms cubic-bezier(0.22, 1, 0.36, 1),
    box-shadow 180ms ease;
}

.tab-item.tab-focus:active .tab-fab {
  transform: scale(0.94);
}
.tab-item.is-active {
  color: var(--primary);
}
/* 原型中央专注钮无可见文字：视觉隐藏，文本仍在 DOM（测试与无障碍保留） */
.tab-label-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}
.notification-count {
  position: absolute;
  top: 3px;
  right: 12%;
  background: var(--tomato);
  color: #fff;
  border-radius: 12px;
  font-size: 12px;
  padding: 1px 5px;
}
</style>
