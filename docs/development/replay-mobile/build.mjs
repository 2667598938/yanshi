import { build } from 'vite'
import vue from '@vitejs/plugin-vue'

// Return the output in memory. Skip config, environment and offline plugins.
const result = await build({
  configFile: false,
  envFile: false,
  publicDir: false,
  logLevel: 'error',
  plugins: [
    {
      name: 'local-help-fixture',
      enforce: 'pre',
      resolveId(id, importer) {
        if (!importer?.endsWith('/HelpCenterView.vue')) return
        if (id === '../api') return '\0help-fixture'
        if (id === '../components/BlobImage.vue') return '\0blank-image'
      },
      load(id) {
        if (id === '\0help-fixture')
          return 'export const helpApi = { categories: async () => [], articles: async () => [] }'
        if (id === '\0blank-image') return 'export default { render: () => null }'
      },
    },
    vue(),
  ],
  build: {
    write: false,
    target: 'esnext',
    cssCodeSplit: false,
    rolldownOptions: { input: 'replay-mobile/entry.js' },
  },
})
const files = Object.create(null)
for (const item of result.output) {
  const content = item.type === 'chunk' ? item.code : item.source
  files['/' + item.fileName] = Buffer.from(content).toString('base64')
}
const entry = result.output.find(item => item.type === 'chunk' && item.isEntry)
const style = result.output.find(item => item.fileName.endsWith('.css'))
process.stdout.write(JSON.stringify({ files, entry: entry.fileName, style: style.fileName }))
