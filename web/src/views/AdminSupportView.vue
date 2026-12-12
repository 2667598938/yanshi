<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, BarChart3, Clock, LifeBuoy, Send, Star } from 'lucide-vue-next'
import { adminSupportApi } from '../api'
import BlobImage from '../components/BlobImage.vue'
import ProofAttachmentUploader from '../components/ProofAttachmentUploader.vue'
import { useToast } from '../composables/useToast'

const router = useRouter()
const route = useRoute()
const { toast } = useToast()
const loading = ref(true)
const tickets = ref([])
const ticket = ref(null)
const filter = computed({
  get: () => {
    const status = route.query.status
    return typeof status === 'string' && (status === 'unfinished' || Object.hasOwn(STATUS, status))
      ? status
      : ''
  },
  set: (status) => router.replace({ query: { ...route.query, status: status || undefined } }),
})
const assignee = ref('')
const agents = ref([])
const reply = ref('')
const replyKeys = ref([])
const internal = ref(false)
const busy = ref(false)
const reportOpen = ref(false)
const report = ref(null)
const reportDays = ref(30)
const reportLoading = ref(false)
const followNote = ref('')
const shift = ref(null)
const shiftBusy = ref(false)

const STATUS = {
  open: '待处理',
  processing: '处理中',
  waiting_user: '等待用户',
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
const statusOptions = computed(() => Object.entries(STATUS))
const ASSIGN_SOURCE = { auto: '自动派单', reply: '回复认领', manual: '人工分配' }

let listRequest = 0
async function load() {
  const request = ++listRequest
  loading.value = true
  try {
    const result = await adminSupportApi.list(filter.value, assignee.value)
    if (request === listRequest) tickets.value = result
  } catch (e) {
    if (request === listRequest) {
      tickets.value = []
      toast(e.message)
    }
  } finally {
    if (request === listRequest) loading.value = false
  }
}

// Drafts live only in this mounted administrator view, keyed by ticket.
const drafts = new Map()
let detailVersion = 0
onBeforeUnmount(() => {
  detailVersion++
  drafts.clear()
})
function leave() {
  detailVersion++
  if (ticket.value)
    drafts.set(ticket.value.ticket_no, {
      reply: reply.value,
      keys: [...replyKeys.value],
      internal: internal.value,
      follow: followNote.value,
    })
  ticket.value = null
}
async function open(item) {
  const version = ++detailVersion,
    no = item.ticket_no
  try {
    const result = await adminSupportApi.get(no)
    if (version !== detailVersion) return
    if (result?.ticket_no !== no) throw new Error('工单详情不匹配')
    const saved = drafts.get(no)
    reply.value = saved?.reply || ''
    replyKeys.value = [...(saved?.keys || [])]
    internal.value = saved?.internal || false
    followNote.value = saved?.follow || ''
    ticket.value = result
  } catch (e) {
    if (version === detailVersion) toast(e.message)
  }
}
function target() {
  const no = ticket.value?.ticket_no,
    version = detailVersion
  return { no, active: () => no && ticket.value?.ticket_no === no && version === detailVersion }
}
async function send() {
  const body = reply.value.trim(),
    ctx = target(),
    privateNote = internal.value
  if (!ctx.no || !body || busy.value) return
  busy.value = true
  try {
    const result = await adminSupportApi.reply(ctx.no, body, privateNote, [...replyKeys.value])
    if (!ctx.active()) return
    if (result?.ticket_no !== ctx.no) throw new Error('工单详情不匹配')
    ticket.value = result
    reply.value = ''
    replyKeys.value = []
    toast(privateNote ? '内部备注已保存' : '回复已发送')
    await load()
  } catch (e) {
    if (ctx.active()) toast(e.message)
  } finally {
    busy.value = false
  }
}
async function update(field, value) {
  const ctx = target()
  if (!ctx.no) return
  try {
    const result = await adminSupportApi.update(ctx.no, { [field]: value })
    if (!ctx.active()) return
    if (result?.ticket_no !== ctx.no) throw new Error('工单详情不匹配')
    ticket.value = result
    await load()
  } catch (e) {
    if (ctx.active()) toast(e.message)
  }
}

async function loadReport() {
  reportLoading.value = true
  try {
    report.value = await adminSupportApi.report(reportDays.value)
    reportOpen.value = true
  } catch (e) {
    toast(e.message)
  } finally {
    reportLoading.value = false
  }
}
async function finishFollowUp() {
  const ctx = target()
  if (!ticket.value || busy.value) return
  busy.value = true
  try {
    const result = await adminSupportApi.followUp(ctx.no, 'done', followNote.value)
    if (!ctx.active()) return
    if (result?.ticket_no !== ctx.no) throw new Error('工单详情不匹配')
    ticket.value = result
    followNote.value = ''
    toast('已记录回访')
  } catch (e) {
    if (ctx.active()) toast(e.message)
  } finally {
    busy.value = false
  }
}
async function loadShift() {
  try {
    shift.value = await adminSupportApi.shiftCurrent()
  } catch (e) {
    toast(e.message)
  }
}

async function toggleShift() {
  if (shiftBusy.value) return
  shiftBusy.value = true
  try {
    if (shift.value?.open) {
      await adminSupportApi.clockOut()
      toast('已下班，工时已记录')
    } else {
      await adminSupportApi.clockIn()
      toast('已上班，开始记录工时')
    }
    await loadShift()
  } catch (e) {
    toast(e.message)
  } finally {
    shiftBusy.value = false
  }
}

function fmtMinutes(value) {
  const minutes = Number(value || 0)
  if (minutes < 60) return `${minutes} 分`
  return `${Math.floor(minutes / 60)} 小时 ${minutes % 60} 分`
}

async function loadAgents() {
  try {
    agents.value = await adminSupportApi.agents()
  } catch (e) {
    toast(e.message)
  }
}

function fmtDate(value) {
  return value ? new Date(value).toLocaleString() : ''
}

watch(filter, load)
onMounted(async () => {
  await Promise.all([load(), loadAgents(), loadShift()])
})
</script>

<template>
  <div class="ub-studio">
    <div class="nav">
      <button class="back" @click="router.push('/admin')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">客服工单</div>
      <button
        class="shift-btn"
        :class="{ on: shift?.open }"
        :disabled="shiftBusy"
        @click="toggleShift"
      >
        <Clock :size="15" />{{ shift?.open ? `下班 · ${fmtMinutes(shift.minutes)}` : '上班打卡' }}
      </button>
      <button class="report-btn" :disabled="reportLoading" @click="loadReport">
        <BarChart3 :size="15" />{{ reportLoading ? '统计中…' : '绩效报表' }}
      </button>
    </div>

    <div class="page">
      <div v-if="reportOpen && report" class="card report-card">
        <div class="section">
          <BarChart3 :size="18" />客服绩效与工作量
          <select v-model.number="reportDays" class="report-days" @change="loadReport">
            <option :value="7">近 7 天</option>
            <option :value="30">近 30 天</option>
            <option :value="90">近 90 天</option>
          </select>
        </div>
        <p class="report-note">{{ report.note }}</p>
        <div v-if="report.sla" class="sla-summary">
          <span>首响阈值 {{ report.sla.first_response_limit_minutes }} 分</span>
          <span>解决阈值 {{ report.sla.resolution_limit_minutes }} 分</span>
          <span>首响超时 {{ report.sla.first_response_breaches }} 单</span>
          <span>解决超时 {{ report.sla.resolution_breaches }} 单</span>
          <span>超时工单 {{ report.sla.breached_tickets }} / {{ report.sla.tickets }}</span>
        </div>
        <div v-if="!report.agents.length" class="empty small">暂无客服账号</div>
        <div v-else class="report-table">
          <div class="report-row report-head">
            <span>客服</span><span>分配/未结束</span><span>解决</span><span>首响</span
            ><span>解决时长</span><span>评分</span><span>公开回复</span><span>活跃天</span
            ><span>工时</span><span>SLA</span>
          </div>
          <div v-for="row in report.agents" :key="row.agent_id" class="report-row">
            <strong>{{ row.agent_nickname }}</strong>
            <span>{{ row.assigned }} / {{ row.open }}</span>
            <span>{{ row.resolved }}</span>
            <span>{{ row.first_response_avg_minutes ?? '—' }} 分</span>
            <span>{{ row.resolution_avg_minutes ?? '—' }} 分</span>
            <span>{{ row.rating_avg ?? '—' }}（{{ row.low_ratings }} 低分）</span>
            <span>{{ row.public_messages }}</span>
            <span>{{ row.active_days }}</span>
          </div>
        </div>
      </div>
      <div v-if="loading && !ticket" class="empty">读取工单中…</div>

      <template v-else-if="ticket">
        <button class="link" :disabled="busy" @click="leave">← 返回工单列表</button>
        <div class="card">
          <div v-if="ticket.sla" class="sla-row">
            <span :class="['sla-badge', { bad: ticket.sla.first_response_breached }]">
              首响 {{ ticket.sla.first_response_breached ? '已超时' : '正常' }}
            </span>
            <span :class="['sla-badge', { bad: ticket.sla.resolution_breached }]">
              解决 {{ ticket.sla.resolution_breached ? '已超时' : '正常' }}
            </span>
            <span class="sla-due">首响截止 {{ fmtDate(ticket.sla.first_response_due_at) }}</span>
          </div>
          <div class="head">
            <div>
              <div class="title">{{ ticket.subject }}</div>
              <div class="sub">
                {{ ticket.ticket_no }} · {{ CATEGORY[ticket.category] }} ·
                {{ ticket.assignee || '未分配' }} ·
                {{ ASSIGN_SOURCE[ticket.assignment_source] || '人工分配' }} ·
                {{ fmtDate(ticket.created_at) }}
              </div>
            </div>
            <span class="badge">{{ STATUS[ticket.status] || ticket.status }}</span>
          </div>
          <p class="desc">{{ ticket.description }}</p>
          <div v-if="ticket.rating" class="rating-summary">
            <div class="rating-stars">
              <Star
                v-for="n in 5"
                :key="n"
                :size="18"
                :fill="n <= ticket.rating ? '#f59e0b' : 'none'"
                :color="n <= ticket.rating ? '#f59e0b' : 'var(--faint)'"
              />
              <strong>{{ ticket.rating }}.0</strong>
            </div>
            <p>{{ ticket.rating_comment || '未填写补充评价' }}</p>
            <span>{{ fmtDate(ticket.rated_at) }}</span>
          </div>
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
          <div
            v-if="ticket.rating && ticket.rating <= 3 && ticket.follow_up_status !== 'done'"
            class="follow-up"
          >
            <div>
              <strong>低分评价待回访</strong>
              <span>评分 {{ ticket.rating }}，已自动升级为高优先级；记录回访结果后关闭。</span>
            </div>
            <input v-model="followNote" maxlength="500" placeholder="回访说明（选填）" />
            <button class="primary small" :disabled="busy" @click="finishFollowUp">
              标记已回访
            </button>
          </div>
          <div v-else-if="ticket.follow_up_status === 'done'" class="follow-up done">
            已回访 · {{ fmtDate(ticket.followed_up_at) }}
            <span v-if="ticket.follow_up_note">：{{ ticket.follow_up_note }}</span>
          </div>
          <div class="controls">
            <select :value="ticket.status" @change="update('status', $event.target.value)">
              <option v-for="[key, label] in statusOptions" :key="key" :value="key">
                {{ label }}
              </option>
            </select>
            <select :value="ticket.priority" @change="update('priority', $event.target.value)">
              <option value="low">低优先级</option>
              <option value="normal">普通</option>
              <option value="high">高优先级</option>
            </select>
            <select
              :value="ticket.assignee_id || 0"
              @change="update('assignee_id', Number($event.target.value))"
            >
              <option :value="0">未分配</option>
              <option v-for="agent in agents" :key="agent.id" :value="agent.id">
                {{ agent.nickname }}
              </option>
            </select>
          </div>
        </div>

        <div class="card">
          <div class="section"><LifeBuoy :size="18" />处理记录</div>
          <div v-if="!ticket.messages.length" class="empty small">暂无消息</div>
          <div
            v-for="m in ticket.messages"
            :key="m.id"
            class="message"
            :class="{ internal: m.internal }"
          >
            <div class="message-head">
              <span>{{ m.internal ? '内部备注' : '对话' }}</span>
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
            <textarea v-model="reply" maxlength="2000" placeholder="回复用户或记录内部备注" />
            <ProofAttachmentUploader v-model="replyKeys" :disabled="busy" label="添加回复图片" />
            <label class="check"
              ><input v-model="internal" type="checkbox" />仅内部备注（用户不可见）</label
            >
            <button class="primary" :disabled="busy" @click="send">
              <Send :size="16" />{{ internal ? '保存备注' : '发送回复' }}
            </button>
          </div>
        </div>
      </template>

      <template v-else>
        <div class="filter">
          <select v-model="filter" aria-label="工单状态">
            <option value="">全部状态</option>
            <option value="unfinished">未结束</option>
            <option v-for="[key, label] in statusOptions" :key="key" :value="key">
              {{ label }}
            </option>
          </select>
          <select v-model="assignee" @change="load">
            <option value="">全部工单</option>
            <option value="me">我的工单</option>
            <option value="unassigned">未分配</option>
          </select>
        </div>
        <div class="card">
          <div class="section">工单列表</div>
          <div v-if="!tickets.length" class="empty small">暂无工单</div>
          <button
            v-for="item in tickets"
            :key="item.ticket_no"
            class="ticket-row"
            @click="open(item)"
          >
            <div>
              <div class="title">{{ item.subject }}</div>
              <div class="sub">
                {{ item.ticket_no }} · {{ CATEGORY[item.category] }} ·
                {{ item.assignee || '未分配' }} · {{ fmtDate(item.created_at) }}
              </div>
            </div>
            <span class="badge">{{ STATUS[item.status] || item.status }}</span>
          </button>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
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
  margin: 12px 0;
  line-height: 1.75;
  font-size: 14px;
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
.controls,
.filter {
  display: flex;
  gap: 8px;
}
select,
textarea {
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 10px;
  font: inherit;
  background: #fff;
  box-sizing: border-box;
}
.controls select {
  flex: 1;
}
.filter {
  display: flex;
  gap: 8px;
  margin-bottom: 10px;
}
.report-btn {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: #fff;
  padding: 7px 10px;
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}
.report-card {
  margin-bottom: 12px;
}
.report-days {
  margin-left: auto;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 5px;
  font: inherit;
  font-size: 12px;
}
.report-note {
  margin: 0 0 9px;
  color: var(--faint);
  font-size: 12px;
}
.report-table {
  overflow-x: auto;
}
.report-row {
  display: grid;
  grid-template-columns: 1.3fr 1fr 0.7fr 0.75fr 0.9fr 1.2fr 0.9fr 0.7fr 0.8fr 0.9fr;
  gap: 8px;
  min-width: 720px;
  padding: 7px 0;
  border-top: 1px solid var(--line);
  font-size: 12px;
  align-items: center;
}
.report-head {
  color: var(--faint);
  font-weight: 700;
  border-top: 0;
}
.sla-summary {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
  margin: 0 0 10px;
  color: #6b7280;
  font-size: 12px;
}
.sla-summary span {
  background: #f4f7f2;
  border-radius: 999px;
  padding: 3px 8px;
}
.sla-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin: 8px 0 4px;
  font-size: 12px;
}
.sla-badge {
  border-radius: 999px;
  padding: 3px 8px;
  background: #e8f4ea;
  color: #2f6b4f;
}
.sla-badge.bad {
  background: #fdecec;
  color: #b42318;
}
.sla-due {
  color: var(--faint);
}
.shift-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1px solid var(--line);
  border-radius: 9px;
  padding: 6px 9px;
  margin-left: auto;
  background: #fff;
  color: #4b5563;
  font-size: 12px;
  cursor: pointer;
}
.shift-btn.on {
  border-color: #9fc3aa;
  background: #eef6ed;
  color: #2f6b4f;
}
.shift-btn:disabled {
  opacity: 0.6;
}
.report-btn {
  margin-left: 0;
}
.report-row strong {
  overflow: hidden;
  text-overflow: ellipsis;
}
.follow-up {
  display: grid;
  gap: 8px;
  margin: 12px 0;
  padding: 10px 12px;
  border: 1px solid #fcd34d;
  border-radius: 10px;
  background: #fffbeb;
  font-size: 12px;
}
.follow-up div {
  display: grid;
  gap: 3px;
}
.follow-up strong {
  color: #92400e;
}
.follow-up span {
  color: #b45309;
}
.follow-up input {
  border: 1px solid #fcd34d;
  border-radius: 8px;
  padding: 8px;
  font: inherit;
}
.follow-up .primary.small {
  width: auto;
  margin: 0;
  padding: 8px 10px;
  justify-self: start;
  background: #b45309;
}
.follow-up.done {
  border-color: #bbf7d0;
  background: #f0fdf4;
  color: #166534;
}
.filter select {
  flex: 1;
  width: auto;
}
textarea {
  width: 100%;
  min-height: 88px;
  resize: vertical;
}
.message {
  border-top: 1px solid var(--line);
  padding: 12px 0;
}
.message.internal {
  background: #fffbeb;
  margin: 0 -16px;
  padding: 12px 16px;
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
  padding-top: 8px;
}
.check {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 8px;
  font-size: 12px;
  color: var(--faint);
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
.empty {
  padding: 56px 12px;
  text-align: center;
  color: var(--faint);
}
.empty.small {
  padding: 14px;
  font-size: 12px;
}
.link {
  border: none;
  background: transparent;
  color: #4f46e5;
  text-align: left;
  padding: 0;
  cursor: pointer;
  font-weight: 700;
}

.attachments {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 10px 0;
}
.message-attachments {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 8px;
}
.message-attachment {
  width: 76px;
  height: 76px;
  object-fit: cover;
  border-radius: 9px;
  border: 1px solid var(--line);
}
.attachment-thumb {
  width: 92px;
  height: 92px;
  object-fit: cover;
  border-radius: 10px;
  border: 1px solid var(--line);
}

.rating-summary {
  display: grid;
  gap: 4px;
  margin: 10px 0;
  padding: 10px 12px;
  border-radius: 10px;
  background: #fffbeb;
  border: 1px solid #fde68a;
}
.rating-stars {
  display: flex;
  align-items: center;
  gap: 3px;
}
.rating-stars strong {
  margin-left: 6px;
  color: #b45309;
}
.rating-summary p {
  margin: 0;
  color: var(--sub);
  font-size: 13px;
}
.rating-summary span {
  color: var(--faint);
  font-size: 12px;
}
</style>

<style scoped>
.ub-studio {
  min-width: 0;
}
.ub-studio .card {
  border: 1px solid var(--line);
  border-radius: 15px;
}
.ub-studio :is(button, input, select, textarea, a):focus-visible {
  outline: 2px solid var(--primary, #2866d2);
  outline-offset: 3px;
}
.ub-studio :is(.primary, .ghost, .danger, .btn-primary, .btn-outline) {
  min-height: 38px;
  transition:
    background-color 0.18s,
    border-color 0.18s;
}
.ub-studio :is(.actions, .end, .row-actions) {
  gap: 8px;
  flex-wrap: wrap;
}
.ub-studio :is(.form, .form-grid, .grid, .grid2) > * {
  min-width: 0;
}
@media (max-width: 520px) {
  .ub-studio
    :is(
      input:not([type='checkbox']):not([type='radio']):not([type='color']):not([type='range']),
      select,
      textarea
    ) {
    font-size: 16px;
    max-width: 100%;
  }
  .ub-studio .card {
    padding-inline: 12px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .ub-studio :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}
.ub-studio .report-table {
  overflow-x: auto;
}
.ub-studio .sla-summary {
  font-variant-numeric: tabular-nums;
}
.ub-studio .message {
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 12px;
}
.ub-studio .message-body,
.ub-studio .desc {
  line-height: 1.75;
  overflow-wrap: anywhere;
}
.ub-studio .message-head,
.ub-studio .controls,
.ub-studio .filter {
  gap: 8px;
  flex-wrap: wrap;
}
.ub-studio .ticket-row {
  padding-block: 12px;
}
.ub-studio .reply {
  border-radius: 12px;
}
.ub-studio .report-note {
  line-height: 1.65;
}
</style>
