<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { workspaces } from '../router/navigation'

const route = useRoute()
const workspace = computed(() => workspaces[route.meta.workspace])
</script>

<template>
  <div class="workspace-section">
    <header class="workspace-header">
      <h1>{{ workspace.title }}</h1>
      <p v-if="workspace.sub" class="workspace-sub">{{ workspace.sub }}</p>
      <nav class="workspace-tabs" :aria-label="workspace.title">
        <router-link
          v-for="tab in workspace.tabs"
          :key="tab.id"
          :to="tab.to"
          class="workspace-tab"
          :aria-current="tab.id === route.meta.workspaceTab ? 'page' : undefined"
        >
          {{ tab.label }}
        </router-link>
      </nav>
    </header>
    <router-view :key="route.path" />
  </div>
</template>

<style scoped>
.workspace-header {
  max-width: 1220px;
  margin: 0 auto;
  padding: 20px 16px 4px;
}

.workspace-header h1 {
  margin: 0 0 4px;
  color: var(--ink);
  font-size: clamp(23px, 3vw, 30px);
  line-height: 1.3;
}

.workspace-sub {
  margin: 0 0 12px;
  color: var(--sub);
  font-size: 14px;
}

.workspace-tabs {
  display: flex;
  gap: 4px;
  padding: 4px;
  border: 1px solid rgba(79, 70, 229, 0.1);
  border-radius: 12px;
  background: rgba(79, 70, 229, 0.07);
}

.workspace-tab {
  flex: 1;
  display: grid;
  place-items: center;
  min-height: var(--study-hit, 44px);
  padding: 0 5px;
  border-radius: 9px;
  color: var(--sub);
  text-align: center;
  text-decoration: none;
  white-space: normal;
  min-width: 0;
  overflow-wrap: anywhere;
}

.workspace-tab:focus-visible {
  outline: 3px solid var(--study-focus);
  outline-offset: 1px;
}

.workspace-tab:hover {
  background: rgba(79, 70, 229, 0.08);
  color: var(--primary);
}

.workspace-tab[aria-current='page'] {
  background: var(--card);
  color: var(--primary);
  font-weight: 700;
  box-shadow: 0 2px 8px rgba(17, 24, 39, 0.08);
}

@media (min-width: 600px) {
  .workspace-header {
    padding: 24px 28px 4px;
  }
  .workspace-tabs {
    width: fit-content;
  }
  .workspace-tab {
    flex: none;
    min-width: 100px;
    padding: 0 14px;
  }
}
</style>
