<script setup>
import { computed, onMounted, ref } from 'vue'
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
const canMarkContacted = computed(() => order.value?.status === 'awaiting_contact')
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

async function load() {
  loading.value = true
  try {
    order.value = await commerceApi.manualOrder(orderNo.value)
  } catch (e) {
    toast(e.message)
  } finally {
    loading.value = false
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

async function markContacted() {
  if (busy.value) return
  busy.value = true
  try {
    order.value = await commerceApi.markManualContacted(orderNo.value)
    toast('已标记为待付款')
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}

async function submitProof() {
  if (busy.value) return
  if (!proofFiles.value.length) {
    toast('请先选择付款凭证')
    return
  }
  busy.value = true
  try {
    const keys = []
    for (const file of proofFiles.value) {
      const uploaded = await attachmentApi.uploadImage(file, 'proof')
      keys.push(uploaded.key)
    }
    order.value = await commerceApi.submitManualProof(orderNo.value, keys, proofNote.value.trim())
    toast('付款凭证已提交，等待管理员审核')
    proofFiles.value.forEach((_, i) => URL.revokeObjectURL(proofPreview.value[i]))
    proofFiles.value = []
    proofPreview.value = []
    proofNote.value = ''
    await load()
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}

async function cancelOrder() {
  if (busy.value) return
  busy.value = true
  try {
    order.value = await commerceApi.cancelManualOrder(orderNo.value)
    toast('订单已取消')
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="ub-page ub-page--narrow c-shell">
    <div class="ub-page-head c-nav">
      <button class="ub-icon-btn" @click="router.push('/manual-orders')">
        <ArrowLeft :size="20" />
      </button>
      <div class="c-nav-title">人工订单详情</div>
      <button class="ub-icon-btn" @click="router.push('/manual-orders')">
        <ReceiptText :size="18" />
      </button>
    </div>

    <div class="c-body ub-arrive">
      <div v-if="loading" class="ub-empty">读取中…</div>
      <template v-else-if="order">
        <div class="ub-card order-card">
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
            <span class="ub-tag status" :class="order.status">{{
              STATUS[order.status] || order.status
            }}</span>
          </div>
          <div v-if="order.review_note" class="row">
            <span class="label">管理员备注</span><span>{{ order.review_note }}</span>
          </div>
          <p class="hint">
            人工购买不会自动扣款。请通过下方官方联系方式联系管理员，确认付款方式后再转账；
            管理员确认实际收款后才会开通。付款截图仅作审核材料。
          </p>
        </div>

        <div v-if="canMarkContacted" class="ub-card contact-card">
          <p class="hint">已联系管理员并确认付款方式后，可标记为待付款，再上传付款凭证。</p>
          <button
            class="ub-btn ub-btn--secondary ub-btn--block"
            :disabled="busy"
            @click="markContacted"
          >
            我已联系管理员，标记待付款
          </button>
        </div>

        <div v-if="canSubmit" class="ub-card">
          <div class="ub-section-title"><Upload :size="17" />提交付款凭证</div>
          <p class="hint">上传转账截图并填写说明；提交后进入待审核，不会自动开通。</p>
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
            class="ub-textarea"
            rows="2"
            maxlength="500"
            placeholder="付款账号后四位、转账时间等说明（选填）"
          />
          <button
            class="ub-btn ub-btn--primary-grad ub-btn--block"
            :disabled="busy"
            @click="submitProof"
          >
            {{ busy ? '上传中…' : '提交审核' }}
          </button>
        </div>

        <div v-if="order.proof_keys?.length" class="ub-card">
          <div class="ub-section-title"><ClipboardCheck :size="17" />已提交凭证</div>
          <div class="proof-grid">
            <BlobImage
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
          v-if="order.contacts?.length"
          :items="order.contacts"
          :placement="placement"
          title="官方联系方式"
          compact
        />

        <div v-if="canCancel" class="ub-card cancel-card">
          <button
            class="ub-btn ub-btn--secondary ub-btn--block"
            :disabled="busy"
            @click="cancelOrder"
          >
            取消这笔人工订单
          </button>
        </div>

        <div v-if="order.status === 'awaiting_review'" class="ub-alert ub-alert--warning wait-card">
          <Clock3 :size="18" />已提交，等待管理员确认实际收款。
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.c-body {
  display: grid;
  gap: 14px;
}
.c-nav {
  position: sticky;
  top: 0;
  z-index: 5;
  background: var(--ub-canvas);
  border-bottom: 1px solid var(--ub-hairline);
  padding-block: 10px;
}

.c-nav-title {
  font-weight: 600;
}

.row {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 6px 0;
  font-size: 14px;
}
.label {
  color: var(--ub-sub);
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

.status.fulfilled {
  background: var(--ub-success-soft);
  color: var(--ub-success);
}
.status.awaiting_review,
.status.confirmed {
  background: var(--ub-warning-soft);
  color: var(--ub-warning);
}
.hint {
  font-size: 12px;
  line-height: 1.65;
  color: var(--ub-sub);
  margin: 8px 0 0;
}
.ub-section-title {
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
  border: 1px solid var(--ub-hairline);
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
  border: 1px dashed var(--ub-hairline);
  border-radius: 10px;
  background: var(--ub-canvas);
  color: var(--ub-sub);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  font-size: 11px;
  cursor: pointer;
}
.ub-textarea {
  margin-top: 10px;
}
.c-body .ub-btn--primary-grad,
.c-body .wait-card {
  align-items: center;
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
  max-width: 720px;
  margin-inline: auto;
}

.row {
  border-bottom: 1px solid var(--ub-hairline);
  padding: 8px 0;
  color: var(--ub-ink);
  font-size: 15px;
}
.row:last-of-type {
  border-bottom: none;
}
.label {
  color: var(--ub-sub);
}
.mono {
  color: var(--ub-sub);
  font-variant-numeric: tabular-nums;
}
.amount {
  color: var(--ub-ink);
  font-weight: 650;
  font-variant-numeric: tabular-nums;
}
.status.fulfilled {
  background: var(--ub-success-soft);
  color: var(--ub-success);
}
.status.awaiting_review,
.status.confirmed {
  background: var(--ub-warning-soft);
  color: var(--ub-warning);
}
.hint {
  color: var(--ub-faint);
  font-size: 13px;
}
.ub-section-title {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}
.proof-item,
.proof-thumb {
  border-color: var(--ub-hairline);
  border-radius: 12px;
}
.remove {
  top: 0;
  right: 0;
  width: 44px;
  height: 44px;
  background: transparent;
}
.remove svg {
  background: rgba(23, 38, 60, 0.65);
  color: #fff;
  border-radius: 50%;
  padding: 5px;
  box-sizing: content-box;
}
.proof-add {
  border: 1px dashed var(--ub-border-strong);
  background: var(--ub-canvas);
  color: var(--ub-sub);
  border-radius: 12px;
  min-height: 90px;
  font-size: 12px;
}

.c-nav {
  justify-content: space-between;
}
</style>
