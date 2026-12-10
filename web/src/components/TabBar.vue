<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useTimerStore } from '../stores/timer'
import { useNotificationsStore } from '../stores/notifications'
import { activeNavigation, mobileLinks } from '../router/navigation'
import { moveIndicator } from '../utils/homeMotion.mjs'

const route = useRoute()
const timer = useTimerStore()
const notifications = useNotificationsStore()
const active = computed(() => activeNavigation(route))

// R3 dock 滑动指示：共享指示块跟随当前项滑动（批准稿 motion-register）。
const dock = ref(null)
const indicator = ref(null)
const indicatorReady = ref(false)
let resizeObserver

async function syncIndicator() {
  await nextTick()
  const target = dock.value?.querySelector('[aria-current="page"]')
  indicatorReady.value = moveIndicator(indicator.value, target, dock.value)
}

onMounted(() => {
  void syncIndicator()
  if (typeof ResizeObserver !== 'undefined' && dock.value) {
    resizeObserver = new ResizeObserver(() => void syncIndicator())
    resizeObserver.observe(dock.value)
  }
  window.addEventListener('resize', syncIndicator)
  window.addEventListener('orientationchange', syncIndicator)
})
onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  window.removeEventListener('resize', syncIndicator)
  window.removeEventListener('orientationchange', syncIndicator)
})
watch(active, () => void syncIndicator())
</script>

<template>
  <nav
    ref="dock"
    class="tabbar"
    aria-label="移动端主要功能"
    :style="{ '--tab-count': mobileLinks.length }"
  >
    <i
      ref="indicator"
      class="dock-indicator"
      :class="{ 'is-ready': indicatorReady }"
      aria-hidden="true"
    ></i>
    <router-link
      v-for="link in mobileLinks"
      :key="link.id"
      :to="link.to"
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
  /* position:fixed 已由全局样式提供，本身即指示块的定位上下文 */
  isolation: isolate;
}
/* R3 共享滑动指示：位于当前项下方，transform/width 过渡 */
.dock-indicator {
  position: absolute;
  z-index: 0;
  left: 0;
  top: 50%;
  height: 52px;
  margin-top: -26px;
  border-radius: 14px;
  background: var(--ub-blue-soft);
  opacity: 0;
  pointer-events: none;
  transition:
    transform 0.32s cubic-bezier(0.16, 1, 0.3, 1),
    width 0.32s cubic-bezier(0.16, 1, 0.3, 1),
    opacity 0.2s ease;
}
.dock-indicator.is-ready {
  opacity: 1;
}
.tab-item {
  position: relative;
  z-index: 1;
  min-width: 0;
  white-space: nowrap;
}
@media (prefers-reduced-motion: reduce) {
  .dock-indicator {
    transition: none;
  }
}
.tab-item.tab-focus {
  color: var(--ub-faint);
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
  background: linear-gradient(115deg, var(--ub-blue-deep), var(--ub-blue-bright));
  color: #fff;
  box-shadow: var(--ub-shadow-primary-lg);
  transition:
    transform 150ms cubic-bezier(0.22, 1, 0.36, 1),
    box-shadow 180ms ease;
}

.tab-item.tab-focus:active .tab-fab {
  transform: scale(0.94);
}
.tab-item.is-active {
  color: var(--ub-link);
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
  background: #b53333; /* 语义危险色常量，深色白字保对比 */
  color: #fff;
  border-radius: 12px;
  font-size: 12px;
  padding: 1px 5px;
}
</style>
