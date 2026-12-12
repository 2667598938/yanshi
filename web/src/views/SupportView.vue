<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, ChevronRight, LifeBuoy, Send, Star } from 'lucide-vue-next'
import { supportApi } from '../api'
import BlobImage from '../components/BlobImage.vue'
import ProofAttachmentUploader from '../components/ProofAttachmentUploader.vue'
import OperationContacts from '../components/OperationContacts.vue'
import { useToast } from '../composables/useToast'

// Intent is scoped to this mounted draft; no support text is written to browser storage.
let draftIntent = null
const route = useRoute()
const router = useRouter()
const { toast } = useToast()

const loading = ref(true)
const readFailed = ref(false)
const replyBusy = ref(false)
let generation = 0
onBeforeUnmount(() => {
  generation++
})
const tickets = ref([])
const ticket = ref(null)
const busy = ref(false)
const form = ref({ category: 'other', subject: '', description: '' })
const attachmentKeys = ref([])
const reply = ref('')
const replyKeys = ref([])
const rating = ref(0)
const ratingComment = ref('')
const ratingBusy = ref(false)

const ticketNo = computed(() => route.params.ticketNo || '')
const STATUS = {
  open: '待处理',
  processing: '处理中',
  waiting_user: '等待补充',
  resolved: '已解决',
  closed: '已关闭',
}
const CATEGORY = {
  account: '账号',
  learning: '学习',
  ai: 'AI',
  payment: '支付',
  membership: '会员',
  other: '其他',
}

async function load() {
  const stamp = ++generation,
    no = ticketNo.value
  const active = () => generation === stamp && ticketNo.value === no
  ticket.value = null
  tickets.value = []
  readFailed.value = false
  loading.value = true
  try {
    if (no) {
      const result = await supportApi.get(no)
      if (!active()) return
      if (result?.ticket_no !== no) throw new Error('工单详情不匹配')
      ticket.value = result
    } else {
      const result = await supportApi.list()
      if (active()) tickets.value = result
    }
  } catch {
    if (active()) readFailed.value = true
  } finally {
    if (active()) loading.value = false
  }
}

