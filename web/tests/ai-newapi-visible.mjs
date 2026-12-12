// Opt-in: invoked by the loopback-only server integration test with an isolated fixture user.
import { spawn } from 'node:child_process'
import { setTimeout as pause } from 'node:timers/promises'
import { fileURLToPath } from 'node:url'
import assert from 'node:assert/strict'
import net from 'node:net'
const { chromium } = await import(process.env.YANSHI_PLAYWRIGHT_MODULE || 'playwright')
const backend = new URL(process.argv[2])
assert.equal(backend.hostname, '127.0.0.1')
const probe = net.createServer()
await new Promise((resolve) => probe.listen(0, '127.0.0.1', resolve))
const port = probe.address().port
await new Promise((resolve) => probe.close(resolve))
const web = fileURLToPath(new URL('..', import.meta.url))
const origin = 'http://127.0.0.1:' + port
const vite = spawn(
  process.execPath,
  ['node_modules/vite/bin/vite.js', '--host', '127.0.0.1', '--port', String(port)],
  { cwd: web, env: { ...process.env, YANSHI_DEV_API_ORIGIN: backend.origin }, stdio: 'ignore' },
)
let browser, page
try {
  let ready = false
  for (let i = 0; i < 80; i++) {
    try {
      if ((await fetch(origin + '/login')).ok) {
        ready = true
        break
      }
    } catch {}
    await pause(125)
  }
  assert(ready, 'local Vite did not start')
  browser = await chromium.launch({
    executablePath: process.env.YANSHI_CHROMIUM,
    headless: true,
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu'],
  })
  page = await browser.newPage({ viewport: { width: 390, height: 844 }, reducedMotion: 'reduce' })
  await page.route('**/*', (route) =>
    new URL(route.request().url()).hostname === '127.0.0.1' ? route.continue() : route.abort(),
  )
  const login = await page.request.post(origin + '/api/v1/auth/login', {
    data: { email: 'wallet-member@example.com', password: 'Member2028' },
  })
  assert.equal(login.status(), 200, 'synthetic browser session login')
  page.on('response', (r) => {
    if (r.url().includes('/api/v1/ai')) console.error(r.status(), new URL(r.url()).pathname)
  })
  await page.goto(origin + '/ai', { waitUntil: 'domcontentloaded' })
  await page.getByPlaceholder('输入你的问题…').fill('Browser fixture stream')
  const answer = page.getByRole('article', { name: 'AI 回答' }).last()
  let t = Date.now()
  await page.getByRole('button', { name: '发送问题', exact: true }).click()
  let stamps = []
  for (const text of ['prefix', 'prefixmiddle', 'prefixmiddleend']) {
    await page.waitForFunction(
      (x) =>
        Array.from(document.querySelectorAll('article,[role=article]')).some(
          (a) => a.textContent.trim() === x && a.getBoundingClientRect().height > 0,
        ),
      text,
      { timeout: 35000 },
    )
    assert(await answer.isVisible())
    stamps.push(Date.now() - t)
  }
  await page.waitForFunction(() =>
    document.querySelector('[aria-label="AI 回答"][aria-busy="false"]'),
  )
  assert(stamps[1] > stamps[0] && stamps[2] > stamps[1])
  console.log(
    JSON.stringify({ visible: 'real Vue AiAnswer', viewport: 390, deltaMilliseconds: stamps }),
  )
} catch (error) {
  console.error(
    'fixture UI:',
    await page
      ?.locator('body')
      .innerText()
      .catch(() => ''),
  )
  throw error
} finally {
  try {
    await browser?.close()
  } finally {
    vite.kill()
  }
}
