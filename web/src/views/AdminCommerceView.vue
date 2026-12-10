<script setup>
import './admin-unbound.css'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, CircleDollarSign, PackagePlus, ReceiptText, RotateCcw } from 'lucide-vue-next'
import { adminCommerceApi } from '../api'
import { useToast } from '../composables/useToast'

const router = useRouter()
const { toast } = useToast()
const loading = ref(true)
const config = ref(null)
const products = ref([])
const orders = ref([])
const refunds = ref([])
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
      adminCommerceApi.refunds(),
      adminCommerceApi.finance(),
    ])
    config.value = cfg
    mode.value = cfg.payment_mode
    products.value = prod
    orders.value = ord
    refunds.value = ref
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

async function review(refund, decision) {
  try {
    const result = await adminCommerceApi.reviewRefund(refund.refund_no, decision, '后台审核')
    if (decision === 'reject') toast('退款已驳回')
    else if (result.status === 'processing') toast('渠道退款处理中，稍后同步结果')
    else toast('退款已到账并收回权益')
    await load()
  } catch (e) {
    toast(e.message)
  }
}

async function syncRefund(refund) {
  try {
    const result = await adminCommerceApi.syncRefund(refund.refund_no)
    toast(
      result.status === 'success'
        ? '渠道退款已到账，权益已收回'
        : result.status === 'failed'
          ? '渠道退款失败，请人工核对'
          : '渠道仍在处理中',
    )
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
  <div class="ub-studio ub-page ub-admin">
    <div class="nav">
      <button class="back ub-icon-btn" @click="router.push('/admin')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">商业化与财务</div>
    </div>

    <div class="page">
      <div v-if="loading" class="ub-empty">读取商业化数据中…</div>
      <template v-else>
        <div class="ub-card">
          <div class="commerce-section-title ub-section-title"><CircleDollarSign :size="18" />支付模式</div>
          <p class="hint">
            默认人工交易：用户创建人工订单并联系官方客服，管理员确认实际收款后履约。
            沙箱只在非生产环境可用；微信/支付宝需要真实商户凭证与适配器联调。
          </p>
          <div class="inline">
            <router-link class="ghost small ub-btn ub-btn--ghost" to="/admin/contacts">运营联系方式</router-link>
            <router-link class="ghost small ub-btn ub-btn--ghost" to="/admin/manual-orders">人工订单审核</router-link>
          </div>
          <div class="inline">
            <select v-model="mode">
              <option value="disabled">免费运营（关闭购买）</option>
              <option value="manual">人工交易（默认）</option>
              <option value="sandbox">沙箱（仅本地/测试）</option>
              <option value="wechat">微信支付</option>
              <option value="alipay">支付宝</option>
            </select>
            <button class="primary small ub-btn ub-btn--primary" :disabled="saving" @click="saveMode">保存</button>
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
        <p v-if="finance" class="hint">
          {{ finance.note }} 在线订单 {{ finance.online_orders }} / 人工订单
          {{ finance.manual_orders }}；在线实收 {{ fmt(finance.online_paid_cents) }}，人工实收
          {{ fmt(finance.manual_paid_cents) }}。人工优惠或赠送不计入现金收入。
        </p>

        <div class="ub-card">
          <div class="commerce-section-title ub-section-title"><PackagePlus :size="18" />商品</div>
          <div v-for="p in products" :key="p.sku" class="row">
            <div>
              <div class="title">{{ p.title }}</div>
              <div class="meta-sub">{{ p.sku }} · {{ p.kind }} · {{ fmt(p.price_cents) }}</div>
            </div>
            <button class="ghost small ub-btn ub-btn--ghost" @click="toggle(p)">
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
              placeholder="Token 有效天数"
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
          <label class="check-line">
            <input v-model="newProduct.featured" type="checkbox" />设为推荐套餐
          </label>
          <button class="primary small ub-btn ub-btn--primary" :disabled="saving" @click="addProduct">创建商品</button>
        </div>

        <div class="ub-card">
          <div class="commerce-section-title ub-section-title"><ReceiptText :size="18" />订单</div>
          <div v-if="!orders.length" class="ub-empty small">暂无订单</div>
          <div v-for="o in orders" :key="o.order_no" class="row">
            <div>
              <div class="title">{{ o.product.title }} · {{ fmt(o.amount_cents) }}</div>
              <div class="meta-sub">
                {{ o.order_no }} · {{ o.status }} · {{ o.created_at?.slice(0, 10) }}
              </div>
            </div>
            <span class="ub-badge">{{ o.fulfillment_status }}</span>
          </div>
        </div>

        <div class="ub-card">
          <div class="commerce-section-title ub-section-title"><RotateCcw :size="18" />退款</div>
          <div v-if="!refunds.length" class="ub-empty small">暂无退款申请</div>
          <div v-for="r in refunds" :key="r.refund_no" class="row">
            <div>
              <div class="title">{{ fmt(r.amount_cents) }} · {{ r.reason }}</div>
              <div class="meta-sub">{{ r.refund_no }} · {{ r.status }}</div>
            </div>
            <div v-if="r.status === 'requested'" class="actions">
              <button class="primary small ub-btn ub-btn--primary" @click="review(r, 'approve')">通过</button>
              <button class="ghost small ub-btn ub-btn--ghost" @click="review(r, 'reject')">驳回</button>
            </div>
            <div v-else-if="['processing', 'failed'].includes(r.status)" class="actions">
              <button class="primary small ub-btn ub-btn--primary" @click="syncRefund(r)">同步渠道结果</button>
              <button
                v-if="r.status === 'failed'"
                class="ghost small ub-btn ub-btn--ghost"
                @click="review(r, 'approve')"
              >
                重试退款
              </button>
            </div>
          </div>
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
  background: var(--ub-surface);
  width: 36px;
  height: 36px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--ub-sub);
  cursor: pointer;
  box-shadow: var(--ub-shadow-card);
}
.nav-title {
  font-size: 17px;
  font-weight: var(--ub-weight-heading);
}
.page {
  padding: 10px 16px 36px;
  display: grid;
  gap: 12px;
}
.ub-card {
  background: var(--ub-surface);
  border-radius: 18px;
  padding: 16px;
  box-shadow: var(--ub-shadow-card);
}
.commerce-section-title {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: var(--ub-weight-heading);
  margin-bottom: 8px;
}
.sub-title {
  font-weight: var(--ub-weight-heading);
  margin: 8px 0;
}
.hint {
  font-size: 12px;
  line-height: 1.7;
  color: var(--ub-faint);
}
.inline {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}
select,
input {
  border: 1px solid var(--ub-border);
  border-radius: 10px;
  padding: 10px;
  font: inherit;
  background: var(--ub-surface);
  min-width: 0;
}
.primary,
.ghost {
  border: none;
  border-radius: 9px;
  padding: 9px 14px;
  font-weight: var(--ub-weight-heading);
  cursor: pointer;
}
.primary {
  color: #fff;
  background: var(--ub-blue);
}
.ghost {
  color: var(--ub-blue);
  background: var(--ub-blue-soft);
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
  background: var(--ub-surface);
  border-radius: 14px;
  padding: 12px;
  box-shadow: var(--ub-shadow-card);
  display: grid;
  gap: 4px;
  font-size: 12px;
  color: var(--ub-faint);
}
.metric b {
  font-size: 16px;
  color: var(--ub-ink);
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
  border-bottom: 1px solid var(--ub-border);
}
.row:last-child {
  border-bottom: none;
}
.title {
  font-size: 13px;
  font-weight: var(--ub-weight-heading);
}
.meta-sub {
  font-size: 11px;
  color: var(--ub-faint);
  margin-top: 3px;
}
.ub-badge {
  font-size: 11px;
  padding: 4px 8px;
  border-radius: 999px;
  background: var(--ub-field-soft);
  color: var(--ub-sub);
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
  color: var(--ub-sub);
}
.divider {
  height: 1px;
  background: var(--ub-border);
  margin: 8px 0;
}
.ub-empty {
  padding: 48px 12px;
  text-align: center;
  color: var(--ub-faint);
}
.ub-empty.small {
  padding: 16px;
  font-size: 12px;
}
</style>

