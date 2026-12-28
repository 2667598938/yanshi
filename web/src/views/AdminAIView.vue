<script setup>
import { computed, ref } from 'vue'
import { Activity, Boxes, Cable, ScrollText } from 'lucide-vue-next'
import OverviewPanel from './admin-ai/OverviewPanel.vue'
import ConnectionsPanel from './admin-ai/ConnectionsPanel.vue'
import ModelsPanel from './admin-ai/ModelsPanel.vue'
import FreeAIPolicyPanel from './admin-ai/FreeAIPolicyPanel.vue'
import UsagePanel from './admin-ai/UsagePanel.vue'
import './admin-ai/admin-ai.css'

const panels = {
  overview: { label: '运行概览', icon: Activity, component: OverviewPanel },
  connections: { label: '渠道与密钥', icon: Cable, component: ConnectionsPanel },
  models: { label: '模型与发布', icon: Boxes, component: ModelsPanel },
  freePolicy: { label: '免费额度与预算', icon: Activity, component: FreeAIPolicyPanel },
  supplierPolicy: { label: '供应商支出预算', icon: Activity, component: FreeAIPolicyPanel },
  usage: { label: '用量与日志', icon: ScrollText, component: UsagePanel },
}
const active = ref('overview')
const connectionId = ref('')
const initialStatementConnection = ref('')
const selected = computed(() => panels[active.value])

function navigate(panel, connection = '') {
  connectionId.value = panel === 'models' ? connection : ''
  initialStatementConnection.value = panel === 'usage' ? connection : ''
  active.value = panel
}
</script>

<template>
  <div class="admin-ai">
    <header class="ai-heading">
      <h1>AI 管理</h1>
    </header>
    <nav class="ai-nav" aria-label="AI 管理页面">
      <button
        v-for="(panel, key) in panels"
        :key="key"
        type="button"
        :aria-current="key === active ? 'page' : undefined"
        @click="navigate(key)"
      >
        <component :is="panel.icon" :size="18" aria-hidden="true" />
        {{ panel.label }}
      </button>
    </nav>
    <Transition name="ai-tab-fade" mode="out-in">
      <component
        :is="selected.component"
        :key="active"
        :budget-mode="active === 'supplierPolicy' ? 'supplier' : 'free'"
        :connection-id="connectionId"
        :initial-statement-connection="initialStatementConnection"
        @navigate="navigate"
      />
    </Transition>
  </div>
</template>
