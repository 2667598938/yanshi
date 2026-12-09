import { fileURLToPath } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'
import { offlinePlugin } from './build/offline.js'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue(), offlinePlugin()],
  build: {
    rolldownOptions: {
      input: {
        app: fileURLToPath(new URL('./index.html', import.meta.url)),
        motionStudio: fileURLToPath(new URL('./motion-studio.html', import.meta.url)),
      },
    },
  },
  server: {
    port: 27341,
    strictPort: true,
    proxy: {
      // 所有后端接口代理到本地 FastAPI（生产由 Nginx 同源托管，无需跨域）
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/health': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
