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
  color: var(--ub-ink);
  font-size: clamp(23px, 3vw, 30px);
  line-height: 1.3;
}

.workspace-sub {
  margin: 0 0 12px;
  color: var(--ub-sub);
  font-size: 14px;
}

.workspace-tabs {
  display: flex;
  gap: 4px;
  padding: 4px;
  border: 1px solid var(--ub-hairline);
  border-radius: 13px;
  background: var(--ub-field-soft);
}

.workspace-tab {
  flex: 1;
  display: grid;
  place-items: center;
  min-height: 44px;
  padding: 0 5px;
  border-radius: 9px;
  color: var(--ub-sub);
  text-align: center;
  text-decoration: none;
  white-space: nowrap;
}

.workspace-tab:hover {
  background: var(--ub-blue-soft);
  color: var(--ub-link);
}

.workspace-tab[aria-current='page'] {
  background: var(--ub-surface);
  color: var(--ub-link);
  font-weight: var(--ub-weight-heading);
  box-shadow: 0 2px 7px rgba(36, 57, 82, 0.07);
}
.workspace-tab {
  transition:
    background-color var(--ub-duration-control) var(--ub-ease-control),
    color var(--ub-duration-control) var(--ub-ease-control);
}
@media (prefers-reduced-motion: reduce) {
  .workspace-tab {
    transition: none;
  }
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
