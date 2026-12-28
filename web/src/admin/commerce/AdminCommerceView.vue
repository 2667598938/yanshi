<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, CircleDollarSign, PackagePlus, ReceiptText, RotateCcw } from 'lucide-vue-next'
import { adminCommerceApi } from '../../api'
import { useToast } from '../../shared/composables/useToast'

const router = useRouter()
const { toast } = useToast()
const loading = ref(true)
const config = ref(null)
const products = ref([])
const orders = ref([])
const refunds = ref([])
const filter = ref('all')
const differencesOnly = computed(() => filter.value === 'difference')
function refundQuery(mode) {
  if (mode === 'difference') return { differences_only: true }
  if (mode === 'waiting') return { waiting_days: 7 }
  return {}
}
const loadingRefunds = ref(false)
const hasMore = ref(false)

async function listRefunds(only, append = false) {
  if (loadingRefunds.value) return
  loadingRefunds.value = true
  try {
    const query = refundQuery(only)
    if (append) query.before_id = refunds.value.at(-1).cursor
    const page = await adminCommerceApi.refunds(query)
    refunds.value = append ? [...refunds.value, ...page] : page
    filter.value = only
    hasMore.value = page.length === 100
  } catch (e) {
    toast(e.message)
  } finally {
    loadingRefunds.value = false
  }
}

const finance = ref(null)
const mode = ref('manual')
const saving = ref(false)
const newProduct = ref({
  sku: '',
  kind: 'membership',
  title: '',
  priceYuan: '',
  originalPriceYuan: '',
  days: 30,
  tokenUnits: '',
  tokenValidDays: 365,
  badge: '',
  perksText: '',
  featured: false,
  limit: 0,
  audience: 'all',
})

const modeLabel = computed(
  () =>
    ({
      disabled: '免费运营（关闭购买）',
      manual: '人工交易',
      sandbox: '沙箱（仅本地/测试）',
      wechat: '微信支付（适配器已接入，真实扣费关闭）',
      alipay: '支付宝（适配器已接入，真实扣费关闭）',
    })[mode.value] || mode.value,
)

async function load() {
  loading.value = true
  try {
    const [cfg, prod, ord, ref, fin] = await Promise.all([
      adminCommerceApi.config(),
      adminCommerceApi.products(),
      adminCommerceApi.orders(),
      adminCommerceApi.refunds(refundQuery(filter.value)),
      adminCommerceApi.finance(),
    ])
    config.value = cfg
    mode.value = cfg.payment_mode
    products.value = prod
    orders.value = ord
    refunds.value = ref
    hasMore.value = ref.length === 100
    finance.value = fin
  } catch (e) {
    toast(e.message)
  } finally {
    loading.value = false
  }
}

async function saveMode() {
  saving.value = true
  try {
    await adminCommerceApi.setConfig(mode.value)
    toast('支付模式已保存')
    await load()
  } catch (e) {
    toast(e.message)
  } finally {
    saving.value = false
  }
}

async function toggle(product) {
  try {
    await adminCommerceApi.patchProduct(product.sku, { active: !product.active })
    await load()
  } catch (e) {
    toast(e.message)
  }
}

