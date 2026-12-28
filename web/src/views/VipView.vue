<script setup>
import CampaignStrip from '../components/CampaignStrip.vue'
import { ref, computed, onMounted } from 'vue'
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

function couponDiscountText(coupon) {
  const value = coupon.value || {}
  return `减免 ${Number(value.percent_off || 0)}%${
    value.max_discount_cents ? `，最高 ¥${(value.max_discount_cents / 100).toFixed(2)}` : ''
  }`
}
const membershipPlans = computed(() => {
  const items = commerce.value.items.filter((item) => item.kind === 'membership')
  if (items.length) {
    return items.map((item) => ({
      ...item,
      label: item.title.replace(/^研时 VIP /, ''),
    }))
  }
  return plans.value.map((plan) => ({ ...plan, sku: plan.key }))
})

async function buy(plan) {
  if ((!commerce.value.purchasable && !commerce.value.manual_purchasable) || buying.value) return
  buying.value = plan.sku
  try {
    const key = globalThis.crypto?.randomUUID?.() || `buy-${Date.now()}-${plan.sku}`
    if (commerce.value.manual_purchasable) {
      const order = await commerceApi.createManualOrder(plan.sku, key, '', couponCode.value)
      router.push(`/manual-orders/${order.order_no}`)
    } else {
      const order = await commerceApi.createOrder(plan.sku, key, couponCode.value)
      router.push(`/orders/${order.order_no}`)
    }
  } catch (e) {
    toast(e.message)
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
    sub: '免费每天少量次数，VIP 包月有效期内不限量，可查看当日用量',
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
    status.value = await vipApi.status()
    plans.value = await vipApi.plans()
    commerce.value = await commerceApi.products()
    if (auth.user) {
      try {
        coupons.value = await marketingApi.coupons()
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
    <CampaignStrip placement="vip"/>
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

      <div
        v-if="auth.user && (commerce.purchasable || commerce.manual_purchasable)"
        class="card coupon-box"
      >
        <div class="coupon-head">
          <span><Ticket :size="17" /> 折扣券</span>
          <small>下单锁定，取消订单释放，履约后核销</small>
        </div>
        <div class="coupon-input-row">
          <input v-model="couponCode" maxlength="32" placeholder="输入折扣券代码（可不填）" />
          <span v-if="couponCode" class="coupon-picked">已选 {{ couponCode }}</span>
        </div>
        <div v-if="activeDiscountCoupons.length" class="coupon-chips">
          <button
            v-for="coupon in activeDiscountCoupons"
            :key="coupon.code"
            type="button"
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

      <!-- 套餐：月/季/年三档，默认定价；暂未接支付网关，只展示 -->
      <div class="section-title">套餐 · 月 / 季 / 年</div>
      <div class="card plan-card">
        <div v-for="p in membershipPlans" :key="p.sku" class="benefit-row">
          <span class="benefit-ic"><Crown :size="18" /></span>
          <div class="benefit-main">
            <div class="benefit-title">
              {{ p.label }} · ¥{{ p.price_cny }}
              <em v-if="p.badge" class="plan-badge">{{ p.badge }}</em>
            </div>
            <div class="benefit-sub">
              有效期 {{ p.days }} 天 · 到期不自动续费
              <template v-if="p.original_price_cny"> · 原价 ¥{{ p.original_price_cny }}</template>
            </div>
            <div v-if="p.perks?.length" class="plan-perks">
              <span v-for="perk in p.perks" :key="perk">{{ perk }}</span>
            </div>
          </div>
          <button
            v-if="commerce.purchasable || commerce.manual_purchasable"
            class="buy-btn"
            :disabled="buying === p.sku"
            @click="buy(p)"
          >
            {{ buying === p.sku ? '创建中…' : commerce.manual_purchasable ? '人工购买' : '购买' }}
          </button>
          <span v-else class="plan-closed">暂未开放</span>
        </div>
        <div v-if="membershipPlans.length" class="plan-note">
          {{
            commerce.manual_purchasable
              ? '当前套餐展示价 · 使用邀请码；人工购买需联系官方客服，管理员确认收款后开通。'
              : commerce.purchasable
                ? '当前套餐展示价 · 使用邀请码可开通；支付结果以渠道回调为准，沙箱模式仅供本地验收。'
                : '当前套餐展示价 · 使用邀请码；在线购买暂未开放，不会静默扣费。'
          }}
        </div>
      </div>

      <OperationContacts placement="vip" title="人工购买联系方式" />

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
.ub-r2{min-width:0;}.ub-r2 :is(a,button,input,textarea,select,[tabindex]):focus-visible{outline:2px solid var(--primary,#2866d2);outline-offset:3px;}.ub-r2 .tnum{font-variant-numeric:tabular-nums;}@keyframes ub-local-in{from{opacity:.5;transform:translateY(4px)}to{opacity:1;transform:none}}@media(prefers-reduced-motion:reduce){.ub-r2 :where(*,*::before,*::after){animation:none!important;transition:none!important;}}
.ub-r2 .vip-hero{border-radius:18px;border:1px solid var(--line);}.ub-r2 .vh-state{font-variant-numeric:tabular-nums;line-height:1.5;}.ub-r2 .vh-actions{flex-wrap:wrap;gap:8px;}.ub-r2 :is(.plan-card,.benefit-card){border:1px solid var(--line);border-radius:15px;}.ub-r2 .benefit-main{min-width:0;}.ub-r2 :is(.benefit-sub,.plan-perks){line-height:1.7;}.ub-r2 .buy-btn{min-height:44px;transition:box-shadow .2s;}.ub-r2 .coupon-picked{animation:ub-local-in .25s both;}.ub-r2 .coupon-input-row{gap:8px;flex-wrap:wrap;}.ub-r2 .plan-closed{line-height:1.6;}
</style>
