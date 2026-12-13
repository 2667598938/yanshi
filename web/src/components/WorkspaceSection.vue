<script setup>
import { computed, ref, watch, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import {
  ChartNoAxesCombined,
  CalendarCheck2,
  NotebookPen,
  BookOpenText,
  ScrollText,
  RotateCcw,
  LibraryBig,
  MessagesSquare,
  Files,
} from 'lucide-vue-next'
import { workspaces } from '../router/navigation'

const route = useRoute()
const workspace = computed(() => workspaces[route.meta.workspace])
const icons = {
  stats: ChartNoAxesCombined,
  tasks: CalendarCheck2,
  mistakes: NotebookPen,
  cloze: BookOpenText,
  papers: ScrollText,
  retest: RotateCcw,
  rooms: LibraryBig,
  posts: MessagesSquare,
  resources: Files,
}
const strip = ref(null)
function reveal() {
  const el = strip.value
  const tab = el?.querySelector('[aria-current="page"]')
  if (tab && el.scrollWidth > el.clientWidth)
    el.scrollLeft = tab.offsetLeft - (el.clientWidth - tab.offsetWidth) / 2
}
onMounted(reveal)
watch(() => route.meta.workspaceTab, reveal, { flush: 'post' })
</script>
<template>
  <div class="workspace-section">
    <header class="workspace-header">
      <h1>{{ workspace.title }}</h1>
      <nav ref="strip" class="workspace-tabs no-scrollbar" :aria-label="workspace.title">
        <router-link
          v-for="tab in workspace.tabs"
          :key="tab.id"
          :to="tab.to"
          class="workspace-tab"
          :aria-current="tab.id === route.meta.workspaceTab ? 'page' : undefined"
        >
          <component :is="icons[tab.id]" :size="18" aria-hidden="true" />{{ tab.label }}
        </router-link>
      </nav>
    </header>
    <div class="workspace-content">
      <router-view :key="route.path" />
    </div>
  </div>
</template>