async function addProduct() {
  const p = newProduct.value
  const price = Math.round(Number(p.priceYuan) * 100)
  const original = p.originalPriceYuan ? Math.round(Number(p.originalPriceYuan) * 100) : 0
  const units = Number(p.tokenUnits)
  const days = Number(p.days)
  if (!p.sku.trim() || !p.title.trim() || !Number.isFinite(price) || price < 0) {
    toast('请填写 SKU、名称和合法价格')
    return
  }
  if (p.kind === 'token' && (!Number.isInteger(units) || units <= 0)) {
    toast('Token 额度必须为正整数')
    return
  }
  if (p.kind === 'membership' && (!Number.isInteger(days) || days <= 0)) {
    toast('会员天数必须为正整数')
    return
  }
  saving.value = true
  try {
    await adminCommerceApi.createProduct({
      sku: p.sku.trim(),
      kind: p.kind,
      title: p.title.trim(),
      description: '',
      price_cents: price,
      original_price_cents: original,
      days: p.kind === 'membership' ? days : 0,
      token_units: p.kind === 'token' ? units : 0,
      token_valid_days: Number(p.tokenValidDays) || 365,
      badge: p.badge.trim(),
      perks: p.perksText
        .split(/[\n,，]/)
        .map((v) => v.trim())
        .filter(Boolean),
      featured: p.featured,
      purchase_limit_per_user: Number(p.limit) || 0,
      audience: p.audience,
    })
    newProduct.value = {
      sku: '',
      kind: 'membership',
      title: '',
      priceYuan: '',
      originalPriceYuan: '',
      days: 30,
      tokenUnits: '',
      tokenValidDays: 365,
      badge: '',
      perksText: '',
      featured: false,
      limit: 0,
      audience: 'all',
    }
    toast('商品已创建')
    await load()
  } catch (e) {
    toast(e.message)
  } finally {
    saving.value = false
  }
}

const evidenceLabels = {
  missing: '缺少原订单会员期凭据，请核对历史履约单',
  mismatch: '账号或履约记录不符，请人工核对',
  changed: '会员期已变化，请核对后续续期或调整',
  expired: '原会员期已到期，请人工核对',
  reversed: '原会员期已冲正',
}
const ledgerLabels = {
  missing: '缺少原单实收或权益流水，请核对历史账目',
  mismatch: '原单流水重复或金额、权益不符，请人工对账',
}
function needsEvidence(r) {
  return Boolean(evidenceLabels[r.membership_evidence] || ledgerLabels[r.ledger_evidence])
}

function refundMessage(r) {
  if (r.benefit_reconciliation_pending) return '渠道已退款，原权益待核对'
  if (r.status === 'success') return '退款已确认，原权益已收回'
  if (r.status === 'rejected') return '退款已驳回'
  if (r.status === 'failed') return '渠道退款失败，请人工核对'
  return '渠道退款处理中，稍后同步结果'
}

async function review(refund, decision) {
  try {
    const result = await adminCommerceApi.reviewRefund(refund.refund_no, decision, '后台审核')
    toast(refundMessage(result))
  } catch (e) {
    toast(e.message)
  } finally {
    await load()
  }
}

async function syncRefund(refund) {
  try {
    const result = await adminCommerceApi.syncRefund(refund.refund_no)
    toast(refundMessage(result))
    await load()
  } catch (e) {
    toast(e.message)
  }
}

function fmt(cents) {
  return `¥${(Number(cents || 0) / 100).toFixed(2)}`
}

onMounted(load)
</script>

