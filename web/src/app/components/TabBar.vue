<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useTimerStore } from '../../features/study/stores/timer'
import { useNotificationsStore } from '../../features/notifications/stores/notifications'
import { activeNavigation, mobileLinks } from '../router/navigation'

const route = useRoute()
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
      class="tab-item"
      :class="{ 'is-active': active === link.id, 'tab-focus': link.id === 'focus' }"
      :aria-current="active === link.id ? 'page' : undefined"
    >
      <span v-if="link.id === 'focus'" class="tab-fab">
        <component :is="link.icon" :size="21" :stroke-width="2.1" />
        <span v-if="timer.current" class="run-dot" aria-label="当前有专注记录正在计时" />
      </span>
      <component v-else :is="link.icon" :size="21" :stroke-width="2.1" />
      <span>{{ link.label }}</span>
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
  background: var(--card);
  box-shadow: 0 -5px 22px rgba(20,49,83,.055);
  grid-template-columns: repeat(var(--tab-count), minmax(0, 1fr));
}
.tab-item {
  position: relative;
  min-width: 0;
  white-space: nowrap;
}
.tab-item.tab-focus {
  color: var(--faint);
}
.tab-item .tab-fab {
  position: relative;
  inset: auto;
  width: 21px;
  height: 21px;
  transform: none;
  color: inherit;
  border: 0;
  box-shadow: none;
  background: transparent;
}
.tab-fab .run-dot {
  right: -6px;
  top: -3px;
  background: #0a846d;
}
.tab-item.is-active {
  color: var(--primary);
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
