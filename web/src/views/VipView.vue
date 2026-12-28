<script setup>
import CampaignStrip from '../components/CampaignStrip.vue'
import { ref, computed, onMounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowLeft,
  Crown,
  ShieldCheck,
  Sparkles,
  Ticket,
  ChevronRight,
  Check,
  ReceiptText,
} from 'lucide-vue-next'
import { useAuthStore } from '../stores/auth'
import { commerceApi, marketingApi, vipApi } from '../api'
import OperationContacts from '../components/OperationContacts.vue'
import { fmtDate } from '../utils/time'
import { useToast } from '../composables/useToast'

const router = useRouter()
const auth = useAuthStore()
const { toast } = useToast()

const status = ref(null)
const plans = ref([])
const commerce = ref({
  items: [],
  purchasable: false,
  manual_purchasable: false,
  payment_mode: 'manual',
})
const loading = ref(true)
const buying = ref('')
const couponCode = ref('')
const coupons = ref([])
const activeDiscountCoupons = computed(() =>
  coupons.value.filter((item) => item.kind === 'discount' && item.status === 'active'),
)

const unavailableDiscountCoupons = computed(() =>
  coupons.value.filter((item) => item.kind === 'discount' && item.status === 'unavailable'),
)

const checkout = ref(null)
const uncertain = ref(false)
const unavailable = ref(false)
const canBuy = computed(
  () => auth.user && (commerce.value.purchasable || commerce.value.manual_purchasable),
)
const money = (cents) => '¥' + (cents / 100).toFixed(2)
function couponDiscountText(coupon) {
  const value = coupon.value || {}
  return [
    value.min_amount_cents && `满 ${money(value.min_amount_cents)}`,
    `减免 ${value.percent_off}%`,
    value.max_discount_cents && `最多减 ${money(value.max_discount_cents)}`,
  ]
    .filter(Boolean)
    .join('，')
}
function benefit(p) {
  return p.kind === 'token'
    ? `${p.token_units} 点 AI 额度 · 有效期 ${p.token_valid_days} 天`
    : `有效期 ${p.days} 天 · 到期不自动续费`
}
const products = computed(() =>
  unavailable.value
    ? plans.value.map((p) => ({ ...p, sku: p.key, title: p.label }))
    : commerce.value.items,
)
const channels = {
  manual: '联系官方客服付款，核实后开通',
  sandbox: '仅供测试，不会实际扣款',
  wechat: '提交后使用微信支付',
  alipay: '提交后使用支付宝付款',
}
async function preview(plan) {
  if (!canBuy.value || buying.value || checkout.value) return
  buying.value = plan.sku
  const owner = auth.user.id
  try {
    const quote = await commerceApi.quote(plan.sku, couponCode.value.trim())
    checkout.value = {
      ...quote,
      owner,
      key:
        globalThis.crypto?.randomUUID?.() ||
        `buy-${Date.now()}-${Math.random().toString(36).slice(2)}`,
    }
    await nextTick()
    document.getElementById('order-review')?.focus()
  } catch (e) {
    toast(e.message)
  } finally {
    buying.value = ''
  }
}

async function submit() {
  if (buying.value || !checkout.value) return
  const {
    owner,
    product: { sku },
    key,
    confirmation,
  } = checkout.value
  if (auth.user?.id !== owner) {
    checkout.value = null
    return toast('账号已切换，请重新选择')
  }
  const manual = confirmation.payment_mode === 'manual'
  buying.value = sku
  try {
    const order = manual
      ? await commerceApi.createManualOrder(sku, key, '', confirmation.coupon_code, confirmation)
      : await commerceApi.createOrder(sku, key, confirmation.coupon_code, confirmation)
    await router.push(`/${manual ? 'manual-orders' : 'orders'}/${order.order_no}`)
  } catch (e) {
    if (e.status >= 400 && e.status < 500 && e.status !== 408) {
      checkout.value = null
      uncertain.value = false
      toast(e.message)
      await load()
    } else {
      uncertain.value = true
    }
  } finally {
    buying.value = ''
  }
}