<template>
  <div class="ub-studio">
    <div class="nav">
      <button aria-label="返回" class="back" @click="router.push('/admin')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">商业化与财务</div>
    </div>

    <div class="page">
      <div v-if="loading" class="empty">读取商业化数据中…</div>
      <template v-else>
        <div class="card">
          <div class="section-title"><CircleDollarSign :size="18" />支付模式</div>
          <p class="hint">
            默认人工交易：用户创建人工订单并联系官方客服，管理员确认实际收款后履约。
            沙箱只在非生产环境可用；微信/支付宝需要真实商户凭证与适配器联调。
          </p>
          <div class="inline">
            <router-link class="ghost small" to="/admin/contacts">运营联系方式</router-link>
            <router-link class="ghost small" to="/admin/manual-orders">人工订单审核</router-link>
          </div>
          <div class="inline">
            <select v-model="mode">
              <option value="disabled">免费运营（关闭购买）</option>
              <option value="manual">人工交易（默认）</option>
              <option value="sandbox">沙箱（仅本地/测试）</option>
              <option value="wechat">微信支付</option>
              <option value="alipay">支付宝</option>
            </select>
            <button class="primary small" :disabled="saving" @click="saveMode">保存</button>
          </div>
          <p class="hint">
            当前：{{ modeLabel }}。在线总开关
            <b>{{ config.online_enabled ? '已开启' : '关闭中' }}</b>；微信凭证
            {{ config.wechat_configured ? '已配置' : '未配置' }}，支付宝凭证
            {{
              config.alipay_configured ? '已配置' : '未配置'
            }}。未配置凭证或总开关关闭时，用户端仍不可在线支付。
          </p>
        </div>

        <div v-if="finance" class="metrics">
          <div class="metric">
            <span>订单</span><b>{{ finance.orders }}</b>
          </div>
          <div class="metric">
            <span>已履约</span><b>{{ finance.fulfilled }}</b>
          </div>
          <div class="metric">
            <span>实收</span><b>{{ fmt(finance.paid_cents) }}</b>
          </div>
          <div class="metric">
            <span>退款</span><b>{{ fmt(finance.refunded_cents) }}</b>
          </div>
          <div class="metric wide">
            <span>净额</span><b>{{ fmt(finance.net_cents) }}</b>
          </div>
        </div>
        <p v-if="finance?.unconfirmed_over_7_days?.count" class="hint">
          渠道待确认满 7 天的退款有 {{ finance.unconfirmed_over_7_days.count }} 笔共 {{ fmt(finance.unconfirmed_over_7_days.amount_cents) }}，未从净额扣除。请在退款列表查原单。
        </p>
        <p v-if="finance?.pending_reconciliation_cents" class="hint">
          退款中有 {{ fmt(finance.pending_reconciliation_cents) }} 已由渠道确认，原权益待核对。已计入净额。
        </p>
        <p v-if="finance" class="hint">
          {{ finance.note }} 在线订单 {{ finance.online_orders }} / 人工订单
          {{ finance.manual_orders }}；在线实收 {{ fmt(finance.online_paid_cents) }}，人工实收
          {{ fmt(finance.manual_paid_cents) }}。人工优惠或赠送不计入现金收入。
        </p>

        <div class="card">
          <div class="section-title"><PackagePlus :size="18" />商品</div>
          <div v-for="p in products" :key="p.sku" class="row">
            <div>
              <div class="title">{{ p.title }}</div>
              <div class="sub">{{ p.sku }} · {{ p.kind }} · {{ fmt(p.price_cents) }}</div>
            </div>
            <button class="ghost small" @click="toggle(p)">
              {{ p.active ? '下架' : '上架' }}
            </button>
          </div>
          <div class="divider" />
          <div class="sub-title">新增会员 / Token 商品</div>
          <div class="grid2">
            <select v-model="newProduct.kind">
              <option value="membership">会员套餐</option>
              <option value="token">Token 商品</option>
            </select>
            <input v-model="newProduct.sku" placeholder="SKU，如 vip_annual" />
            <input v-model="newProduct.title" placeholder="商品名称" />
            <input v-model="newProduct.priceYuan" type="number" min="0" placeholder="售价（元）" />
            <input
              v-model="newProduct.originalPriceYuan"
              type="number"
              min="0"
              placeholder="原价（元，可选）"
            />
            <input
              v-if="newProduct.kind === 'membership'"
              v-model="newProduct.days"
              type="number"
              min="1"
              placeholder="会员天数"
            />
            <input
              v-else
              v-model="newProduct.tokenUnits"
              type="number"
              min="1"
              placeholder="Token 额度"
            />
            <input
              v-model="newProduct.tokenValidDays"
              type="number"
              min="1"
              placeholder="赠送额度有效天数"
              aria-label="赠送额度有效天数"
            />
            <input v-model="newProduct.badge" placeholder="推荐标签，如 最超值" />
            <input
              v-model="newProduct.limit"
              type="number"
              min="0"
              placeholder="每人限购（0 不限）"
            />
            <select v-model="newProduct.audience">
              <option value="all">全部用户</option>
              <option value="new_user">新用户</option>
              <option value="existing_user">老用户</option>
            </select>
          </div>
          <input
            v-model="newProduct.perksText"
            class="perks-input"
            placeholder="权益说明，用逗号或换行分隔"
          />
          <p v-if="newProduct.kind === 'token'" class="muted">
            购买额度无固定到期日。赠送额度自发放起有效 {{ newProduct.tokenValidDays || 365 }} 天。
          </p>
          <label class="check-line">
            <input v-model="newProduct.featured" type="checkbox" />设为推荐套餐
          </label>
          <button class="primary small" :disabled="saving" @click="addProduct">创建商品</button>
        </div>

        <div class="card">
          <div class="section-title"><ReceiptText :size="18" />订单</div>
          <div v-if="!orders.length" class="empty small">暂无订单</div>
          <div v-for="o in orders" :key="o.order_no" class="row">
            <div>
              <div class="title">{{ o.product.title }} · {{ fmt(o.amount_cents) }}</div>
              <div class="sub">
                {{ o.order_no }} · {{ o.status }} · {{ o.created_at?.slice(0, 10) }}
              </div>
            </div>
            <span class="badge">{{ o.fulfillment_status }}</span>
          </div>
        </div>

        <div class="card">
          <div class="section-title"><RotateCcw :size="18" />退款</div>
          <button class="ghost small" :disabled="loadingRefunds" @click="listRefunds(differencesOnly ? 'all' : 'difference')">
            {{ differencesOnly ? '查看全部退款' : '仅看待核对权益' }}
          </button>
          <button class="ghost small" :disabled="loadingRefunds" @click="listRefunds(filter === 'waiting' ? 'all' : 'waiting')">
            {{ filter === 'waiting' ? '查看全部退款' : '渠道待确认满 7 天' }}
          </button>
          <div v-if="filter === 'waiting'" class="sub">仅核对原退款单，无回执时请勿再次发款。</div>
          <div v-if="!refunds.length" class="empty small">
            {{ differencesOnly ? '没有待核对的权益差异' : filter === 'waiting' ? '没有符合条件的未决退款' : '暂无退款申请' }}
          </div>
          <div v-for="r in refunds" :key="r.refund_no" class="row">
            <div>
              <div class="title">{{ fmt(r.amount_cents) }} · {{ r.reason }}</div>
              <div v-if="evidenceLabels[r.membership_evidence] && !['success', 'rejected'].includes(r.status)" class="sub">
                {{ evidenceLabels[r.membership_evidence] }}
              </div>
              <div v-if="ledgerLabels[r.ledger_evidence]" class="sub">
                {{ ledgerLabels[r.ledger_evidence] }}
              </div>
              <div v-if="filter === 'waiting'" class="sub">原订单 {{ r.order_no }} · 自 {{ (r.reviewed_at || r.created_at)?.slice(0,10) }} 起待确认</div>
              <div v-if="r.benefit_reconciliation_pending" class="sub">
                {{ r.refund_no }} · {{ refundMessage(r) }}<br />
                原订单 {{ r.order_no }} · 核对时不会再次发起退款
              </div>
              <div v-else class="sub">{{ r.refund_no }} ·
                {{ r.status === 'processing' && !r.provider_refund_no ? '退款结果待核对，请同步原单' : r.status }}</div>
            </div>
            <div v-if="r.benefit_reconciliation_pending" class="actions">
              <button class="primary small" :disabled="loadingRefunds" @click="syncRefund(r)">
                重新核对原权益
              </button>
            </div>
            <div v-else-if="r.status === 'requested'" class="actions">
              <button class="primary small" :disabled="needsEvidence(r)" @click="review(r, 'approve')">通过</button>
              <button class="ghost small" @click="review(r, 'reject')">驳回</button>
            </div>
            <div v-else-if="['processing', 'failed'].includes(r.status)" class="actions">
              <button class="primary small" @click="syncRefund(r)">同步渠道结果</button>
              <button
                v-if="r.status === 'failed' && !needsEvidence(r)"
                class="ghost small"
                @click="review(r, 'approve')"
              >
                重试退款
              </button>
            </div>
          </div>
          <button v-if="hasMore" class="ghost small" :disabled="loadingRefunds" @click="listRefunds(filter, true)">
            加载更多退款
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
.section-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 800;
  margin-bottom: 8px;
}
.sub-title {
  font-weight: 700;
  margin: 8px 0;
}
.hint {
  font-size: 12px;
  line-height: 1.7;
  color: var(--faint);
}
.inline {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}
select,
input {
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 10px;
  font: inherit;
  background: #fff;
  min-width: 0;
}
.primary,
.ghost {
  border: none;
  border-radius: 9px;
  padding: 9px 14px;
  font-weight: 700;
  cursor: pointer;
}
.primary {
  color: #fff;
  background: #4f46e5;
}
.ghost {
  color: #4f46e5;
  background: #eef2ff;
}
.small {
  padding: 7px 11px;
  font-size: 12px;
}
button:disabled {
  opacity: 0.55;
}
.metrics {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8px;
}
.metric {
  background: #fff;
  border-radius: 14px;
  padding: 12px;
  box-shadow: var(--shadow-soft);
  display: grid;
  gap: 4px;
  font-size: 12px;
  color: var(--faint);
}
.metric b {
  font-size: 16px;
  color: var(--text);
}
.metric.wide {
  grid-column: span 4;
}
.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 0;
  border-bottom: 1px solid var(--line);
}
.row:last-child {
  border-bottom: none;
}
.title {
  font-size: 13px;
  font-weight: 700;
}
.sub {
  font-size: 11px;
  color: var(--faint);
  margin-top: 3px;
}
.badge {
  font-size: 11px;
  padding: 4px 8px;
  border-radius: 999px;
  background: #f1f5f9;
  color: var(--sub);
}
.actions {
  display: flex;
  gap: 6px;
}
.grid2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}
.perks-input {
  width: 100%;
  box-sizing: border-box;
  margin-top: 8px;
}
.check-line {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 8px;
  font-size: 12px;
  color: var(--sub);
}
.divider {
  height: 1px;
  background: var(--line);
  margin: 8px 0;
}
.empty {
  padding: 48px 12px;
  text-align: center;
  color: var(--faint);
}
.empty.small {
  padding: 16px;
  font-size: 12px;
}
</style>

