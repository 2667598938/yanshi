<script setup>
import { ref, nextTick, onBeforeUnmount } from 'vue'
import { ownerRequest } from '../../api/owner'
import OwnerWorkQueue from '../../components/OwnerWorkQueue.vue'
import OwnerReauthentication from '../../components/OwnerReauthentication.vue'
import OwnerCredentials from '../../components/OwnerCredentials.vue'
import OwnerEmailQueue from '../../components/OwnerEmailQueue.vue'
import OwnerInspirationQueue from '../../components/OwnerInspirationQueue.vue'
import OwnerAnnouncements from '../../components/OwnerAnnouncements.vue'
import OwnerMembers from '../../components/OwnerMembers.vue'

const workQueue = ref(null), navigation = ref(null), activePanel = ref('work')
const panels = [
  { key: 'work', label: '待办与回执' }, { key: 'inspirations', label: '励志审核' },
  { key: 'email', label: '邮件异常' }, { key: 'announcements', label: '公告运营' },
  { key: 'members', label: '学习账号' }, { key: 'security', label: '账号安全' },
]
async function navigate(target) {
  if (!panels.some(item => item.key === target.panel)) return
  activePanel.value = target.panel
  await nextTick()
  navigation.value?.parentElement?.querySelector('#' + (target.anchor || 'owner-panel-' + target.panel))?.focus()
}
function navigationKey(event, index) {
  let next
  if (event.key === 'ArrowRight') next = (index + 1) % panels.length
  else if (event.key === 'ArrowLeft') next = (index + panels.length - 1) % panels.length
  else if (event.key === 'Home') next = 0
  else if (event.key === 'End') next = panels.length - 1
  else return
  event.preventDefault(); activePanel.value = panels[next].key
  navigation.value?.querySelector('#owner-tab-' + panels[next].key)?.focus()
}
const username = ref(''), password = ref(''), code = ref('')
const step = ref('password'), principal = ref(null), sessions = ref(null)
const ownerDrafts = ref({})
let draftsOwnerId = null
const busy = ref(false), error = ref(''), receipt = ref('')
let token = '', generation = 0
const controller = new AbortController()
function clear(preserveDrafts = true) {
  if (!preserveDrafts) { ownerDrafts.value = {}; draftsOwnerId = null }
  generation += 1; activePanel.value = 'work'; token = ''; principal.value = null; sessions.value = null
  password.value = ''; code.value = ''; step.value = 'password'; busy.value = false
}
async function load(check = generation, page = 1) {
  const result = await ownerRequest('/sessions?page=' + page, { token, signal: controller.signal })
  if (check === generation) sessions.value = result
}
async function submit() {
  if (busy.value) return
  busy.value = true; error.value = ''; receipt.value = ''
  const check = generation, current = step.value
  const body = current === 'password' ? { username: username.value, password: password.value } : { code: code.value }
  password.value = ''; code.value = ''
  try {
    const result = await ownerRequest(current === 'password' ? '/login' : '/mfa', { body, signal: controller.signal })
    if (check !== generation) return
    if (current === 'password') {
      step.value = 'mfa'
    } else {
      if (typeof result.principal?.id !== 'string' || !result.principal.id) throw new Error('Owner 身份信息不完整，请重新登录')
      if (draftsOwnerId !== result.principal.id) ownerDrafts.value = {}
      draftsOwnerId = result.principal.id
      token = result.access_token; principal.value = result.principal; step.value = 'sessions'
      receipt.value = result.receipt_id
      await load(check)
    }
  } catch (e) {
    if (check !== generation) return
    if (e.status === 401 && principal.value) clear()
    if (current === 'mfa' && !principal.value) step.value = 'password'
    error.value = e.message
  } finally { if (check === generation) busy.value = false }
}
async function refresh(page = sessions.value?.page || 1) {
  if (busy.value) return
  busy.value = true; error.value = ''
  const check = generation
  try { await load(check, page) }
  catch (e) { if (check === generation) { if (e.status === 401) clear(); error.value = e.message } }
  finally { busy.value = false }
}
async function revoke(item) {
  if (busy.value) return
  busy.value = true; error.value = ''; receipt.value = ''
  const check = generation
  try {
    const result = await ownerRequest('/sessions/' + encodeURIComponent(item.id) + '/revoke', { token, body: {}, signal: controller.signal })
    if (check !== generation) return
    if (result.current) clear()
    receipt.value = '已退出所选会话，回执：' + result.receipt_id
    if (!result.current) await load(check)
  } catch (e) { if (check === generation) { if (e.status === 401) clear(); error.value = e.message } }
  finally { busy.value = false }
}
function securityEnded(result) { clear(); receipt.value = result.message + '，回执：' + result.receipt_id }
onBeforeUnmount(() => { clear(false); controller.abort() })
</script>

