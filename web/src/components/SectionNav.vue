<script setup>
import { ref } from 'vue'
import { ArrowLeft, ArrowUpRight, ChevronDown } from 'lucide-vue-next'
defineProps({ section: { type: Object, required: true } })
const open = ref(false)
</script>
<template>
  <aside class="section-index" @keydown.esc="open = false">
    <router-link class="index-home" to="/me"><ArrowLeft :size="16" />个人中心</router-link>
    <h2>{{ section.title }}</h2>
    <button
      class="index-toggle"
      :aria-expanded="open"
      aria-controls="local-navigation"
      @click="open = !open"
    >
      {{ section.title }}<ChevronDown :size="16" />
    </button>
    <nav id="local-navigation" :class="{ expanded: open }" :aria-label="section.title">
      <router-link
        v-for="tab in section.tabs"
        :key="tab.to"
        :to="tab.to"
        @click="open = false"
        :aria-current="tab.to === section.current.to ? 'page' : undefined"
        >{{ tab.label }}<ArrowUpRight :size="16"
      /></router-link>
    </nav>
  </aside>
</template>
