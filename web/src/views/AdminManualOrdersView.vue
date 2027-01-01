<script setup>
import { manualGiftTerms } from '../utils/creditTerms'
import { productBenefit } from '../utils/productBenefit'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, Gift, RefreshCw, UserPlus } from 'lucide-vue-next'
import { adminApi, adminCommerceApi } from '../api'
import ManualCashEvidence from '../components/ManualCashEvidence.vue'
import BlobImage from '../components/BlobImage.vue'
import { useToast } from '../composables/useToast'

const router = useRouter()
const route = useRoute()
const { toast } = useToast()
const loading = ref(true)
const orders = ref([])
const members = ref([])
const products = ref([])
const selected = ref(null)
const verifiedOrder = ref(null)
const needsReceipt = computed(
  () => selected.value?.source === 'manual' && selected.value.amount_cents > 0,
)
const note = ref('')
const busy = ref(false)
const gift = ref({ user_id: '', sku: '', note: '管理员赠送' })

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
const statusOptions = Object.entries(STATUS)
const awaitingReceipt = computed(
  () =>
    !selected.value?.confirmed_at &&
    ['awaiting_contact', 'awaiting_payment', 'awaiting_review'].includes(selected.value?.status),
)
const status = computed({
  get() {
    const value = route.query.status
    return typeof value === 'string' && Object.hasOwn(STATUS, value) ? value : ''
  },
  set(value) {
    router.replace({ path: route.path, query: { ...route.query, status: value || undefined } })
  },
})
const membershipProducts = computed(() => products.value.filter((p) => p.active))
const giftProduct = computed(() => membershipProducts.value.find((p) => p.sku === gift.value.sku))
const giftDays = computed(
  () => giftProduct.value?.gift_valid_days ?? giftProduct.value?.token_valid_days,
)
let listRequest = 0
let detailRequest = 0

function fmt(cents) {
  return `¥${(Number(cents || 0) / 100).toFixed(2)}`
}

async function load() {
  const request = ++listRequest
  loading.value = true
  try {
    const [list, memberList, productList] = await Promise.all([
      adminCommerceApi.manualOrders(status.value),
      adminApi.members(),
      adminCommerceApi.products(),
    ])
    if (request !== listRequest) return
    orders.value = list
    members.value = memberList
    products.value = productList
  } catch (e) {
    if (request === listRequest) {
      orders.value = []
      toast(e.message)
    }
  } finally {
    if (request === listRequest) loading.value = false
  }
}

async function loadDetail() {
  const request = ++detailRequest
  const orderNo = route.params.orderNo
  selected.value = null
  verifiedOrder.value = null
  note.value = ''
  if (!orderNo) return
  try {
    const row = await adminCommerceApi.manualOrder(orderNo)
    if (request !== detailRequest) return
    if (row?.order_no !== orderNo) throw new Error('订单不匹配')
    selected.value = row
  } catch (e) {
    if (request === detailRequest) toast(e.message)
  }
}

function select(item) {
  if (route.params.orderNo === item.order_no) {
    if (!selected.value) loadDetail()
    return
  }
  router.push({
    name: 'admin-manual-order',
    params: { orderNo: item.order_no },
    query: route.query,
  })
}