const isVip = computed(() => status.value?.is_vip || false)
const untilText = computed(() => (status.value?.vip_until ? fmtDate(status.value.vip_until) : ''))

const benefits = [
  {
    icon: Sparkles,
    title: 'AI 问答权限',
    sub: '可用额度和当日用量可在 AI 问答中查看',
  },
  { icon: ShieldCheck, title: '功能申请免审核', sub: '免人工审批，功能以站点开放状态为准' },
  { icon: Crown, title: 'VIP 专属标识', sub: '个人中心展示会员身份' },
  {
    icon: Ticket,
    title: '资料区权益',
    sub: '发布网盘资料，查看完整链接与提取码；精品资料需 VIP 查看',
  },
]

async function load() {
  try {
    try {
      commerce.value = await commerceApi.products()
      unavailable.value = false
    } catch {
      commerce.value = { items: [] }
      unavailable.value = true
      plans.value = await vipApi.plans()
    }
    status.value = await vipApi.status()
    if (auth.user) {
      try {
        coupons.value = await marketingApi.coupons()
        const state = window.history.state
        if (state?.selectedCouponId != null) {
          const selected = activeDiscountCoupons.value.find((c) => c.id === state.selectedCouponId)
          window.history.replaceState({ ...state, selectedCouponId: null }, '')
          if (selected) couponCode.value = selected.code
          else toast('这张券暂不可用，请重新选择')
        }
      } catch {
        coupons.value = []
      }
    }
    if (auth.user && status.value) {
      auth.setUser({
        ...auth.user,
        is_vip: status.value.is_vip,
        vip_until: status.value.vip_until,
        vip_permanent: status.value.vip_permanent,
      })
    }
  } catch (e) {
    toast(e.message)
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="ub-r2">
    <div class="nav">
      <button class="back" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div class="nav-title">会员中心</div>
    </div>

    <div class="page">
      <CampaignStrip placement="vip" />
      <!-- 会员卡 -->
      <div class="vip-hero">
        <div class="vh-top">
          <span>你好，{{ auth.user?.nickname || '研友' }}</span>
          <span class="vh-badge"><Crown :size="13" />研时 VIP</span>
        </div>
        <div class="vh-state">
          <template v-if="loading">读取中…</template>
          <template v-else-if="status?.legacy_permanent">VIP · 历史永久权益</template>
          <template v-else-if="isVip"
            >VIP 有效期至 {{ untilText }} · 剩余 {{ status.days_left }} 天</template
          >
          <template v-else>尚未开通 VIP</template>
        </div>
        <div v-if="status?.legacy_permanent" class="vh-legacy">
          账号记录为历史永久 VIP；当前权益按站点会员状态使用，如需续期可使用邀请码。
        </div>
        <div class="vh-actions">
          <button class="btn btn-accent" @click="router.push('/vip/redeem')">
            <Ticket :size="17" />{{ isVip ? '邀请码续期' : '邀请码开通' }}
          </button>
          <button class="btn btn-ghost btn-sm" @click="router.push('/orders')">
            <ReceiptText :size="15" />在线订单
          </button>
          <button class="btn btn-ghost btn-sm" @click="router.push('/manual-orders')">
            <ReceiptText :size="15" />人工订单
          </button>
          <button class="btn btn-ghost btn-sm" @click="router.push('/requests')">
            功能申请<ChevronRight :size="15" />
          </button>
        </div>
      </div>

      <div v-if="canBuy && !checkout" class="card coupon-box">
        <div class="coupon-head">
          <span><Ticket :size="17" /> 折扣券</span>
          <small>下单时才占用，取消后可再次使用</small>
        </div>
        <div class="coupon-input-row">
          <input
            v-model="couponCode"
            :disabled="!!buying"
            aria-label="折扣券代码"
            maxlength="32"
            placeholder="输入折扣券代码（可不填）"
          />
          <button
            v-if="couponCode"
            :disabled="!!buying"
            class="btn btn-ghost btn-sm"
            @click="couponCode = ''"
          >
            不使用
          </button>
        </div>
        <div v-if="activeDiscountCoupons.length" class="coupon-chips">
          <button
            v-for="coupon in activeDiscountCoupons"
            :key="coupon.code"
            type="button"
            :disabled="!!buying"
            :class="{ active: couponCode === coupon.code }"
            @click="couponCode = coupon.code"
          >
            {{ coupon.code }} · {{ couponDiscountText(coupon) }}
          </button>
        </div>
        <p v-else class="coupon-empty">暂无可用折扣券，可在活动中心领取。</p>
        <p v-for="coupon in unavailableDiscountCoupons" :key="coupon.code" class="coupon-empty">
          {{ coupon.code }} · {{ coupon.unavailable_reason || '暂不可用，请联系管理员' }}
        </p>
      </div>

      <section
        v-if="checkout"
        id="order-review"
        tabindex="-1"
        class="card review"
        aria-label="确认订单"
      >
        <h3>确认订单</h3>
        <strong>{{ checkout.product.title }}</strong>
        <div class="benefit-sub">{{ benefit(checkout.product) }}</div>
        <div class="summary">
          <span>商品金额</span>{{ money(checkout.confirmation.price_cents) }}
        </div>
        <div v-if="checkout.confirmation.discount_cents" class="summary">
          <span>优惠券 · {{ checkout.confirmation.coupon_code }}</span
          >−{{ money(checkout.confirmation.discount_cents) }}
        </div>
        <strong class="summary due"
          ><span>需支付</span>{{ money(checkout.confirmation.amount_cents) }}</strong
        >
        <p>{{ channels[checkout.confirmation.payment_mode] }}</p>
        <p v-if="uncertain" role="alert">还没收到提交结果。可用原订单重试，或从上方查看订单。</p>
        <div class="review-actions">
          <button
            v-if="!uncertain"
            class="btn btn-ghost"
            :disabled="!!buying"
            @click="checkout = null"
          >
            返回修改
          </button>
          <button class="btn btn-primary" :disabled="!!buying" @click="submit">
            {{ buying ? '提交中…' : uncertain ? '重试原订单' : '确认下单' }}
          </button>
        </div>
      </section>
      <template v-else>
        <div class="section-title">会员与 AI 额度</div>
        <div class="card plan-card">
          <p v-if="!products.length && !loading" class="plan-note">暂无在售商品</p>
          <div v-for="p in products" :key="p.sku" class="benefit-row">
            <span class="benefit-ic"
              ><Sparkles v-if="p.kind === 'token'" :size="18" /><Crown v-else :size="18"
            /></span>
            <div class="benefit-main">
              <div class="benefit-title">
                {{ p.title }} · ¥{{ p.price_cny }}
                <em v-if="p.badge || p.featured" class="plan-badge">{{ p.badge || '推荐' }}</em>
              </div>
              <div class="benefit-sub">
                {{ benefit(p) }}
                <template v-if="p.original_price_cny"> · 原价 ¥{{ p.original_price_cny }}</template>
                <template v-if="p.purchase_limit_per_user">
                  · 每人限购 {{ p.purchase_limit_per_user }} 次</template
                >
                <template v-if="p.audience === 'new_user'"> · 仅限新用户</template>
                <template v-if="p.audience === 'existing_user'"> · 仅限老用户</template>
              </div>
              <div
                v-if="
                  p.description && p.description !== '有效期 ' + p.days + ' 天，到期不自动续费。'
                "
                class="benefit-sub"
              >
                {{ p.description }}
              </div>
              <div v-if="p.perks?.length" class="plan-perks">
                <span v-for="(perk, index) in p.perks" :key="index">{{ perk }}</span>
              </div>
            </div>
            <button v-if="canBuy" class="buy-btn" :disabled="!!buying" @click="preview(p)">
              {{ buying === p.sku ? '计算中…' : '看实付' }}
            </button>
            <span v-else class="plan-closed">暂未开放</span>
          </div>
          <p v-if="unavailable" class="plan-note">
            商品暂时无法加载，当前套餐展示价仅供参考。可使用邀请码开通会员。
          </p>
          <p v-else-if="canBuy" class="plan-note">先看实付金额，再决定是否下单。</p>
        </div>
      </template>

      <OperationContacts
        v-if="commerce.manual_purchasable"
        :placement="checkout?.product.kind === 'token' ? 'token' : 'vip'"
        :key="checkout?.product.kind"
        title="人工购买联系方式"
      />

      <!-- 权益 -->
      <div class="section-title">专属权益</div>
      <div class="card benefit-card">
        <div v-for="b in benefits" :key="b.title" class="benefit-row">
          <span class="benefit-ic"><component :is="b.icon" :size="18" /></span>
          <div class="benefit-main">
            <div class="benefit-title">{{ b.title }}</div>
            <div class="benefit-sub">{{ b.sub }}</div>
          </div>
          <Check :size="16" class="benefit-check" />
        </div>
      </div>

      <div class="tip-card">
        <Ticket :size="17" />
        <span>邀请码由管理员发放，一次性核销；每枚邀请码包含的会员天数以管理员设置为准。</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.review {
  display: grid;
  gap: 12px;
  line-height: 1.55;
  padding: 18px;
  scroll-margin-top: 80px;
}
.summary,
.review-actions {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: center;
}
.due {
  font-size: 18px;
  color: var(--primary);
  padding-top: 12px;
  border-top: 1px solid var(--line);
}
.review p {
  font-size: 13px;
  color: var(--sub);
}
.review,
.benefit-main,
.coupon-chips button {
  overflow-wrap: anywhere;
}
.buy-btn {
  flex-shrink: 0;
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
.vip-hero {
  position: relative;
  border-radius: 22px;
  padding: 20px 18px 18px;
  color: #fff;
  background: linear-gradient(150deg, #4f46e5, #312e81 70%);
  box-shadow: var(--shadow);
  overflow: hidden;
}
.vip-hero::after {
  content: 'VIP';
  position: absolute;
  right: -6px;
  bottom: -22px;
  font-size: 92px;
  font-weight: 900;
  letter-spacing: -4px;
  color: rgba(240, 168, 48, 0.14);
  pointer-events: none;
}
.vh-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 14px;
  color: rgba(255, 255, 255, 0.78);
}
.vh-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  font-weight: 700;
  color: #3a2700;
  background: linear-gradient(120deg, #fcd34d, #f59e0b);
  padding: 4px 8px;
  border-radius: 999px;
}
.vh-state {
  position: relative;
  margin-top: 10px;
  font-size: 16px;
  font-weight: 800;
  letter-spacing: 0.3px;
  line-height: 1.45;
}
.vh-actions {
  position: relative;
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 18px;
  flex-wrap: wrap;
}
.vh-actions .btn-ghost {
  background: rgba(255, 255, 255, 0.14);
  color: rgba(255, 255, 255, 0.86);
}
.vh-actions .btn-sm {
  padding: 10px 14px;
}
.benefit-card {
  padding: 4px 16px;
}
.plan-card {
  padding: 4px 16px;
}
.coupon-box {
  margin-bottom: 14px;
  display: grid;
  gap: 9px;
}
.coupon-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.coupon-head span {
  display: flex;
  align-items: center;
  gap: 6px;
  font-weight: 750;
}
.coupon-head small,
.coupon-empty {
  color: var(--faint);
  font-size: 12px;
}
.coupon-input-row {
  display: flex;
  align-items: center;
  gap: 10px;
}
.coupon-input-row input {
  flex: 1;
  min-width: 0;
  padding: 10px 12px;
  border-radius: 10px;
  border: 1px solid var(--line);
  background: var(--bg);
  color: var(--text);
}
.coupon-picked {
  color: var(--primary);
  font-size: 12px;
  font-weight: 700;
  white-space: nowrap;
}
.coupon-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.coupon-chips button {
  border: 1px solid var(--line);
  background: var(--bg);
  color: var(--text);
  border-radius: 999px;
  padding: 6px 10px;
  font-size: 12px;
  cursor: pointer;
}
.coupon-chips button.active {
  border-color: var(--primary);
  color: var(--primary);
  background: color-mix(in srgb, var(--primary) 8%, transparent);
}
.buy-btn {
  border: none;
  border-radius: 999px;
  padding: 8px 14px;
  font-size: 13px;
  font-weight: 700;
  color: #fff;
  background: linear-gradient(120deg, #f59e0b, #d97706);
  cursor: pointer;
}
.buy-btn:disabled {
  opacity: 0.55;
  cursor: wait;
}
.plan-badge {
  font-style: normal;
  font-size: 11px;
  margin-left: 6px;
  padding: 1px 6px;
  border-radius: 999px;
  color: var(--accent, #7c3aed);
  background: color-mix(in srgb, var(--accent, #7c3aed) 12%, transparent);
}
.plan-perks {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 5px;
}
.plan-perks span {
  font-size: 11px;
  color: var(--muted, #6b7280);
  border: 1px solid var(--line, #e5e7eb);
  border-radius: 999px;
  padding: 1px 6px;
}
.plan-closed {
  font-size: 12px;
  color: var(--faint);
  white-space: nowrap;
}
.plan-note {
  padding: 10px 0 12px;
  font-size: 12px;
  color: var(--faint);
  line-height: 1.7;
}
.vh-legacy {
  margin-top: 8px;
  font-size: 12px;
  line-height: 1.7;
  opacity: 0.85;
}
.benefit-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 0;
  border-bottom: 1px solid var(--line);
}
.benefit-row:last-child {
  border-bottom: none;
}
.benefit-ic {
  width: 38px;
  height: 38px;
  border-radius: 11px;
  background: #fff3df;
  color: var(--accent-deep);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.benefit-main {
  flex: 1;
  min-width: 0;
}
.benefit-title {
  font-size: 14px;
  font-weight: 700;
}
.benefit-sub {
  font-size: 12px;
  color: var(--faint);
  margin-top: 2px;
}
.benefit-check {
  color: var(--green);
  flex-shrink: 0;
}
.tip-card {
  margin-top: 14px;
  display: flex;
  align-items: flex-start;
  gap: 9px;
  padding: 13px 15px;
  border-radius: 14px;
  background: #eef3f9;
  color: var(--sub);
  font-size: 14px;
  line-height: 1.7;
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
.ub-r2 .vip-hero {
  border-radius: 18px;
  border: 1px solid var(--line);
}
.ub-r2 .vh-state {
  font-variant-numeric: tabular-nums;
  line-height: 1.5;
}
.ub-r2 .vh-actions {
  flex-wrap: wrap;
  gap: 8px;
}
.ub-r2 :is(.plan-card, .benefit-card) {
  border: 1px solid var(--line);
  border-radius: 15px;
}
.ub-r2 .benefit-main {
  min-width: 0;
}
.ub-r2 :is(.benefit-sub, .plan-perks) {
  line-height: 1.7;
}
.ub-r2 .buy-btn {
  min-height: 44px;
  transition: box-shadow 0.2s;
}
.ub-r2 .coupon-picked {
  animation: ub-local-in 0.25s both;
}
.ub-r2 .coupon-input-row {
  gap: 8px;
  flex-wrap: wrap;
}
.ub-r2 .plan-closed {
  line-height: 1.6;
}
</style>
