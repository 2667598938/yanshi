<script setup>
import InfinityMark from './InfinityMark.vue'
import { useAppearanceStore } from '../stores/appearance'
const appearance = useAppearanceStore()
</script>
<template>
  <router-link to="/" class="campus-brand" :title="appearance.config.nav_subtitle">
    <InfinityMark aria-hidden="true" /><span>{{ appearance.config.brand_name }}</span>
  </router-link>
</template>
