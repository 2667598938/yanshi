import { bootstrap } from './app/bootstrap'

bootstrap()

if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js', { updateViaCache: 'none' }).catch((error) => {
      console.warn('离线页面缓存暂不可用', error)
    })
  })
}
