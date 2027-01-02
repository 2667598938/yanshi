<script setup>
import { useAuthStore } from '../stores/auth'
import { onBeforeUnmount } from 'vue'
import { manualGiftTerms } from '../utils/creditTerms'
import { productBenefit } from '../utils/productBenefit'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, Gift, RefreshCw, UserPlus } from 'lucide-vue-next'
import { adminApi, adminCommerceApi } from '../api'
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

async function act(action) {
  const orderNo = route.params.orderNo
  if (busy.value || !selected.value || selected.value.order_no !== orderNo) return
  // #501、#525 旧入口不能核验原收款与权益发放，禁止提交退款。
  if (!['confirm', 'fulfill', 'reject', 'close'].includes(action)) return
  const request = detailRequest
  busy.value = true
  try {
    const updated = await adminCommerceApi.transitionManual(orderNo, action, note.value.trim())
    if (updated?.order_no !== orderNo) throw new Error('订单不匹配')
    if (request === detailRequest) {
      selected.value = updated
      note.value = ''
    } else if (route.params.orderNo === orderNo) await loadDetail()
    toast('操作成功')
    await load()
  } catch (e) {
    toast(e.message)
    // 其他管理员可能已确认收款，冲突后只重读当前订单，不重放操作。
    if (e.status === 409 && request === detailRequest && route.params.orderNo === orderNo) {
      await Promise.all([loadDetail(), load()])
    }
  } finally {
    busy.value = false
  }
}

