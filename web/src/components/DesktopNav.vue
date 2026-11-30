<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { ShieldCheck } from 'lucide-vue-next'
import { useAuthStore } from '../stores/auth'
import { useNotificationsStore } from '../stores/notifications'
import { BRAND } from '../config/brand'
import { activeNavigation, desktopLinks } from '../router/navigation'

const route = useRoute()
const auth = useAuthStore()
const notifications = useNotificationsStore()
const active = computed(() => activeNavigation(route))
</script>

<template>
  <aside class="desktop-nav" aria-label="电脑端导航">
    <router-link to="/" class="desktop-brand"><img class="brand-mark" :src="BRAND.iconSrc" alt="" /><span>研时<small>沉潜一日，功不唐捐</small></span></router-link>
    <nav aria-label="主要功能">
      <router-link
        v-for="link in desktopLinks"
        :key="link.id"
        :to="link.to"
        class="desktop-link"
        :class="{ active: active === link.id }"
        :aria-current="active === link.id ? 'page' : undefined"
      >
        <component :is="link.icon" :size="18" />
        <span>{{ link.label }}</span>
        <span v-if="link.id === 'me' && notifications.unread" class="desktop-count" :aria-label="`${notifications.unread} 条未读消息`">{{ notifications.unread > 99 ? '99+' : notifications.unread }}</span>
      </router-link>
    </nav>
    <router-link v-if="auth.isAdmin" to="/admin" class="desktop-link desktop-admin-link" :class="{ active: active === 'admin' }" :aria-current="active === 'admin' ? 'page' : undefined"><ShieldCheck :size="18" /><span>管理后台</span></router-link>
  </aside>
</template>
