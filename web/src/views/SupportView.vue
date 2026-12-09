<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, ChevronRight, ImagePlus, LifeBuoy, Send, X } from 'lucide-vue-next'
import { attachmentApi, supportApi } from '../api'
import BlobImage from '../components/BlobImage.vue'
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
const uploading = ref(false)
const reply = ref('')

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

async function addAttachments(event) {
  const files = Array.from(event.target.files || [])
  event.target.value = ''
  if (!files.length || uploading.value) return
  if (attachmentKeys.value.length + files.length > 9) {
    toast('工单附件最多九张')
    return
  }
  uploading.value = true
  try {
    for (const file of files) {
      const uploaded = await attachmentApi.uploadImage(file, 'proof')
      attachmentKeys.value.push(uploaded.key)
    }
  } catch (e) {
    toast(e.message)
  } finally {
    uploading.value = false
  }
}

async function removeAttachment(key) {
  try {
    await attachmentApi.remove(key)
  } catch {
    // 已删除的附件不影响继续提交工单
  }
  attachmentKeys.value = attachmentKeys.value.filter((item) => item !== key)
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

async function sendReply() {
  const body = reply.value.trim()
  if (!body || busy.value) return
  busy.value = true
  try {
    ticket.value = await supportApi.reply(ticket.value.ticket_no, body)
    reply.value = ''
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
  <div>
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
          </div>
          <div v-if="ticket.status !== 'resolved' && ticket.status !== 'closed'" class="reply">
            <textarea v-model="reply" maxlength="2000" placeholder="补充问题或回复客服" />
            <button class="primary" :disabled="busy" @click="sendReply">
              <Send :size="16" />发送
            </button>
          </div>
          <p v-else class="hint">工单已结束；如仍有问题，请重新提交新工单。</p>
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
          <div class="attachment-editor">
            <label class="attach-btn">
              <ImagePlus :size="16" />{{ uploading ? '上传中…' : '添加截图（最多 9 张）' }}
              <input
                type="file"
                accept="image/*"
                multiple
                :disabled="uploading"
                @change="addAttachments"
              />
            </label>
            <div v-if="attachmentKeys.length" class="attachment-previews">
              <span v-for="key in attachmentKeys" :key="key" class="attachment-preview">
                <BlobImage :src="key" alt="待提交附件" />
                <button type="button" aria-label="移除附件" @click="removeAttachment(key)">
                  <X :size="12" />
                </button>
              </span>
            </div>
          </div>
          <button class="primary" :disabled="busy || uploading" @click="submit">提交工单</button>
        </div>

        <div class="card">
          <div class="section">我的工单</div>
          <div v-if="!tickets.length" class="empty small">还没有工单</div>
          <button
            v-for="item in tickets"
            :key="item.ticket_no"
            class="ticket-row"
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

.attachments,
.attachment-previews {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.attachment-thumb,
.attachment-preview :deep(img) {
  width: 78px;
  height: 78px;
  object-fit: cover;
  border-radius: 10px;
  border: 1px solid var(--line);
}
.attachment-editor {
  display: grid;
  gap: 8px;
}
.attach-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  width: max-content;
  padding: 8px 11px;
  border: 1px dashed var(--line);
  border-radius: 9px;
  color: var(--sub);
  font-size: 13px;
  cursor: pointer;
}
.attach-btn input {
  display: none;
}
.attachment-preview {
  position: relative;
  display: inline-block;
}
.attachment-preview button {
  position: absolute;
  top: -5px;
  right: -5px;
  width: 20px;
  height: 20px;
  border: none;
  border-radius: 50%;
  background: #1f2937;
  color: #fff;
  display: grid;
  place-items: center;
  cursor: pointer;
}
</style>
