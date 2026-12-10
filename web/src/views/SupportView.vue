<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, ChevronRight, LifeBuoy, Send, Star } from 'lucide-vue-next'
import { supportApi } from '../api'
import BlobImage from '../components/BlobImage.vue'
import ProofAttachmentUploader from '../components/ProofAttachmentUploader.vue'
import OperationContacts from '../components/OperationContacts.vue'
import { useToast } from '../composables/useToast'

const route = useRoute()
const router = useRouter()
const { toast } = useToast()

const loading = ref(true)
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
  loading.value = true
  try {
    if (ticketNo.value) {
      ticket.value = await supportApi.get(ticketNo.value)
    } else {
      tickets.value = await supportApi.list()
    }
  } catch (e) {
    toast(e.message)
  } finally {
    loading.value = false
  }
}

async function submit() {
  if (!form.value.subject.trim() || form.value.description.trim().length < 4) {
    toast('请填写标题和至少 4 个字的描述')
    return
  }
  busy.value = true
  try {
    const created = await supportApi.create({
      ...form.value,
      attachment_keys: attachmentKeys.value,
    })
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
  try {
    ticket.value = await supportApi.rate(ticket.value.ticket_no, rating.value, ratingComment.value)
    ratingComment.value = ''
    toast('评价已提交，感谢反馈')
  } catch (e) {
    toast(e.message)
  } finally {
    ratingBusy.value = false
  }
}

async function sendReply() {
  const body = reply.value.trim()
  if (!body || busy.value) return
  busy.value = true
  try {
    ticket.value = await supportApi.reply(ticket.value.ticket_no, body, replyKeys.value)
    reply.value = ''
    replyKeys.value = []
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}

function fmtDate(value) {
  return value ? new Date(value).toLocaleString() : ''
}

onMounted(load)
watch(() => route.params.ticketNo, load)
</script>

<template>
  <div class="ub-page ub-page--narrow c-shell">
    <div class="ub-page-head c-nav">
      <button class="ub-icon-btn" @click="router.push('/me')"><ArrowLeft :size="20" /></button>
      <div class="c-nav-title">{{ ticketNo ? '工单详情' : '联系客服' }}</div>
    </div>

    <div class="c-body ub-arrive">
      <OperationContacts placement="support" title="官方客服" compact />
      <router-link class="ub-card ub-card--interactive help-entry" to="/help">
        <div>
          <strong>先查帮助中心</strong><span>购买、会员、Token、AI 常见问题，可能不用等客服</span>
        </div>
        <ChevronRight :size="18" />
      </router-link>
      <div v-if="loading" class="ub-empty">读取工单中…</div>

      <template v-else-if="ticket">
        <div class="ub-card">
          <div class="head">
            <div>
              <div class="title">{{ ticket.subject }}</div>
              <div class="c-sub">{{ ticket.ticket_no }} · {{ CATEGORY[ticket.category] }}</div>
            </div>
            <span class="ub-tag ub-tag--blue">{{ STATUS[ticket.status] || ticket.status }}</span>
          </div>
          <p class="desc">{{ ticket.description }}</p>
          <div v-if="ticket.attachments?.length" class="attachments">
            <BlobImage
              v-for="item in ticket.attachments"
              :key="item.key"
              :src="item.key"
              class="attachment-thumb"
              alt="工单附件"
            />
          </div>
          <div class="meta">提交于 {{ fmtDate(ticket.created_at) }}</div>
        </div>

        <div class="ub-card">
          <div class="ub-section-title section">处理记录</div>
          <div v-if="!ticket.messages.length" class="ub-empty small">客服尚未回复</div>
          <div v-for="m in ticket.messages" :key="m.id" class="message">
            <div class="message-head">
              <span>{{ m.author_id === ticket.assignee_id ? '客服' : '双方' }}</span>
              <span>{{ fmtDate(m.created_at) }}</span>
            </div>
            <div class="message-body">{{ m.body }}</div>
            <div v-if="m.attachments?.length" class="message-attachments">
              <BlobImage
                v-for="item in m.attachments"
                :key="item.key"
                :src="item.key"
                class="message-attachment"
                alt="工单回复附件"
              />
            </div>
          </div>
          <div v-if="ticket.status !== 'resolved' && ticket.status !== 'closed'" class="reply">
            <textarea
              v-model="reply"
              class="ub-textarea"
              maxlength="2000"
              placeholder="补充问题或回复客服"
            />
            <ProofAttachmentUploader v-model="replyKeys" :disabled="busy" label="添加回复图片" />
            <button
              class="ub-btn ub-btn--primary-grad ub-btn--block"
              :disabled="busy"
              @click="sendReply"
            >
              <Send :size="16" />发送
            </button>
          </div>
          <p v-else class="hint">工单已结束；如仍有问题，请重新提交新工单。</p>
        </div>

        <div v-if="ticket.status === 'resolved' || ticket.status === 'closed'" class="ub-card">
          <div class="ub-section-title section"><Star :size="18" />服务评价</div>
          <div v-if="ticket.rating" class="rating-done">
            <div class="rating-stars" aria-label="已提交评分">
              <Star
                v-for="n in 5"
                :key="n"
                :size="22"
                :fill="n <= ticket.rating ? 'var(--ub-warning)' : 'none'"
                :color="n <= ticket.rating ? 'var(--ub-warning)' : 'var(--ub-faint)'"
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
                  :fill="n <= rating ? 'var(--ub-warning)' : 'none'"
                  :color="n <= rating ? 'var(--ub-warning)' : 'var(--ub-faint)'"
                />
              </button>
              <strong v-if="rating">{{ rating }}.0</strong>
            </div>
            <textarea
              v-model="ratingComment"
              class="ub-textarea"
              maxlength="500"
              placeholder="补充评价（选填，最多 500 字）"
            />
            <button
              class="ub-btn ub-btn--primary-grad ub-btn--block"
              :disabled="!rating || ratingBusy"
              @click="submitRating"
            >
              提交评价
            </button>
          </div>
        </div>
      </template>

      <template v-else>
        <div class="ub-card">
          <div class="ub-section-title section"><LifeBuoy :size="18" />提交新工单</div>
          <select v-model="form.category" class="ub-select">
            <option value="account">账号问题</option>
            <option value="learning">学习数据</option>
            <option value="ai">AI 问题</option>
            <option value="payment">支付/订单</option>
            <option value="membership">会员权益</option>
            <option value="other">其他</option>
          </select>
          <input v-model="form.subject" class="ub-input" maxlength="120" placeholder="问题标题" />
          <textarea
            v-model="form.description"
            class="ub-textarea"
            maxlength="2000"
            placeholder="请描述发生了什么、何时出现、你期望的处理结果"
          />
          <ProofAttachmentUploader
            v-model="attachmentKeys"
            :disabled="busy"
            label="添加截图（最多 9 张）"
          />
          <button
            class="ub-btn ub-btn--primary-grad ub-btn--block"
            :disabled="busy"
            @click="submit"
          >
            提交工单
          </button>
        </div>

        <div class="ub-card">
          <div class="ub-section-title section">我的工单</div>
          <div v-if="!tickets.length" class="ub-empty small">还没有工单</div>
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
              <div class="c-sub">{{ item.ticket_no }} · {{ fmtDate(item.created_at) }}</div>
            </div>
            <div class="ticket-right">
              <span class="ub-tag ub-tag--blue">{{ STATUS[item.status] || item.status }}</span>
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
  padding: 16px;
  border-radius: 16px;
  text-decoration: none;
}
.help-entry div {
  display: grid;
  gap: 3px;
}
.help-entry strong {
  font-size: 14px;
  color: var(--ub-link);
}
.help-entry span {
  font-size: 12px;
  color: var(--ub-sub);
}

.c-body {
  display: grid;
  gap: 14px;
}

.head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
}
.title {
  font-weight: 750;
}
.c-sub {
  margin-top: 4px;
  font-size: 12px;
  color: var(--ub-faint);
}
.desc {
  margin: 12px 0 0;
  line-height: 1.75;
  font-size: 14px;
}
.meta {
  margin-top: 10px;
  font-size: 12px;
  color: var(--ub-faint);
}

