<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, ClipboardCheck, Clock3, ReceiptText, Upload, X } from 'lucide-vue-next'
import { attachmentApi, commerceApi } from '../api'
import BlobImage from '../components/BlobImage.vue'
import OperationContacts from '../components/OperationContacts.vue'
import { useToast } from '../composables/useToast'

const route = useRoute()
const router = useRouter()
const { toast } = useToast()
const loading = ref(true)
const order = ref(null)
const proofFiles = ref([])
const proofPreview = ref([])
const proofNote = ref('')
const busy = ref(false)
const fileInput = ref(null)

const orderNo = computed(() => route.params.orderNo || '')
const STATUS = {
  awaiting_contact: '待联系',
  awaiting_payment: '待付款',
  awaiting_review: '待审核',
  confirmed: '已确认收款',
  fulfilled: '已履约',
  rejected: '审核驳回',
  cancelled: '已取消',
  closed: '已关闭',
  refunding: '退款处理中',
  refunded: '已退款',
}
// Hide payment instructions locally at the quote boundary, even with the
// page left open. Only the server can approve a discount.
const elapsed = ref(false)
let quoteTimer
function clearQuoteTimer() {
  clearTimeout(quoteTimer)
}
watch(
  order,
  (row) => {
    clearQuoteTimer()
    elapsed.value = false
    if (!row?.discount_locked_until) return
    const remaining = Date.parse(row.discount_locked_until) - Date.now()
    if (!(remaining > 0)) elapsed.value = true
    else
      quoteTimer = setTimeout(() => {
        elapsed.value = true
      }, remaining)
  },
  { flush: 'sync' },
)
onBeforeUnmount(clearQuoteTimer)
const discountReview = computed(
  () =>
    order.value?.discount_review ||
    (elapsed.value
      ? '优惠报价到期，请勿转账或重复付款。已有付款凭证可以补交，联系官方客服核对原单。'
      : ''),
)
// Use only the contacts supplied for this order, never an unrelated placement.
const orderContacts = computed(() =>
  (discountReview.value ? [] : order.value?.contacts || []).filter(
    (item) =>
      item &&
      item.active !== false &&
      (item.qr_key?.trim() ||
        (item.account?.trim() &&
          (item.channel !== 'custom' || /^https?:\/\//i.test(item.account.trim())))),
  ),
)
const canMarkContacted = computed(
  () => !discountReview.value && order.value?.status === 'awaiting_contact',
)
const canSubmit = computed(
  () => order.value && ['awaiting_contact', 'awaiting_payment'].includes(order.value.status),
)
const canCancel = computed(
  () =>
    order.value &&
    ['awaiting_contact', 'awaiting_payment', 'awaiting_review'].includes(order.value.status),
)
const placement = computed(() => (order.value?.product?.kind === 'token' ? 'token' : 'vip'))

function fmt(cents) {
  return `¥${(Number(cents || 0) / 100).toFixed(2)}`
}

const failed = ref(false)
let generation = 0
function clearProof() {
  proofPreview.value.forEach((url) => URL.revokeObjectURL(url))
  proofFiles.value = []
  proofPreview.value = []
  proofNote.value = ''
}
async function load() {
  const token = ++generation
  const id = orderNo.value
  loading.value = true
  failed.value = false
  order.value = null
  try {
    const row = await commerceApi.manualOrder(id)
    if (token !== generation) return
    if (row?.order_no !== id) throw new Error('订单不匹配')
    order.value = row
  } catch {
    if (token === generation) failed.value = true
  } finally {
    if (token === generation) loading.value = false
  }
}

function pick(event) {
  const files = Array.from(event.target.files || [])
  for (const file of files) {
    if (!file.type.startsWith('image/')) continue
    if (proofFiles.value.length >= 6) {
      toast('最多上传 6 张付款凭证')
      break
    }
    proofFiles.value.push(file)
    proofPreview.value.push(URL.createObjectURL(file))
  }
  event.target.value = ''
}

function remove(index) {
  URL.revokeObjectURL(proofPreview.value[index])
  proofFiles.value.splice(index, 1)
  proofPreview.value.splice(index, 1)
}

async function action(call, message) {
  if (busy.value || loading.value || !order.value) return
  const token = generation
  const id = orderNo.value
  busy.value = true
  try {
    const row = await call(id, () => token === generation)
    if (token !== generation) return
    if (row?.order_no !== id) {
      busy.value = false
      await load()
      return
    }
    order.value = row
    toast(message)
    if (!canSubmit.value) clearProof()
  } catch (e) {
    if (token !== generation) return
    if (e.code === 40977 && e.data?.discount_review) {
      order.value = { ...order.value, discount_review: e.data.discount_review, contacts: [] }
    }
    toast(e.message)
  } finally {
    if (generation === token) busy.value = false
  }
}

function markContacted() {
  return action((id) => commerceApi.markManualContacted(id), '已标记为待付款')
}
function submitProof() {
  if (!proofFiles.value.length) return toast('请先选择付款凭证')
  const files = [...proofFiles.value]
  const note = proofNote.value.trim()
  return action(async (id, current) => {
    const keys = []
    for (const file of files) {
      if (!current()) return
      const uploaded = await attachmentApi.uploadImage(file, 'proof')
      keys.push(uploaded.key)
    }
    if (current()) return commerceApi.submitManualProof(id, keys, note)
  }, '付款凭证已提交，等待管理员审核')
}
function cancelOrder() {
  return action((id) => commerceApi.cancelManualOrder(id), '订单已取消')
}

watch(
  orderNo,
  () => {
    clearProof()
    busy.value = false
    load()
  },
  { immediate: true, flush: 'sync' },
)
onBeforeUnmount(() => {
  generation++
  clearProof()
})
</script>

<template>
  <div>
    <div class="nav">
      <button class="back" @click="router.push('/manual-orders')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">人工订单详情</div>
      <button class="back" @click="router.push('/manual-orders')">
        <ReceiptText :size="18" />
      </button>
    </div>

    <div class="page">
      <div v-if="loading" class="empty">读取中…</div>
      <div v-else-if="failed" class="card" role="alert">
        <p>暂时无法读取这笔订单。重试只查询状态，不会创建新订单。</p>
        <button class="ghost" @click="load">重新读取订单</button>
      </div>
      <template v-else-if="order">
        <div class="card order-card">
          <div class="row">
            <span class="label">订单号</span><span class="mono">{{ order.order_no }}</span>
          </div>
          <div class="row">
            <span class="label">商品</span><span>{{ order.product.title }}</span>
          </div>
          <div class="row">
            <span class="label">金额</span><span class="amount">{{ fmt(order.amount_cents) }}</span>
          </div>
          <div v-if="order.discount_cents" class="row">
            <span class="label">折扣券</span>
            <span class="amount"
              >{{ order.coupon_code }} · 原价 {{ fmt(order.original_amount_cents) }}，抵扣
              {{ fmt(order.discount_cents) }}</span
            >
          </div>
          <div class="row">
            <span class="label">状态</span>
            <span class="status" :class="order.status">{{
              STATUS[order.status] || order.status
            }}</span>
          </div>
          <div v-if="order.review_note" class="row">
            <span class="label">管理员备注</span><span>{{ order.review_note }}</span>
          </div>
          <p v-if="!discountReview && order.discount_locked_until" class="hint">
            报价保留至
            {{
              new Date(order.discount_locked_until).toLocaleString()
            }}（本地时间），以管理员确认收款的时间为准。提交凭证不会延长报价。
          </p>
          <p v-if="discountReview" class="hint" role="alert">{{ discountReview }}</p>
          <p v-else-if="canSubmit && orderContacts.length" class="hint">
            人工购买不会自动扣款。请通过下方官方联系方式联系管理员，确认付款方式后再转账；
            管理员确认实际收款后才会开通。付款截图仅作审核材料。
          </p>
          <p v-else-if="canSubmit" class="hint">
            当前未配置可用官方联系方式，请不要转账。客服工单仅用于咨询这笔订单，不是付款渠道。
          </p>
          <p v-else-if="order.status === 'confirmed'" class="hint">
            管理员已确认收款，正在等待发放权益。无需再次付款。
          </p>
          <p v-else-if="order.status === 'fulfilled'" class="hint">本单权益已发放。</p>
          <p v-else-if="order.status === 'refunded'" class="hint">
            本单已记录退款。如到账情况不符，请联系客服核对。
          </p>
          <p v-else-if="order.status === 'refunding'" class="hint">退款正在处理，请勿重新付款。</p>
          <button
            v-if="order.status === 'fulfilled'"
            class="ghost"
            @click="router.push(order.product.kind === 'token' ? '/ai' : '/vip')"
          >
            {{ order.product.kind === 'token' ? '查看 AI 额度' : '查看会员权益' }}
          </button>
          <button
            v-if="!canSubmit || !orderContacts.length"
            class="ghost"
            @click="router.push('/support')"
          >
            联系客服
          </button>
          <button
            v-if="['awaiting_review', 'confirmed', 'refunding'].includes(order.status)"
            class="ghost"
            :disabled="busy"
            @click="load"
          >
            刷新订单状态
          </button>
        </div>

        <div v-if="canMarkContacted" class="card contact-card">
          <p class="hint">
            {{
              orderContacts.length
                ? '已联系管理员并确认付款方式后，可标记为待付款，再上传付款凭证。'
                : '只有此前已通过官方渠道联系并核实过本单，才使用下方标记；尚未联系请保持当前状态。'
            }}
          </p>
          <button class="ghost" :disabled="busy" @click="markContacted">
            {{
              orderContacts.length
                ? '我已联系管理员，标记待付款'
                : '我此前已核实联系，仅更新联系状态'
            }}
          </button>
        </div>

        <div v-if="canSubmit" class="card">
          <div class="section-title"><Upload :size="17" />提交付款凭证</div>
          <p class="hint">
            {{
              orderContacts.length
                ? '上传转账截图并填写说明；提交后进入待审核，不会自动开通。'
                : '仅供此前已付款的订单补交已有凭证；没有付款请不要操作。提交凭证不会自动开通。'
            }}
          </p>
          <div class="proof-grid">
            <div v-for="(src, i) in proofPreview" :key="src" class="proof-item">
              <img :src="src" alt="付款凭证" />
              <button class="remove" @click="remove(i)"><X :size="13" /></button>
            </div>
            <button v-if="proofFiles.length < 6" class="proof-add" @click="fileInput?.click()">
              <Upload :size="20" /><span>添加图片</span>
            </button>
          </div>
          <input ref="fileInput" type="file" accept="image/*" multiple hidden @change="pick" />
          <textarea
            v-model="proofNote"
            rows="2"
            maxlength="500"
            placeholder="付款账号后四位、转账时间等说明（选填）"
          />
          <button class="primary" :disabled="busy" @click="submitProof">
            {{ busy ? '上传中…' : '提交审核' }}
          </button>
        </div>

        <div v-if="order.proof_keys?.length" class="card">
          <div class="section-title"><ClipboardCheck :size="17" />已提交凭证</div>
          <div class="proof-grid">
            <BlobImage
              proof
              v-for="key in order.proof_keys"
              :key="key"
              :src="key"
              alt="付款凭证"
              class="proof-thumb"
            />
          </div>
          <p v-if="order.proof_note" class="hint">{{ order.proof_note }}</p>
        </div>

        <OperationContacts
          v-if="orderContacts.length"
          :items="orderContacts"
          :placement="placement"
          title="官方联系方式"
          compact
        />

        <div v-if="canCancel" class="card cancel-card">
          <button class="ghost" :disabled="busy" @click="cancelOrder">取消这笔人工订单</button>
        </div>

        <div v-if="!discountReview && order.status === 'awaiting_review'" class="wait-card">
          <Clock3 :size="18" />已提交，等待管理员确认实际收款。
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.page {
  max-width: 720px;
  margin: 0 auto;
  padding: 0 16px 30px;
}
.nav {
  position: sticky;
  top: 0;
  z-index: 5;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 12px;
  background: var(--bg, #fff);
  border-bottom: 1px solid var(--line, #eee);
}
.back {
  border: none;
  background: transparent;
  width: 36px;
  height: 36px;
  display: grid;
  place-items: center;
  cursor: pointer;
}
.nav-title {
  font-weight: 600;
}
.empty {
  padding: 60px 0;
  text-align: center;
  color: var(--muted, #777);
}
.card {
  border: 1px solid var(--line, #eee);
  background: var(--card, #fff);
  border-radius: 14px;
  padding: 14px;
  margin-top: 14px;
}
.row {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 6px 0;
  font-size: 14px;
}
.label {
  color: var(--muted, #666);
  flex: none;
}
.mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12px;
  word-break: break-all;
}
.amount {
  font-weight: 700;
}
.status {
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 999px;
  background: #f3f4f6;
}
.status.fulfilled {
  background: #ecfdf5;
  color: #047857;
}
.status.awaiting_review,
.status.confirmed {
  background: #fffbeb;
  color: #b45309;
}
.hint {
  font-size: 12px;
  line-height: 1.65;
  color: var(--muted, #666);
  margin: 8px 0 0;
}
.section-title {
  display: flex;
  align-items: center;
  gap: 7px;
  font-weight: 600;
  margin-bottom: 8px;
}
.proof-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(90px, 1fr));
  gap: 10px;
  margin: 10px 0;
}
.proof-item,
.proof-thumb {
  position: relative;
  width: 100%;
  aspect-ratio: 1;
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid var(--line, #eee);
}
.proof-item img,
.proof-thumb {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.remove {
  position: absolute;
  top: 3px;
  right: 3px;
  border: none;
  border-radius: 50%;
  width: 22px;
  height: 22px;
  display: grid;
  place-items: center;
  background: rgba(0, 0, 0, 0.65);
  color: #fff;
  cursor: pointer;
}
.proof-add {
  aspect-ratio: 1;
  border: 1px dashed var(--line, #ccc);
  border-radius: 10px;
  background: var(--bg, #fafafa);
  color: var(--muted, #666);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  font-size: 11px;
  cursor: pointer;
}
textarea {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid var(--line, #ddd);
  border-radius: 10px;
  padding: 9px;
  resize: vertical;
  font: inherit;
}
.primary {
  width: 100%;
  margin-top: 10px;
  border: none;
  border-radius: 10px;
  padding: 10px;
  background: var(--accent, #7c3aed);
  color: #fff;
  cursor: pointer;
}
.primary:disabled {
  opacity: 0.6;
}
.ghost {
  width: 100%;
  border: 1px solid var(--line, #ddd);
  background: transparent;
  border-radius: 10px;
  padding: 9px;
  color: var(--muted, #666);
  cursor: pointer;
}
.wait-card {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 14px;
  padding: 12px;
  border-radius: 12px;
  background: #fffbeb;
  color: #b45309;
  font-size: 13px;
}
</style>