<style scoped>
.ub-studio{min-width:0;}.ub-studio .ub-card{border:1px solid var(--ub-border);border-radius:15px;}.ub-studio :is(button,input,select,textarea,a):focus-visible{outline:2px solid var(--ub-blue);outline-offset:3px;}.ub-studio :is(.primary,.ghost,.danger,.ub-btn--primary,.ub-btn--secondary){min-height:38px;transition:background-color .18s,border-color .18s;}.ub-studio :is(.actions,.end,.row-actions){gap:8px;flex-wrap:wrap;}.ub-studio :is(.form,.form-grid,.grid,.grid2)>*{min-width:0;}@media(max-width:520px){.ub-studio :is(input:not([type=checkbox]):not([type=radio]):not([type=color]):not([type=range]),select,textarea){font-size:16px;max-width:100%;}.ub-studio .ub-card{padding-inline:12px;}}@media(prefers-reduced-motion:reduce){.ub-studio :where(*,*::before,*::after){animation:none!important;transition:none!important;}}
.ub-studio .metrics{gap:10px;}.ub-studio .metric{border-radius:12px;border:1px solid var(--ub-border);font-variant-numeric:tabular-nums;}.ub-studio .row{gap:10px;padding-block:12px;}.ub-studio .title,.ub-studio .sub{overflow-wrap:anywhere;}.ub-studio .check-line{min-height:36px;}.ub-studio .perks-input{min-height:72px;}.ub-studio .inline{gap:8px;flex-wrap:wrap;}
</style>
