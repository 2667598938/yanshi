// This fixture mounts only the two candidate components, not the full app.
import { createApp } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import Workspace from '../src/components/WorkspaceSection.vue'
import Help from '../src/views/HelpCenterView.vue'
import { workspaces } from '../src/router/navigation'
import '@fontsource/inter/400.css'
import '@fontsource/inter/500.css'
import '@fontsource/inter/600.css'
import '@fontsource/inter/700.css'
import 'misans/lib/Normal/MiSansVF.min.css'
import '../src/assets/styles/main.css'
import '../src/assets/styles/responsive.css'
import '../src/assets/styles/tokens.css'
import '../src/assets/styles/motion.css'
import '../src/assets/styles/typography.css'
import '../src/assets/styles/unbound-release.css'

const router = createRouter({
  history: createMemoryHistory(),
  routes: workspaces.review.tabs.map(tab => ({
    path: tab.to,
    component: { render: () => null },
    meta: { workspace: 'review', workspaceTab: tab.id },
  })),
})
await router.push('/stats')
createApp(Workspace).use(router).mount('#workspace')
createApp(Help).use(router).mount('#help')