async function act(action, evidence, target) {
  const orderNo = route.params.orderNo
  if (busy.value || !selected.value || selected.value.order_no !== orderNo) return
  if (target && target !== orderNo) return
  if (
    ['reject', 'close'].includes(action) &&
    (selected.value.confirmed_at || selected.value.status === 'confirmed')
  )
    return toast('已确认收款，请先核对实收和退款记录')
  if (action === 'confirm' && !evidence && selected.value.amount_cents !== 0) return
  if (action === 'fulfill' && selected.value.amount_cents !== 0 && verifiedOrder.value !== orderNo)
    return
  const request = detailRequest
  busy.value = true
  try {
    if (action === 'reconcile' || action === 'recordRefund') {
      if (!evidence || !needsReceipt.value || selected.value.status !== 'confirmed') return
      if (action === 'reconcile') await adminCommerceApi.reconcileReceipt(orderNo, evidence)
      else await adminCommerceApi.recordRefund(orderNo, evidence)
      if (request === detailRequest) await Promise.all([loadDetail(), load()])
      return
    }
    const updated = evidence
      ? await adminCommerceApi.transitionManual(orderNo, action, note.value.trim(), evidence)
      : await adminCommerceApi.transitionManual(orderNo, action, note.value.trim())
    if (updated?.order_no !== orderNo) throw new Error('订单不匹配')
    if (request === detailRequest) {
      selected.value = updated
      note.value = ''
    } else if (route.params.orderNo === orderNo) await loadDetail()
    toast('操作成功')
    await load()
  } catch (e) {
    if ((evidence || action === 'fulfill') && request === detailRequest) {
      toast(
        e.status >= 400 && e.status < 500
          ? e.message
          : '结果未确认，请核对原订单和流水，勿重复提交',
      )
      await Promise.all([loadDetail(), load()])
      return
    }
    toast(e.message)
    // 其他管理员可能已确认收款，冲突后只重读当前订单，不重放操作。
    if (e.status === 409 && request === detailRequest && route.params.orderNo === orderNo) {
      await Promise.all([loadDetail(), load()])
    }
  } finally {
    busy.value = false
  }
}

async function sendGift() {
  if (busy.value) return
  if (!gift.value.user_id || !giftProduct.value) {
    toast('请选择用户和商品')
    return
  }
  if (giftProduct.value.kind === 'token' && !(giftDays.value > 0)) {
    toast('请先核对商品的赠送期限')
    return
  }
  busy.value = true
  try {
    const row = await adminCommerceApi.giftManual({
      expected_version: giftProduct.value.version,
      user_id: Number(gift.value.user_id),
      sku: gift.value.sku,
      note: gift.value.note || '管理员赠送',
    })
    toast(manualGiftTerms(row) || '已赠送并履约，金额为 0，不计入营业收入')
    gift.value = { user_id: '', sku: '', note: '管理员赠送' }
    await load()
  } catch (e) {
    toast(e.message)
    if (e.status === 409) {
      gift.value.sku = ''
      await load()
    }
  } finally {
    busy.value = false
  }
}

watch(status, load, { immediate: true })
watch(() => route.params.orderNo, loadDetail, { immediate: true })
</script>