<style scoped>
.ub-studio{min-width:0;}.ub-studio .card{border:1px solid var(--line);border-radius:15px;}.ub-studio :is(button,input,select,textarea,a):focus-visible{outline:2px solid var(--primary,#2866d2);outline-offset:3px;}.ub-studio :is(.primary,.ghost,.danger,.btn-primary,.btn-outline){min-height:38px;transition:background-color .18s,border-color .18s;}.ub-studio :is(.actions,.end,.row-actions){gap:8px;flex-wrap:wrap;}.ub-studio :is(.form,.form-grid,.grid,.grid2)>*{min-width:0;}@media(max-width:520px){.ub-studio :is(input:not([type=checkbox]):not([type=radio]):not([type=color]):not([type=range]),select,textarea){font-size:16px;max-width:100%;}.ub-studio .card{padding-inline:12px;}}@media(prefers-reduced-motion:reduce){.ub-studio :where(*,*::before,*::after){animation:none!important;transition:none!important;}}
.ub-studio .metrics{gap:10px;}.ub-studio .metric{border-radius:12px;border:1px solid var(--line);font-variant-numeric:tabular-nums;}.ub-studio .row{gap:10px;padding-block:12px;}.ub-studio .title,.ub-studio .sub{overflow-wrap:anywhere;}.ub-studio .check-line{min-height:36px;}.ub-studio .perks-input{min-height:72px;}.ub-studio .inline{gap:8px;flex-wrap:wrap;}
</style>
