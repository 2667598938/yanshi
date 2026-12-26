<script setup>
import { computed, watch, ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { workspaces } from '../router/navigation'

const route = useRoute()
const tabs = ref(null)
function revealTab() {
  const bar = tabs.value
  const item = bar?.querySelector('[aria-current="page"]')
  if (!item || bar.scrollWidth <= bar.clientWidth) return
  const a = item.getBoundingClientRect()
  const b = bar.getBoundingClientRect()
  if (a.left < b.left || a.right > b.right)
    bar.scrollLeft += a.left - b.left - (b.width - a.width) / 2
}
onMounted(revealTab)
watch(() => route.path, revealTab, { flush: 'post' })
const workspace = computed(() => workspaces[route.meta.workspace])
</script>

<template>
  <div class="workspace-section">
    <header class="workspace-header">
      <h1>{{ workspace.title }}</h1>

      <nav ref="tabs" class="workspace-tabs" :aria-label="workspace.title">
        <router-link
          v-for="tab in workspace.tabs"
          :key="tab.id"
          :to="tab.to"
          class="workspace-tab"
          :aria-label="tab.label"
          :aria-current="tab.id === route.meta.workspaceTab ? 'page' : undefined"
        >
          <span :class="{ 'full-label': tab.short }">{{ tab.label }}</span>
          <span v-if="tab.short" class="short-label">{{ tab.short }}</span>
        </router-link>
      </nav>
    </header>
    <router-view :key="route.path" />
  </div>
</template>

<style scoped>
.workspace-header {
  padding: 8px 16px 0;
}
.workspace-header h1 {
  position: absolute;
  clip-path: inset(50%);
  width: 1px;
  height: 1px;
  overflow: hidden;
}
.workspace-tabs {
  display: flex;
  overflow-x: auto;
  border-bottom: 1px solid var(--line);
}
.workspace-tab {
  flex: 1;
  min-width: 44px;
  justify-content: center;
  color: var(--sub);
  text-decoration: none;
  white-space: nowrap;
  border-bottom: 3px solid transparent;
}
.workspace-tab:focus-visible {
  outline-offset: -3px;
}
.workspace-tab:hover {
  color: var(--primary);
}
.workspace-tab[aria-current='page'] {
  color: var(--primary);
  border-color: currentColor;
  font-weight: 700;
}
.short-label {
  display: none;
}
@media (max-width: 540px) {
  .full-label {
    display: none;
  }
  .short-label {
    display: inline;
    font-size: 15px;
  }
}
@media (min-width: 600px) {
  .workspace-header {
    padding: 16px 28px 0;
  }
  .workspace-tab {
    flex: none;
    min-width: 84px;
    padding-inline: clamp(10px, 2vw, 26px);
    font-size: 15px;
  }
}
</style>