<template>
  <div class="ub-studio">
    <div class="nav">
      <button class="back" @click="router.push('/admin/commerce')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">人工订单</div>
      <button class="back" @click="load"><RefreshCw :size="18" /></button>
    </div>

    <div class="page">
      <div class="toolbar">
        <select v-model="status" aria-label="订单状态">
          <option value="">全部状态</option>
          <option v-for="[value, label] in statusOptions" :key="value" :value="value">
            {{ label }}
          </option>
        </select>
        <span class="count">共 {{ orders.length }} 笔</span>
      </div>

      <div v-if="loading" class="empty">读取中…</div>
      <div v-else-if="!orders.length" class="empty">没有符合条件的人工订单</div>
      <div v-else class="table">
        <button
          v-for="item in orders"
          :key="item.order_no"
          class="row"
          :class="{ active: selected?.order_no === item.order_no }"
          @click="select(item)"
        >
          <div class="r1">
            <span class="mono">{{ item.order_no }}</span>
            <em :class="item.status">{{ STATUS[item.status] }}</em>
          </div>
          <div class="r2">
            <span>{{ item.user?.nickname || item.user?.email || '用户' }}</span>
            <span>{{ item.product.title }}</span>
            <strong>{{ fmt(item.amount_cents) }}</strong>
            <span class="muted">{{ item.source === 'gift' ? '赠送' : '人工' }}</span>
          </div>
        </button>
      </div>

      <div v-if="selected" class="card detail">
        <div class="detail-head">
          <strong>{{ selected.order_no }}</strong>
          <em :class="selected.status">{{ STATUS[selected.status] }}</em>
        </div>
        <div class="kv">
          <span>用户</span><b>{{ selected.user?.nickname }}（{{ selected.user?.email }}）</b>
        </div>
        <div class="kv">
          <span>商品</span><b>{{ selected.product.title }}</b>
        </div>
        <div v-if="selected.product.kind === 'token'" class="kv">
          <span>{{ selected.source === 'gift' ? '赠送额度' : '购买额度' }}</span>
          <b>{{ manualGiftTerms(selected) || productBenefit(selected.product) }}</b>
        </div>
        <div class="kv">
          <span>金额</span><b>{{ fmt(selected.amount_cents) }}</b>
        </div>
        <div class="kv">
          <span>下单说明</span><b>{{ selected.buyer_note || '—' }}</b>
        </div>
        <div v-if="selected.proof_note" class="kv">
          <span>凭证说明</span><b>{{ selected.proof_note }}</b>
        </div>
        <div v-if="selected.proof_keys?.length" class="proof-label">已提交付款凭证</div>
        <div v-if="selected.proof_keys?.length" class="proofs">
          <BlobImage
            v-for="key in selected.proof_keys"
            :key="key"
            :src="key"
            alt="付款凭证"
            class="proof"
          />
        </div>
        <ManualCashEvidence
          v-if="
            needsReceipt &&
            (['confirmed', 'refunded', 'fulfilled'].includes(selected.status) ||
              (!selected.coupon_expired &&
                !selected.confirmed_at &&
                ['awaiting_contact', 'awaiting_payment', 'awaiting_review'].includes(
                  selected.status,
                )))
          "
          :key="selected.order_no"
          :order="selected"
          :busy="busy"
          @verified="verifiedOrder = $event"
          @submit="act"
        />
        <textarea
          v-model="note"
          rows="2"
          maxlength="500"
          placeholder="审核备注（驳回/关闭时建议填写原因）"
        />
        <p v-if="selected.coupon_expired" role="alert">
          原订单优惠已失效，请先核对实际收款，提醒用户不要转账。
        </p>
        <p v-if="selected.status === 'confirmed'" class="hint" role="status">
          已确认收款，不能直接驳回或关闭。如无法履约，请保留订单并核对收款及退款记录。
        </p>
        <div class="actions">
          <button
            v-if="!selected.coupon_expired && awaitingReceipt"
            class="primary"
            :disabled="busy || selected.amount_cents !== 0"
            v-show="!needsReceipt"
            @click="act('confirm')"
          >
            确认已收款
          </button>
          <button
            v-if="selected.status === 'confirmed'"
            class="primary"
            :disabled="busy || (selected.amount_cents !== 0 && verifiedOrder !== selected.order_no)"
            @click="act('fulfill')"
          >
            开通/发放
          </button>
          <button
            v-if="awaitingReceipt && selected.status === 'awaiting_review'"
            class="ghost"
            :disabled="busy || selected.status === 'confirmed' || !!selected.confirmed_at"
            @click="act('reject')"
          >
            驳回
          </button>
          <button v-if="awaitingReceipt" class="ghost" :disabled="busy" @click="act('close')">
            关闭
          </button>
          <button
            v-if="selected.status === 'fulfilled'"
            class="danger"
            :disabled="busy"
            @click="act('refund')"
          >
            退款并收回
          </button>
        </div>
        <p class="hint">确认收款是财务事实，不是凭截图自动判定；赠送订单金额为 0，不计收入。</p>
      </div>

      <div class="card gift-card">
        <div class="section-title"><Gift :size="18" />赠送会员或 AI 额度</div>
        <p class="hint">赠送后立即发放，订单金额为 0，不计入收入。</p>
        <p v-if="giftProduct?.kind === 'token'" role="status" class="hint">
          {{
            giftDays > 0
              ? giftProduct.token_units +
                ' 点 AI 额度，自发放起有效 ' +
                giftDays +
                ' 天，到期未用部分作废。'
              : '赠送期限待核对'
          }}
        </p>
        <div class="gift-form">
          <select v-model="gift.user_id">
            <option value="">选择用户</option>
            <option v-for="m in members" :key="m.id" :value="m.id">
              {{ m.nickname }}（{{ m.email }}）
            </option>
          </select>
          <select v-model="gift.sku">
            <option value="">选择商品</option>
            <option v-for="p in membershipProducts" :key="p.sku" :value="p.sku">
              {{ p.title }} ·
              {{
                p.kind === 'token'
                  ? (p.gift_valid_days ?? p.token_valid_days) > 0
                    ? '赠送有效期 ' + (p.gift_valid_days ?? p.token_valid_days) + ' 天'
                    : '赠送期限待核对'
                  : fmt(p.price_cents)
              }}
            </option>
          </select>
          <input v-model="gift.note" maxlength="500" placeholder="赠送原因" />
          <button class="primary" :disabled="busy" @click="sendGift">
            <UserPlus :size="15" />赠送并履约
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page {
  max-width: 980px;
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
.toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  padding-top: 14px;
}
.toolbar select,
input,
textarea,
select {
  border: 1px solid var(--line, #ddd);
  border-radius: 8px;
  padding: 8px;
  font: inherit;
  background: var(--bg, #fff);
}
.count {
  font-size: 12px;
  color: var(--muted, #666);
}
.table {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 12px;
}
.row {
  text-align: left;
  border: 1px solid var(--line, #eee);
  background: var(--card, #fff);
  border-radius: 12px;
  padding: 10px 12px;
  cursor: pointer;
}
.row.active {
  border-color: var(--accent, #7c3aed);
}
.r1 {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12px;
  color: var(--muted, #666);
}
.r1 em,
.detail-head em {
  font-style: normal;
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  background: #f3f4f6;
}
.r1 em.fulfilled,
.detail-head em.fulfilled {
  background: #ecfdf5;
  color: #047857;
}
.r1 em.awaiting_review,
.r1 em.confirmed,
.detail-head em.awaiting_review,
.detail-head em.confirmed {
  background: #fffbeb;
  color: #b45309;
}
.r2 {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  font-size: 13px;
  margin-top: 6px;
}
.muted {
  color: var(--muted, #777);
  font-size: 11px;
}
.card {
  border: 1px solid var(--line, #eee);
  background: var(--card, #fff);
  border-radius: 14px;
  padding: 14px;
  margin-top: 14px;
}
.detail-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.kv {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  font-size: 13px;
  padding: 5px 0;
}
.kv span {
  color: var(--muted, #666);
}
.proofs {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 8px 0;
}
.proof {
  width: 90px;
  height: 90px;
  object-fit: cover;
  border-radius: 8px;
  border: 1px solid var(--line, #eee);
}
textarea {
  width: 100%;
  box-sizing: border-box;
  margin-top: 8px;
  resize: vertical;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
}
.primary,
.ghost,
.danger {
  border-radius: 9px;
  padding: 8px 14px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1px solid transparent;
}
.primary {
  background: var(--accent, #7c3aed);
  color: #fff;
}
.ghost {
  background: transparent;
  border-color: var(--line, #ddd);
}
.danger {
  background: #fef2f2;
  color: #b91c1c;
  border-color: #fecaca;
}
.hint {
  font-size: 12px;
  color: var(--muted, #666);
  margin: 8px 0 0;
  line-height: 1.6;
}
.gift-form {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 8px;
  margin-top: 10px;
}
.empty {
  padding: 45px 0;
  text-align: center;
  color: var(--muted, #777);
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
.ub-studio .toolbar {
  gap: 8px;
  flex-wrap: wrap;
}
.ub-studio .row {
  padding-block: 12px;
}
.ub-studio .r1,
.ub-studio .r2,
.ub-studio .detail-head {
  gap: 8px;
  flex-wrap: wrap;
}
.ub-studio .mono {
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}
.ub-studio .kv {
  gap: 8px;
}
.ub-studio .proof {
  border-radius: 10px;
  max-width: 100%;
}
.ub-studio .gift-form {
  min-width: 0;
}
.ub-studio .actions .danger {
  border-color: #d15c67;
}
</style>