<template>
  <section class="page owner-security">
    <h1>Owner 工作台</h1>
    <p>使用独立的 Owner 账号和验证器登录。普通学习账号不能用于此入口。</p>
    <p role="note">此入口支持账号安全、学习账号管理、公告运营、功能审批、资料及励志审核、邮件异常处理，其他运营功能仍待迁移。离开页面或刷新后需重新验证；学习账号的登录不受影响。</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="receipt" role="status">{{ receipt }}</p>
    <form v-if="step !== 'sessions'" @submit.prevent="submit">
      <template v-if="step === 'password'">
        <label for="owner-username">Owner 账号</label>
        <input id="owner-username" v-model="username" required autocomplete="username" maxlength="80" :disabled="busy" />
        <label for="owner-password">密码</label>
        <input id="owner-password" v-model="password" type="password" required autocomplete="current-password" :disabled="busy" />
      </template>
      <template v-else>
        <label for="owner-code">验证器中的新验证码</label>
        <input id="owner-code" v-model="code" required inputmode="numeric" pattern="[0-9]{6}" maxlength="6" autocomplete="one-time-code" :disabled="busy" />
        <p>每次密码验证只允许提交一次验证码；失败或超时后请重新输入密码。</p>
      </template>
      <button class="btn btn-primary" type="submit" :disabled="busy">{{ busy ? '正在验证…' : step === 'password' ? '验证密码' : '完成二次验证' }}</button>
    </form>
    <template v-else>
      <p class="owner-identity">当前 Owner：{{ principal.username }} <button class="btn btn-outline" type="button" @click="navigate({panel:'security',anchor:'owner-sessions'})">管理与退出会话</button></p>
      <nav ref="navigation" class="owner-navigation" role="tablist" aria-label="Owner 工作分类">
        <button v-for="(panel,index) in panels" :id="'owner-tab-'+panel.key" :key="panel.key" type="button" role="tab"
          :aria-selected="activePanel===panel.key" :aria-controls="'owner-panel-'+panel.key" :tabindex="activePanel===panel.key?0:-1"
          @click="navigate({panel:panel.key})" @keydown="navigationKey($event,index)">{{panel.label}}</button>
      </nav>
      <OwnerReauthentication :token="token" @session-invalid="clear(); error = 'Owner 会话已失效，请重新登录'" />
      <section id="owner-panel-work" v-show="activePanel==='work'" role="tabpanel" aria-labelledby="owner-tab-work" tabindex="-1">
      <OwnerWorkQueue ref="workQueue" :token="token" :drafts="ownerDrafts" @navigate="navigate" @session-invalid="clear(); error = 'Owner 会话已失效，请重新登录'" />
      </section>
      <section id="owner-panel-inspirations" v-show="activePanel==='inspirations'" role="tabpanel" aria-labelledby="owner-tab-inspirations" tabindex="-1">
      <OwnerInspirationQueue :token="token" :drafts="ownerDrafts" @processed="workQueue?.refresh?.()" @session-invalid="clear(); error = 'Owner 会话已失效，请重新登录'" />
      </section>
      <section id="owner-panel-email" v-show="activePanel==='email'" role="tabpanel" aria-labelledby="owner-tab-email" tabindex="-1">
      <OwnerEmailQueue :token="token" @queued="workQueue?.refresh?.()" @session-invalid="clear(); error = 'Owner 会话已失效，请重新登录'" />
      </section>
      <section id="owner-panel-announcements" v-show="activePanel==='announcements'" role="tabpanel" aria-labelledby="owner-tab-announcements" tabindex="-1">
      <OwnerAnnouncements :token="token" :drafts="ownerDrafts" @processed="workQueue?.refresh?.()" @session-invalid="clear(); error = 'Owner 会话已失效，请重新登录'" />
      </section>
      <section id="owner-panel-members" v-show="activePanel==='members'" role="tabpanel" aria-labelledby="owner-tab-members" tabindex="-1">
      <OwnerMembers :token="token" :drafts="ownerDrafts" @processed="workQueue?.refresh?.()" @session-invalid="clear(); error = 'Owner 会话已失效，请重新登录'" />
      </section>
      <section id="owner-panel-security" v-show="activePanel==='security'" role="tabpanel" aria-labelledby="owner-tab-security" tabindex="-1">
      <OwnerCredentials :token="token" @sessions-ended="securityEnded" @session-invalid="clear(); error = 'Owner 会话已失效，请重新登录'" />
      <h2 id="owner-sessions" tabindex="-1">{{ principal.username }} 的登录会话</h2>
      <button class="btn btn-outline" type="button" :disabled="busy" @click="refresh()">刷新会话</button>
      <p v-if="!sessions">会话列表尚未读取成功，请重试。</p>
      <ul v-else>
        <li v-for="item in sessions.items" :key="item.id">
          <strong>{{ item.current ? '当前会话' : '其他会话' }}</strong>
          <span>{{ item.device_label || '未提供设备信息' }}</span>
          <span>到期：{{ item.expires_at }}</span>
          <button class="btn btn-outline" type="button" :disabled="busy" @click="revoke(item)">退出{{ item.current ? '当前' : '此' }}会话</button>
        </li>
      </ul>
      <div v-if="sessions">
        <button v-if="sessions.page > 1" class="btn btn-outline" :disabled="busy" @click="refresh(sessions.page - 1)">上一页</button>
        <button v-if="sessions.has_more" class="btn btn-outline" :disabled="busy" @click="refresh(sessions.page + 1)">下一页</button>
      </div>
      <p>退出其他会话需要最近五分钟内完成二次验证；超过时间可在本页重新验证。</p>
      </section>
    </template>
    <a href="/login">返回学习账号登录</a>
  </section>
</template>

<style scoped>
.owner-security{max-width:960px;margin:auto;padding:28px 20px;overflow-wrap:anywhere}
.owner-navigation{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:16px 0}.owner-navigation button{font:inherit;border:1px solid #b8b8ce;border-radius:10px;background:var(--bg-card,#fff);color:inherit;padding:10px 8px;margin:0;min-width:0}.owner-navigation [aria-selected=true]{background:#5140de;color:white;border-color:#5140de}.owner-navigation button:focus-visible,[role=tabpanel]:focus-visible{outline:3px solid #8476f2;outline-offset:3px}[role=tabpanel]{scroll-margin-top:16px}.owner-identity{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
form{display:grid;gap:12px;margin:24px 0}input{min-width:0;width:100%;box-sizing:border-box;padding:12px;border:1px solid #b8b8ce;border-radius:10px;font:inherit}
button{margin:8px 0;white-space:normal}p{line-height:1.7}ul{list-style:none;padding:0}li{display:grid;gap:8px;padding:18px 0;border-bottom:1px solid #ccc}li span{font-size:.9rem}[role=alert]{color:#a12030}[role=status]{color:#256044}a{display:inline-block;margin-top:20px}
</style>
