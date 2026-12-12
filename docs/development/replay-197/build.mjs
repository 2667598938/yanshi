import { build } from 'vite'
const bundle = await build({
  configFile: false,
  envFile: false,
  publicDir: false,
  logLevel: 'error',
  define: { 'process.env.NODE_ENV': '"production"' },
  build: {
    write: false,
    lib: { entry: 'replay-197/entry.js', formats: ['iife'], name: 'GuestReplay' },
  },
})
const chunks = [bundle]
  .flat()
  .flatMap((result) => result.output)
  .filter((x) => x.type === 'chunk')
if (chunks.length !== 1) throw new Error('Expected one guest test bundle')
process.stdout.write(chunks[0].code)