const auth = useAuthStore()
let mounted = true
onBeforeUnmount(() => {
  mounted = false
})
const giftSlot = computed(() => `yanshi:pending-gift:${auth.user?.id}`)
const pendingGift = ref(null)
const denialReason = ref(null)
const denialLabels = {
  version_changed: '商品版本已变更',
  permanent_member: '永久会员不适用',
  unavailable: '商品不可用',
}
const storageBlocked = ref(false)
const giftNotice = ref('')
function restoreGift() {
  denialReason.value = null
  pendingGift.value = null
  storageBlocked.value = false
  giftNotice.value = ''
  gift.value = { user_id: '', sku: '', note: '管理员赠送' }
  if (!auth.isAdmin) return
  try {
    const saved = localStorage.getItem(giftSlot.value) ?? sessionStorage.getItem(giftSlot.value)
    if (!saved) return
    const { request_id, user_id, sku, expected_version } = JSON.parse(saved)
    if (
      !Number.isSafeInteger(user_id) ||
      user_id < 1 ||
      typeof sku !== 'string' ||
      !sku ||
      !/^[a-f0-9-]{36}$/i.test(request_id)
    )
      throw new Error()
    // 旧记录仍可核对已履约订单，不能用当前目录补填原版本。
    pendingGift.value = { request_id, user_id, sku, expected_version }
  } catch {
    storageBlocked.value = true
  }
}
watch([giftSlot, () => auth.sessionGeneration, () => auth.isAdmin], restoreGift, {
  immediate: true,
  flush: 'sync',
})
function giftSession() {
  const slot = giftSlot.value
  const generation = auth.sessionGeneration
  return () =>
    mounted && auth.isAdmin && generation === auth.sessionGeneration && slot === giftSlot.value
}
// 仅用于首次提交前的新 UUID。回查时任何 404 都不能证明没有发放。
function supportsGiftReceipt(e) {
  if (e?.status !== 404 || e.code !== 40401) return false
  if (e.detail === 'gift_receipt_unverified') return true
  return (e.detail === undefined || e.detail === '') && e.message === '赠送回执不存在'
}
// 核对与删除必须和新授权写入使用同一把锁。回查可能比另一标签页的新授权更晚返回。
function clearGiftLocked(lock, current, requestId) {
  if (
    !lock ||
    !current() ||
    lock.name !== giftSlot.value ||
    pendingGift.value?.request_id !== requestId
  )
    return false
  for (const storage of [localStorage, sessionStorage]) {
    const saved = storage.getItem(lock.name)
    if (saved && JSON.parse(saved).request_id === requestId) storage.removeItem(lock.name)
  }
  restoreGift()
  return !pendingGift.value && !storageBlocked.value
}
async function inspectGift(confirmReason = null) {
  if (busy.value || !pendingGift.value) return
  const current = giftSession()
  const { request_id, user_id, sku, expected_version } = pendingGift.value
  denialReason.value = null
  giftNotice.value = ''
  busy.value = true
  try {
    const row = await adminCommerceApi.giftReceipt(request_id, user_id)
    if (!current()) return
    if (row?.request_id !== request_id || row.user_id !== user_id || row.sku !== sku)
      throw new Error()
    let notice
    if (row.status === 'not_issued') {
      if (
        row.order_no !== null ||
        !Number.isSafeInteger(expected_version) ||
        expected_version < 1 ||
        row.expected_version !== expected_version ||
        typeof row.reason !== 'string' ||
        !Object.hasOwn(denialLabels, row.reason)
      )
        throw new Error()
      // 结案时重新读取同一回执。原因变化需再次核对，失败则继续待核。
      if (confirmReason !== row.reason) {
        denialReason.value = row.reason
        return
      }
      notice = '已核对未发放回执并结案。如需赠送，请重新选择用户和商品。'
    } else {
      if (typeof row.order_no !== 'string' || !row.order_no.trim() || row.status !== 'fulfilled')
        throw new Error()
      notice = `原赠送订单 ${row.order_no} · ${STATUS[row.status]}`
    }
    if (!navigator.locks?.request) {
      giftNotice.value = '无法跨标签页核对赠送，请使用支持 Web Locks 的安全浏览器，勿重复发放。'
      return
    }
    const cleared = await navigator.locks.request(giftSlot.value, { mode: 'exclusive' }, (lock) =>
      clearGiftLocked(lock, current, request_id),
    )
    if (!cleared || !current()) return
    giftNotice.value = notice
    await load()
  } catch {
    if (!current()) return
    // 同一 404 也可能代表回执与审计不符，不能据此认定未发放。
    giftNotice.value = '无法核实原赠送，请按授权编号人工核对，勿重复发放。'
  } finally {
    busy.value = false
  }
}
async function sendGift() {
  if (busy.value || pendingGift.value || storageBlocked.value || !auth.isAdmin) return
  if (
    !gift.value.user_id ||
    !giftProduct.value ||
    !Number.isSafeInteger(giftProduct.value.version) ||
    giftProduct.value.version < 1
  ) {
    toast('请选择用户并核对商品版本')
    return
  }
  if (giftProduct.value.kind === 'token' && !(giftDays.value > 0)) {
    toast('请先核对商品的赠送期限')
    return
  }
  const current = giftSession()
  busy.value = true
  giftNotice.value = ''
  try {
    const key = {
      request_id: crypto.randomUUID(),
      user_id: Number(gift.value.user_id),
      sku: gift.value.sku,
      expected_version: giftProduct.value.version,
    }
    const payload = {
      ...key,
      note: gift.value.note || '管理员赠送',
    }
    // 从能力确认到请求结束只允许一个标签页经办。失联时保留原键，禁止换键补发。
    if (!navigator.locks?.request)
      return toast('无法跨标签页核对赠送，请使用支持 Web Locks 的安全浏览器')
    const order = await navigator.locks.request(
      giftSlot.value,
      { ifAvailable: true },
      async (lock) => {
        if (!current()) return
        if (!lock) {
          toast('其他标签页正在赠送，请稍后核对原订单')
          return
        }
        const slot = giftSlot.value
        if (localStorage.getItem(slot) !== null || sessionStorage.getItem(slot) !== null) {
          restoreGift()
          return
        }
        const supported = await adminCommerceApi
          .giftReceipt(key.request_id, key.user_id)
          .then(() => false, supportsGiftReceipt)
        if (!current()) return
        if (!supported) {
          toast('无法确认赠送接口版本，请刷新页面后再试')
          return
        }
        const saved = JSON.stringify(key)
        localStorage.setItem(slot, saved)
        if (localStorage.getItem(slot) !== saved)
          throw new Error('无法保存赠送回查标识，已暂停赠送')
        pendingGift.value = key
        const order = await adminCommerceApi.giftManual(payload)
        if (!current()) return
        if (
          order?.source !== 'gift' ||
          order.user?.id !== key.user_id ||
          order.product?.sku !== key.sku ||
          typeof order.order_no !== 'string' ||
          !order.order_no.trim() ||
          order.status !== 'fulfilled'
        )
          throw new Error()
        if (clearGiftLocked(lock, current, key.request_id)) return order
      },
    )
    if (!order || !current()) return
    giftNotice.value = `赠送订单 ${order.order_no} · 已履约`
    toast(manualGiftTerms(order) || '已赠送并履约，金额为 0，不计入营业收入')
    await load()
  } catch (e) {
    if (!current()) return
    if (pendingGift.value) {
      if (e?.status === 409) await load()
      if (!current()) return
      busy.value = false
      await inspectGift()
      return
    }
    toast(e.message || '无法确认赠送状态，请核对后刷新')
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
            <span>{{ item.product?.title || '商品信息待核对' }}</span>
            <strong>{{ fmt(item.amount_cents) }}</strong>
            <span class="muted">{{
              item.source === 'gift' ? '赠送' : item.source === 'manual' ? '人工' : '来源待核对'
            }}</span>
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
          <span>商品</span><b>{{ selected.product?.title || '商品信息待核对' }}</b>
        </div>
        <div v-if="selected.product?.kind === 'token'" class="kv">
          <span>{{
            selected.source === 'gift'
              ? '赠送额度'
              : selected.source === 'manual'
                ? '购买额度'
                : '额度'
          }}</span>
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
        <p v-if="selected.status === 'fulfilled'" class="hint" role="status">
          <template v-if="selected.source === 'gift'">赠送订单不能退款。</template>
          <template v-else>
            此订单的退款和权益收回已暂停。请保留原订单和收付款凭证，交由人工对账。若已线下退款，请勿再次转账。
          </template>
        </p>
        <textarea
          v-else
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
            :disabled="busy"
            @click="act('confirm')"
          >
            确认已收款
          </button>
          <button
            v-if="selected.status === 'confirmed'"
            class="primary"
            :disabled="busy"
            @click="act('fulfill')"
          >
            开通/发放
          </button>
          <button
            v-if="awaitingReceipt && selected.status === 'awaiting_review'"
            class="ghost"
            :disabled="busy"
            @click="act('reject')"
          >
            驳回
          </button>
          <button v-if="awaitingReceipt" class="ghost" :disabled="busy" @click="act('close')">
            关闭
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
        <p v-if="giftNotice" role="status" class="hint">{{ giftNotice }}</p>
        <p v-if="storageBlocked" class="hint">
          无法读取此浏览器的赠送记录，请核对订单和浏览器存储权限。
        </p>
        <div v-else-if="pendingGift" class="gift-form">
          <p class="hint">
            用户 {{ pendingGift.user_id }} · {{ pendingGift.sku }}
            <template v-if="Number.isSafeInteger(pendingGift.expected_version)">
              · 版本 {{ pendingGift.expected_version }}</template
            >
            <br />授权编号 {{ pendingGift.request_id }}
            <br />
            <span v-if="denialReason" role="status"
              >未发放（{{ denialLabels[denialReason] }}）。请核对用户、商品和授权编号后结案。</span
            >
            <template v-else>赠送尚未确认，请勿重复发放。</template>
          </p>
          <button class="primary" :disabled="busy" @click="inspectGift()">查询原赠送回执</button>
          <button
            v-if="denialReason"
            class="ghost"
            data-testid="close-unissued-gift"
            :disabled="busy"
            @click="inspectGift(denialReason)"
          >
            已核对未发放，确认结案
          </button>
        </div>
        <div v-else class="gift-form">
          <select :disabled="busy" v-model="gift.user_id">
            <option value="">选择用户</option>
            <option v-for="m in members" :key="m.id" :value="m.id">
              {{ m.nickname }}（{{ m.email }}）
            </option>
          </select>
          <select :disabled="busy" v-model="gift.sku">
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
          <input :disabled="busy" v-model="gift.note" maxlength="500" placeholder="赠送原因" />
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
.ghost {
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
.hint {
  font-size: 12px;
  color: var(--muted, #666);
  margin: 8px 0 0;
  line-height: 1.6;
}
.gift-form {
  overflow-wrap: anywhere;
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
.ub-studio :is(.primary, .ghost, .btn-primary, .btn-outline) {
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
</style>