.section {
  display: flex;
  align-items: center;
  gap: 7px;
  font-weight: 800;
  margin-bottom: 10px;
}
.ub-select,
.ub-input,
.ub- .c-body .ub-btn--primary-grad {
  margin-top: 12px;
}
button:disabled {
  opacity: 0.55;
}
.message {
  border-top: 1px solid var(--ub-hairline);
  padding: 12px 0;
}
.message-head {
  display: flex;
  justify-content: space-between;
  font-size: 11px;
  color: var(--ub-faint);
}
.message-body {
  margin-top: 6px;
  font-size: 14px;
  line-height: 1.7;
  white-space: pre-wrap;
}
.reply {
  border-top: 1px solid var(--ub-hairline);
  padding-top: 6px;
}
.hint {
  font-size: 12px;
  color: var(--ub-faint);
}
.ticket-row {
  width: 100%;
  border: none;
  border-top: 1px solid var(--ub-hairline);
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

.ub-empty.small {
  padding: 20px;
  font-size: 13px;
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
  border: 1px solid var(--ub-hairline);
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
  border: 1px solid var(--ub-hairline);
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
  color: var(--ub-warning);
}
.rating-picker button {
  border: none;
  background: transparent;
  padding: 0;
  cursor: pointer;
}

/* Unbound C 组：页面骨架（规范 §7） */
.c-shell {
  padding-bottom: calc(var(--tabbar-h) + 42px + env(safe-area-inset-bottom));
}
.c-nav {
  justify-content: flex-start;
}
.c-nav-title {
  font-size: clamp(20px, 2.6vw, 26px);
  font-weight: 650;
  letter-spacing: -0.02em;
  line-height: 1.25;
  color: var(--ub-ink);
}
.c-nav .c-nav-sub {
  margin-top: 2px;
  font-size: var(--ub-text-sm);
}
.c-shell :is(button, a, input, select, textarea, [tabindex]):focus-visible {
  outline: 2px solid var(--ub-focus);
  outline-offset: 3px;
}
@media (prefers-reduced-motion: reduce) {
  .c-shell :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}
.c-shell .c-nav,
.c-shell .c-body {
  width: 100%;
  max-width: 860px;
  margin-inline: auto;
}

.help-entry strong {
  font-size: 15px;
  font-weight: 650;
  color: var(--ub-ink);
}
.help-entry span {
  color: var(--ub-sub);
  font-size: 13px;
}
.help-entry > svg {
  color: var(--ub-faint);
  flex-shrink: 0;
}
.title {
  font-size: 16px;
  font-weight: 650;
  color: var(--ub-ink);
}
.c-sub {
  color: var(--ub-faint);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}
.desc {
  color: var(--ub-ink);
  font-size: 15px;
}
.meta {
  color: var(--ub-faint);
}
.section {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}
.message {
  border: 1px solid var(--ub-hairline);
  border-radius: 16px;
  padding: 14px;
  background: var(--ub-canvas);
  margin-top: 10px;
}
.message-head {
  color: var(--ub-faint);
  font-size: 12px;
}
.message-body {
  color: var(--ub-ink);
  font-size: 15px;
}
.reply {
  border-top-color: var(--ub-hairline);
  margin-top: 12px;
  padding-top: 12px;
}
.hint {
  color: var(--ub-faint);
  font-size: 13px;
}
.ticket-row {
  min-height: 60px;
  padding: 12px;
  border-top-color: var(--ub-hairline);
  border-radius: 12px;
  font: inherit;
  color: var(--ub-ink);
}
@media (hover: hover) and (pointer: fine) {
  .ticket-row:hover {
    background: var(--ub-blue-soft);
  }
}
.attachment-thumb,
.message-attachment {
  border-color: var(--ub-hairline);
  border-radius: 12px;
}
.rating-stars strong,
.rating-picker strong {
  color: var(--ub-warning);
  font-variant-numeric: tabular-nums;
}
.rating-picker button {
  width: 44px;
  height: 44px;
  display: grid;
  place-items: center;
  border-radius: 12px;
}
.rating-picker button:hover {
  background: var(--ub-warning-soft);
}
</style>