async function submit() {
  if (!form.value.subject.trim() || form.value.description.trim().length < 4) {
    toast('请填写标题和至少 4 个字的描述')
    return
  }
  if (busy.value) return
  const body = { ...form.value, attachment_keys: [...attachmentKeys.value] }
  const fingerprint = JSON.stringify(body)
  if (!draftIntent || draftIntent.fingerprint !== fingerprint) {
    draftIntent = { fingerprint, id: crypto.randomUUID() }
  }
  busy.value = true
  try {
    const created = await supportApi.create({
      ...body,
      client_intent: draftIntent.id,
    })
    draftIntent = null
    form.value = { category: 'other', subject: '', description: '' }
    attachmentKeys.value = []
    toast(`工单已提交：${created.ticket_no}`)
    router.push(`/support/${created.ticket_no}`)
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}

async function submitRating() {
  if (!rating.value || ratingBusy.value) return
  ratingBusy.value = true
  const no = ticketNo.value,
    stamp = generation
  const active = () =>
    no === ticketNo.value && stamp === generation && no === ticket.value?.ticket_no
  try {
    if (!active()) return
    const result = await supportApi.rate(no, rating.value, ratingComment.value)
    if (!active()) return
    if (result?.ticket_no !== no) throw new Error('工单详情不匹配，请重新读取')
    ticket.value = result
    ratingComment.value = ''
    toast('评价已提交，感谢反馈')
  } catch (e) {
    if (active()) toast(e.message)
  } finally {
    if (stamp === generation) ratingBusy.value = false
  }
}

async function sendReply() {
  const body = reply.value.trim()
  if (!body || replyBusy.value) return
  replyBusy.value = true
  const no = ticketNo.value,
    stamp = generation
  const active = () =>
    no === ticketNo.value && stamp === generation && no === ticket.value?.ticket_no
  try {
    if (!active()) return
    const result = await supportApi.reply(no, body, replyKeys.value)
    if (!active()) return
    if (result?.ticket_no !== no) throw new Error('工单详情不匹配，请重新读取')
    ticket.value = result
    reply.value = ''
    replyKeys.value = []
  } catch (e) {
    if (active()) toast(e.message)
  } finally {
    if (stamp === generation) replyBusy.value = false
  }
}

function fmtDate(value) {
  return value ? new Date(value).toLocaleString() : ''
}

watch(
  ticketNo,
  () => {
    reply.value = ''
    replyKeys.value = []
    rating.value = 0
    ratingComment.value = ''
    ratingBusy.value = false
    replyBusy.value = false
    load()
  },
  { immediate: true, flush: 'sync' },
)
</script>

<template>
  <div class="ub-r2">
    <div class="nav">
      <button class="back" @click="router.push('/me')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">{{ ticketNo ? '工单详情' : '联系客服' }}</div>
    </div>

    <div class="page">
      <OperationContacts placement="support" title="官方客服" compact />
      <router-link class="help-entry" to="/help">
        <div>
          <strong>先查帮助中心</strong><span>购买、会员、Token、AI 常见问题，可能不用等客服</span>
        </div>
        <ChevronRight :size="18" />
      </router-link>
      <div v-if="loading" class="empty">读取工单中…</div>

      <div v-else-if="readFailed" class="empty" role="alert">
        {{ '工单读取失败。' }}<button @click="load">重试</button>
      </div>
      <template v-else-if="ticket">
        <div class="card">
          <div class="head">
            <div>
              <div class="title">{{ ticket.subject }}</div>
              <div class="sub">{{ ticket.ticket_no }} · {{ CATEGORY[ticket.category] }}</div>
            </div>
            <span class="badge">{{ STATUS[ticket.status] || ticket.status }}</span>
          </div>
          <p class="desc">{{ ticket.description }}</p>
          <div v-if="ticket.attachments?.length" class="attachments">
            <BlobImage
              proof
              v-for="item in ticket.attachments"
              :key="item.key"
              :src="item.key"
              class="attachment-thumb"
              alt="工单附件"
            />
          </div>
          <div class="meta">提交于 {{ fmtDate(ticket.created_at) }}</div>
        </div>

        <div class="card">
          <div class="section">处理记录</div>
          <div v-if="!ticket.messages.length" class="empty small">客服尚未回复</div>
          <div v-for="m in ticket.messages" :key="m.id" class="message">
            <div class="message-head">
              <span>{{ m.author_id === ticket.assignee_id ? '客服' : '双方' }}</span>
              <span>{{ fmtDate(m.created_at) }}</span>
            </div>
            <div class="message-body">{{ m.body }}</div>
            <div v-if="m.attachments?.length" class="message-attachments">
              <BlobImage
                proof
                v-for="item in m.attachments"
                :key="item.key"
                :src="item.key"
                class="message-attachment"
                alt="工单回复附件"
              />
            </div>
          </div>
          <div v-if="ticket.status !== 'resolved' && ticket.status !== 'closed'" class="reply">
            <textarea v-model="reply" maxlength="2000" placeholder="补充问题或回复客服" />
            <ProofAttachmentUploader
              v-model="replyKeys"
              :disabled="replyBusy"
              label="添加回复图片"
            />
            <button class="primary" :disabled="replyBusy" @click="sendReply">
              <Send :size="16" />发送
            </button>
          </div>
          <p v-else class="hint">工单已结束；如仍有问题，请重新提交新工单。</p>
        </div>

        <div v-if="ticket.status === 'resolved' || ticket.status === 'closed'" class="card">
          <div class="section"><Star :size="18" />服务评价</div>
          <div v-if="ticket.rating" class="rating-done">
            <div class="rating-stars" aria-label="已提交评分">
              <Star
                v-for="n in 5"
                :key="n"
                :size="22"
                :fill="n <= ticket.rating ? '#f59e0b' : 'none'"
                :color="n <= ticket.rating ? '#f59e0b' : 'var(--faint)'"
              />
              <strong>{{ ticket.rating }}.0</strong>
            </div>
            <p>{{ ticket.rating_comment || '未填写补充评价' }}</p>
            <div class="meta">评价于 {{ fmtDate(ticket.rated_at) }}</div>
          </div>
          <div v-else class="rating-form">
            <p class="hint">工单已结束，欢迎评价这次服务。</p>
            <div class="rating-picker" aria-label="选择评分">
              <button
                v-for="n in 5"
                :key="n"
                type="button"
                :aria-label="`${n} 分`"
                @click="rating = n"
              >
                <Star
                  :size="28"
                  :fill="n <= rating ? '#f59e0b' : 'none'"
                  :color="n <= rating ? '#f59e0b' : 'var(--faint)'"
                />
              </button>
              <strong v-if="rating">{{ rating }}.0</strong>
            </div>
            <textarea
              v-model="ratingComment"
              maxlength="500"
              placeholder="补充评价（选填，最多 500 字）"
            />
            <button class="primary" :disabled="!rating || ratingBusy" @click="submitRating">
              提交评价
            </button>
          </div>
        </div>
      </template>

      <template v-else>
        <div class="card">
          <div class="section"><LifeBuoy :size="18" />提交新工单</div>
          <select v-model="form.category">
            <option value="account">账号问题</option>
            <option value="learning">学习数据</option>
            <option value="ai">AI 问题</option>
            <option value="payment">支付/订单</option>
            <option value="membership">会员权益</option>
            <option value="other">其他</option>
          </select>
          <input v-model="form.subject" maxlength="120" placeholder="问题标题" />
          <textarea
            v-model="form.description"
            maxlength="2000"
            placeholder="请描述发生了什么、何时出现、你期望的处理结果"
          />
          <ProofAttachmentUploader
            v-model="attachmentKeys"
            :disabled="busy"
            label="添加截图（最多 9 张）"
          />
          <button class="primary" :disabled="busy" @click="submit">提交工单</button>
        </div>

        <div class="card">
          <div class="section">我的工单</div>
          <div v-if="!tickets.length" class="empty small">还没有工单</div>
          <button
            v-for="item in tickets"
            :key="item.ticket_no"
            class="ticket-row"
            role="button"
            tabindex="0"
            :aria-label="`查看工单：${item.subject}`"
            @keydown.enter.self.prevent="router.push(`/support/${item.ticket_no}`)"
            @keydown.space.self.prevent="router.push(`/support/${item.ticket_no}`)"
            @click="router.push(`/support/${item.ticket_no}`)"
          >
            <div>
              <div class="title">{{ item.subject }}</div>
              <div class="sub">{{ item.ticket_no }} · {{ fmtDate(item.created_at) }}</div>
            </div>
            <div class="ticket-right">
              <span class="badge">{{ STATUS[item.status] || item.status }}</span>
              <ChevronRight :size="16" />
            </div>
          </button>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.help-entry {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: 12px 0;
  padding: 13px 14px;
  border: 1px solid rgba(47, 107, 79, 0.22);
  border-radius: 12px;
  background: rgba(47, 107, 79, 0.06);
  color: inherit;
  text-decoration: none;
}
.help-entry div {
  display: grid;
  gap: 3px;
}
.help-entry strong {
  font-size: 14px;
  color: #2f6b4f;
}
.help-entry span {
  font-size: 12px;
  color: var(--muted, #6b7280);
}
.nav {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 14px 16px 6px;
}
.back {
  border: none;
  background: #fff;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--sub);
  cursor: pointer;
  box-shadow: var(--shadow-soft);
}
.nav-title {
  font-size: 17px;
  font-weight: 800;
}
.page {
  padding: 10px 16px 36px;
  display: grid;
  gap: 12px;
}
.card {
  background: #fff;
  border-radius: 18px;
  padding: 16px;
  box-shadow: var(--shadow-soft);
}
.head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
}
.title {
  font-weight: 750;
}
.sub {
  margin-top: 4px;
  font-size: 12px;
  color: var(--faint);
}
.desc {
  margin: 12px 0 0;
  line-height: 1.75;
  font-size: 14px;
}
.meta {
  margin-top: 10px;
  font-size: 12px;
  color: var(--faint);
}
.badge {
  align-self: flex-start;
  font-size: 11px;
  padding: 4px 8px;
  border-radius: 999px;
  background: #eef2ff;
  color: #4338ca;
  white-space: nowrap;
}
.section {
  display: flex;
  align-items: center;
  gap: 7px;
  font-weight: 800;
  margin-bottom: 10px;
}
select,
input,
textarea {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 11px;
  margin-top: 8px;
  font: inherit;
  background: #fff;
}
textarea {
  min-height: 92px;
  resize: vertical;
}
.primary {
  width: 100%;
  margin-top: 10px;
  border: none;
  border-radius: 12px;
  padding: 12px;
  font-weight: 800;
  color: #fff;
  background: #4f46e5;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  cursor: pointer;
}
button:disabled {
  opacity: 0.55;
}
.message {
  border-top: 1px solid var(--line);
  padding: 12px 0;
}
.message-head {
  display: flex;
  justify-content: space-between;
  font-size: 11px;
  color: var(--faint);
}
.message-body {
  margin-top: 6px;
  font-size: 14px;
  line-height: 1.7;
  white-space: pre-wrap;
}
.reply {
  border-top: 1px solid var(--line);
  padding-top: 6px;
}
.hint {
  font-size: 12px;
  color: var(--faint);
}
.ticket-row {
  width: 100%;
  border: none;
  border-top: 1px solid var(--line);
  background: transparent;
  display: flex;
  justify-content: space-between;
  align-items: center;
  text-align: left;
  padding: 12px 0;
  cursor: pointer;
}
.ticket-row:first-of-type {
  border-top: none;
}
.ticket-right {
  display: flex;
  align-items: center;
  gap: 6px;
}
.empty {
  padding: 56px 12px;
  text-align: center;
  color: var(--faint);
}
.empty.small {
  padding: 14px;
  font-size: 12px;
}

.attachments {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.attachment-thumb {
  width: 78px;
  height: 78px;
  object-fit: cover;
  border-radius: 10px;
  border: 1px solid var(--line);
}
.message-attachments {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 8px;
}
.message-attachment {
  width: 72px;
  height: 72px;
  object-fit: cover;
  border-radius: 9px;
  border: 1px solid var(--line);
}

.rating-done,
.rating-form {
  display: grid;
  gap: 8px;
}
.rating-stars,
.rating-picker {
  display: flex;
  align-items: center;
  gap: 4px;
}
.rating-stars strong,
.rating-picker strong {
  margin-left: 6px;
  color: #b45309;
}
.rating-picker button {
  border: none;
  background: transparent;
  padding: 0;
  cursor: pointer;
}
</style>

<style scoped>
.ub-r2 {
  min-width: 0;
}
.ub-r2 :is(a, button, input, textarea, select, [tabindex]):focus-visible {
  outline: 2px solid var(--primary, #2866d2);
  outline-offset: 3px;
}
.ub-r2 .tnum {
  font-variant-numeric: tabular-nums;
}
@keyframes ub-local-in {
  from {
    opacity: 0.5;
    transform: translateY(4px);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
@media (prefers-reduced-motion: reduce) {
  .ub-r2 :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}
.ub-r2 .message {
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 13px;
}
.ub-r2 :is(.message-body, .desc) {
  line-height: 1.8;
  overflow-wrap: anywhere;
}
.ub-r2 .message-head {
  gap: 8px;
  flex-wrap: wrap;
}
.ub-r2 .ticket-row {
  cursor: pointer;
  border-radius: 10px;
  transition: background 0.2s;
}
.ub-r2 .ticket-right {
  flex-shrink: 0;
}
.ub-r2 :is(.reply, .rating-form) {
  border-radius: 12px;
}
.ub-r2 .primary {
  min-height: 42px;
}
.ub-r2 .message-attachments {
  gap: 8px;
  flex-wrap: wrap;
}
@media (hover: hover) {
  .ub-r2 .ticket-row:hover {
    background: #3478eb0d;
  }
}
</style>
