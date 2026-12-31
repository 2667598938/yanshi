import { createApp, h, reactive } from 'vue'
import { createPinia } from 'pinia'
import router from './router'
import App from './App.vue'
import '@fontsource/inter/400.css'
import '@fontsource/inter/500.css'
import '@fontsource/inter/600.css'
import '@fontsource/inter/700.css'
import 'misans/lib/Normal/MiSansVF.min.css'
import './assets/styles/main.css'
import './assets/styles/responsive.css'
import './assets/styles/tokens.css'
import './assets/styles/motion.css'
import './assets/styles/typography.css'
import './assets/styles/unbound-release.css'
import './assets/styles/campus.css'
import './assets/styles/sections.css'
import 'katex/dist/katex.min.css'
import { isSessionRejected, useAuthStore } from './stores/auth'
import { useTimerStore } from './stores/timer'
import { afterLogin, afterLogout } from './sync/account'
import { useProfileStore } from './stores/profile'
import BrandOpening from './components/BrandOpening.vue'
import { BRAND } from './config/brand'
import { claimBrandOpening } from './utils/openingPolicy'
import { useAppearanceStore } from './stores/appearance'
import { requestPersistentStorage } from './db/imageCache'

const app = createApp(App)
app.use(createPinia())

const auth = useAuthStore()
const appearance = useAppearanceStore()
appearance.hydrate()
const openingState = reactive({ siteName: appearance.config.brand_name })
let openingApp = null
let focusMainAfterMount = false
// 只在本地开发允许显式回放；生产与正常访问始终遵守session策略。
const previewOpening =
  import.meta.env.DEV && new URLSearchParams(location.search).get('preview_intro') === '1'
if (previewOpening || claimBrandOpening(BRAND.opening)) {
  // 独立的轻量覆盖层先播放，账号恢复、路由和业务数据在下面同时准备。
  openingApp = createApp({
    render: () =>
      h(BrandOpening, {
        siteName: openingState.siteName,
        onDone: () => {
          focusMainAfterMount = !document.getElementById('main-content')
          queueMicrotask(() => {
            openingApp?.unmount()
            openingApp = null
          })
        },
      }),
  })
  openingApp.mount('#brand-opening')
}
appearance
  .load()
  .then(() => {
    openingState.siteName = appearance.config.brand_name
  })
  .catch(() => {
    openingState.siteName = appearance.config.brand_name
  })
let routerInstalled = false
async function mountApplication() {
  // 首次导航必须等账号恢复结束，避免旧缓存或有效Cookie被错误分流。
  if (!routerInstalled) {
    app.use(router)
    routerInstalled = true
  }
  await router.isReady()
  app.mount('#app')
  if (focusMainAfterMount && document.activeElement === document.body) {
    document.getElementById('main-content')?.focus({ preventScroll: true })
  }
  focusMainAfterMount = false
}

// 先用 refresh Cookie 恢复会话，再切换该账号的本地库并载入数据，最后挂载
function showRetry(message) {
  const root = document.getElementById('app')
  const status = document.createElement('p')
  status.setAttribute('role', 'status')
  status.textContent = message
  const retry = document.createElement('button')
  retry.type = 'button'
  retry.textContent = '重新确认登录状态'
  retry.onclick = () => {
    retry.disabled = true
    void boot().catch(showInitializationFailure)
  }
  root.replaceChildren(status, retry)
}

async function boot() {
  try {
    await auth.restore({ reportUnavailable: true })
  } catch {
    showRetry('暂时无法确认登录状态，学习数据未打开。')
    return
  }
  if (auth.user) {
    const owner = auth.user.id
    const generation = auth.sessionGeneration
    await afterLogin(owner)
    if (auth.user?.id === owner && auth.sessionGeneration === generation && auth.accessToken) {
      try {
        await auth.fetchMe()
      } catch (error) {
        if (
          auth.user?.id === owner &&
          auth.sessionGeneration === generation &&
          isSessionRejected(error)
        )
          auth.clear()
      }
    }
  }
  if (auth.user && !auth.isSuperAdmin) {
    // A local data read failure does not prove the server revoked the identity.
    try {
      await useProfileStore().load(true)
    } catch {
      /* Local profile data may be retried later. */
    }
  }
  if (!auth.user) await afterLogout()
  if (!auth.isSuperAdmin) useTimerStore().resumeOnLoad()
  void requestPersistentStorage()
  await mountApplication()
}

function showInitializationFailure(error) {
  console.error('本地数据初始化失败', error)
  showRetry('暂时无法载入学习数据，请重试。')
}

boot().catch(showInitializationFailure)

if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js', { updateViaCache: 'none' }).catch((error) => {
      console.warn('离线页面缓存暂不可用', error)
    })
  })
}
