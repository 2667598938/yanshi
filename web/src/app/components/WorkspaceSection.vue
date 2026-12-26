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
  if (a.left < b.left || a.right > b.right) bar.scrollLeft += a.left - b.left - (b.width - a.width) / 2
}
onMounted(revealTab)
watch(() => route.path, revealTab, {flush: 'post'})
const workspace = computed(() => workspaces[route.meta.workspace])
</script>

<template>
  <div class="workspace-section">
    <header class="workspace-header">
      <h1>{{ workspace.title }}</h1>
      <p v-if="workspace.sub" class="workspace-sub">{{ workspace.sub }}</p>
      <nav ref="tabs" class="workspace-tabs" :aria-label="workspace.title">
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
  min-height: 44px;
  padding: 0 5px;
  border-radius: 9px;
  color: var(--sub);
  text-align: center;
  text-decoration: none;
  white-space: nowrap;
}

.workspace-tab:hover {
  background: rgba(79, 70, 229, 0.08);
  color: var(--primary);
}

.workspace-tab[aria-current='page'] {
  background: #fff;
  color: #4338ca;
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

@media(max-width:740px) {
  .workspace-header .workspace-tabs { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:4px; width:100%; padding:5px; }
  .workspace-header .workspace-tabs .workspace-tab { min-width:0; justify-content:center; padding:0 2px; font-size:14px; }
}
@media(min-width:741px) {
  .workspace-header .workspace-tabs { max-width:100%; overflow:auto; }
}
</style>
