<script setup>
import { computed, onMounted, ref } from 'vue'
import { createIdentityClient, IdentityError } from '../src/api/identity.js'

const client = createIdentityClient()
const step = ref('email')
const email = ref('')
const proof = ref('')
const password = ref('')
const deliveryStatusTarget = ref(null)
const documents = ref([])
const accepted = ref([])
const busy = ref(false)
const loadingLegal = ref(false)
const legalUnavailable = ref(false)
const error = ref('')
const notice = ref('')

const titles = { terms: '用户协议', privacy: '隐私政策', disclaimer: '免责声明' }
let challengeId
let issueAttempt
let intent
let confirmation
const retryingConfirmation = ref(false)
const issueTarget = computed(() => {
  const address = email.value.trim()
  const domainStart = address.lastIndexOf('@') + 1
  return address.slice(0, domainStart) + address.slice(domainStart).toLowerCase()
})
const allAccepted = computed(() =>
  documents.value.length > 0 && documents.value.every(({ id }) => accepted.value.includes(id)),
)

async function readLegalDocuments() {
  loadingLegal.value = true
  legalUnavailable.value = false
  accepted.value = []
  documents.value = []
  const loaded = new Map()
  const visitedCursors = new Set()
  try {
    let cursor = null
    do {
      const page = await client.legalDocuments(cursor)
      for (const document of page.items) {
        // Only published same-origin routes can provide a readable document.
        if (!/^\/legal\/[A-Za-z0-9_-]+$/.test(document.content_ref) || loaded.has(document.id)) {
          throw new Error('Invalid legal document reference')
        }
        loaded.set(document.id, document)
      }
      cursor = page.next_cursor
      if (cursor !== null && (typeof cursor !== 'string' || !cursor || visitedCursors.has(cursor))) {
        throw new Error('Invalid legal document cursor')
      }
      visitedCursors.add(cursor)
    } while (cursor !== null)
    if (!loaded.size) throw new Error('Missing legal documents')
    documents.value = [...loaded.values()]
    return true
  } catch {
    legalUnavailable.value = true
    return false
  } finally {
    loadingLegal.value = false
  }
}

function restart() {
  step.value = 'email'
  proof.value = ''
  password.value = ''
  accepted.value = []
  challengeId = undefined
  issueAttempt = undefined
  deliveryStatusTarget.value = null
  intent = undefined
  confirmation = undefined
  retryingConfirmation.value = false
  error.value = ''
  notice.value = ''
}

async function issueChallenge() {
  const target = issueTarget.value
  if (issueAttempt?.target !== target) {
    issueAttempt = { target, key: crypto.randomUUID() }
    deliveryStatusTarget.value = null
  }
  const challenge = await client.issueChallenge(target, issueAttempt.key)
  if (challenge.state !== 'delivered') {
    // Query the same issue receipt when delivery is pending or unknown.
    deliveryStatusTarget.value = target
    error.value = '暂无法确认验证码是否送达。请检查邮箱后查询投递状态。'
    return
  }
  deliveryStatusTarget.value = null
  challengeId = challenge.challenge_id
  step.value = 'code'
  notice.value = '请输入发送到邮箱的验证码。'
}

async function verifyChallenge() {
  let verification
  try {
    verification = await client.verifyChallenge(challengeId, proof.value)
  } catch (failure) {
    // This request can spend the code even when the browser never receives a ticket.
    if (!(failure instanceof IdentityError) || failure.status >= 500 ||
        failure.code === 'STATE_CONFLICT' || failure.code === 'IDENTITY_REQUEST_FAILED') {
      restart()
      error.value = '无法确认验证码状态，请重新获取验证码。'
      return
    }
    throw failure
  } finally {
    proof.value = ''
  }
  try {
    intent = await client.createRegistrationIntent(verification.verification_ticket)
  } catch {
    restart()
    error.value = '无法开始注册，请重新验证邮箱。'
    return
  }
  step.value = 'confirm'
}

async function confirmRegistration() {
  if (!confirmation) {
    if (!allAccepted.value || !password.value) return
    confirmation = {
      intentTicket: intent.intent_ticket,
      documentIds: documents.value.map(({ id }) => id),
      password: password.value,
      idempotencyKey: crypto.randomUUID(),
    }
    password.value = ''
  }
  try {
    const result = await client.confirmRegistration(intent.intent_id, confirmation)
    if (result.login_required !== true) throw new Error('Unexpected registration result')
  } catch (failure) {
    // A successful status with an unreadable body can follow a committed registration.
    if (!(failure instanceof IdentityError) || failure.status >= 500 ||
        (failure.status >= 200 && failure.status < 300)) {
      retryingConfirmation.value = true
      error.value = '暂未收到注册确认。重试将提交同一确认请求。'
      return
    }
    confirmation = undefined
    retryingConfirmation.value = false
    if (failure.code === 'STATE_CONFLICT') {
      const previous = documents.value.map(({ id }) => id).sort().join(',')
      const fetched = await readLegalDocuments()
      const current = documents.value.map(({ id }) => id).sort().join(',')
      if (fetched && previous !== current) {
        notice.value = '协议已更新，请重新阅读并同意当前版本。'
      } else if (fetched) {
        restart()
        error.value = '注册状态发生变化，请重新验证邮箱。'
      }
      return
    }
    throw failure
  }
  restart()
  email.value = ''
  step.value = 'done'
}

async function submit() {
  if (busy.value || loadingLegal.value || legalUnavailable.value) return
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    if (step.value === 'email') await issueChallenge()
    else if (step.value === 'code') await verifyChallenge()
    else if (step.value === 'confirm') await confirmRegistration()
  } catch (failure) {
    if (failure.code === 'PROOF_EXPIRED') {
      restart()
      error.value = '验证已过期，请重新获取验证码。'
    } else if (failure.status === 429) {
      error.value = '操作过于频繁，请稍后重试。'
    } else if (step.value === 'code') {
      error.value = '暂无法验证邮箱，请检查验证码后重试。'
    } else if (step.value === 'confirm' && failure.status === 422) {
      error.value = '无法使用此密码，请输入另一组密码。'
    } else {
      error.value = '暂时无法完成此操作，请稍后重试。'
    }
  } finally {
    busy.value = false
  }
}

onMounted(readLegalDocuments)
</script>

<template>
  <main class="screen">
    <section class="panel" aria-labelledby="heading">
      <p class="wordmark">研时</p>
      <h1 id="heading">{{ step === 'done' ? '账号已创建' : '创建账号' }}</h1>
      <template v-if="step === 'done'">
        <p role="status">注册成功。请单独登录以使用账号。</p>
        <a class="secondary" href="/identity-a5/session/">前往登录</a>
      </template>
      <template v-else>
        <p v-if="loadingLegal" role="status">正在读取协议…</p>
        <div v-else-if="legalUnavailable">
          <p role="alert">暂时无法读取完整协议。</p>
          <button class="secondary" type="button" @click="readLegalDocuments">重新读取协议</button>
        </div>
        <form v-else @submit.prevent="submit">
          <fieldset v-if="step === 'email'" :disabled="busy">
            <label for="email">邮箱</label>
            <input id="email" v-model="email" type="email" autocomplete="email" required>
            <button class="primary" type="submit">
              {{ deliveryStatusTarget === issueTarget ? '查询投递状态' : '获取验证码' }}
            </button>
          </fieldset>
          <fieldset v-else-if="step === 'code'" :disabled="busy">
            <label for="code">邮箱验证码</label>
            <input id="code" v-model="proof" inputmode="numeric" autocomplete="one-time-code"
              pattern="[0-9]{6}" maxlength="6" required>
            <button class="primary" type="submit">验证邮箱</button>
            <button class="secondary" type="button" @click="restart">更换邮箱或重新获取验证码</button>
          </fieldset>
          <fieldset v-if="documents.length" class="legal" :disabled="busy || retryingConfirmation">
            <legend>适用协议</legend>
            <ul>
              <li v-for="document in documents" :key="document.id">
                <div class="document">
                  <a :href="document.content_ref" target="_blank" rel="noopener noreferrer">
                    {{ titles[document.document_key] ?? document.document_key }}
                  </a>
                  <span>版本 {{ document.version }}</span>
                </div>
                <label v-if="step === 'confirm'" class="consent">
                  <input v-model="accepted" type="checkbox" :value="document.id">
                  我同意{{ titles[document.document_key] ?? document.document_key }}
                </label>
              </li>
            </ul>
          </fieldset>
          <template v-if="step === 'confirm'">
            <fieldset v-if="!retryingConfirmation" :disabled="busy">
              <label for="password">设置密码</label>
              <input id="password" v-model="password" type="password" autocomplete="new-password" required>
              <button class="primary" type="submit" :disabled="!allAccepted">创建账号</button>
            </fieldset>
            <button v-else class="primary" type="submit" :disabled="busy">重试确认</button>
            <button class="secondary" type="button" :disabled="busy" @click="restart">重新开始</button>
          </template>
        </form>
        <p v-if="error" class="feedback error" role="alert">{{ error }}</p>
        <p v-if="notice" class="feedback" role="status">{{ notice }}</p>
      </template>
    </section>
  </main>
</template>

<style>
:root { font-family: "Noto Sans SC", system-ui, sans-serif; color: #172d28; background: #edf3ef; }
body { margin: 0; }
.screen { min-height: 100vh; box-sizing: border-box; display: grid; place-items: center; padding: 24px; }
.panel { width: min(100%, 26rem); box-sizing: border-box; background: #fff; border: 1px solid #cfded4; border-radius: 22px; padding: clamp(24px, 5vw, 44px); box-shadow: 0 18px 50px #1a4b3120; }
.wordmark { margin: 0 0 20px; font-weight: 750; color: #286649; }
h1 { margin: 0 0 24px; font-size: clamp(1.8rem, 5vw, 2.3rem); }
fieldset { margin: 0; padding: 0; border: 0; min-width: 0; }
legend, label { font-weight: 650; }
input:not([type="checkbox"]) { width: 100%; box-sizing: border-box; display: block; margin: 8px 0 16px; padding: 11px 12px; color: inherit; border: 1px solid #869f91; border-radius: 9px; }
button, input { font: inherit; }
button { cursor: pointer; }
button:disabled { cursor: default; opacity: .55; }
.primary { width: 100%; min-height: 44px; color: white; background: #225b42; border: 0; border-radius: 9px; font-weight: 700; }
.secondary { margin-top: 12px; padding: 6px 0; color: #21563e; background: none; border: 0; text-align: left; text-decoration: underline; }
.legal { margin-top: 24px; }
.legal ul { list-style: none; padding: 0; margin: 6px 0 0; }
.legal li { padding: 10px 0; border-top: 1px solid #dce6df; }
.document { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px; }
.document a { color: #174f37; }
.document span, .consent { font-size: .89rem; }
.consent { display: flex; align-items: center; gap: 8px; margin-top: 8px; font-weight: 500; }
.consent input { width: 18px; height: 18px; accent-color: #225b42; }
.feedback { margin: 14px 0 0; line-height: 1.5; }
.error { color: #99252a; }
:focus-visible { outline: 3px solid #287457; outline-offset: 3px; }
</style>
