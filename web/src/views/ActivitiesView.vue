<script setup>
import VerifiedAttachmentImage from '../components/VerifiedAttachmentImage.vue'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ArrowLeft, Gift, RefreshCw, Ticket, Trophy } from 'lucide-vue-next'
import { marketingApi } from '../api'
import { useToast } from '../composables/useToast'
import { campaignTerms, claimTerms, ticketExpired, ticketTerms } from '../utils/creditTerms'
import { fmtDateTime } from '../utils/time'

const now = ref(Date.now())
let timer
const router = useRouter()
const route = useRoute()
const requested = computed(() =>
  /^[1-9]\d{0,9}$/.test(String(route.query.campaign || '')) ? Number(route.query.campaign) : null,
)
let generation = 0
const { toast } = useToast()
const loading = ref(true)
const busy = ref(0)
const campaigns = ref([])
const claims = ref([])
const coupons = ref([])

const activeClaims = computed(() => claims.value.filter((item) => item.status !== 'revoked'))
const visibleCoupons = computed(() =>
  coupons.value.filter(
    (item) =>
      ['active', 'unavailable'].includes(item.status) ||
      (item.kind === 'token_units' && item.status === 'expired'),
  ),
)

function rewardText(campaign) {
  const value = campaign.reward_value || {}
  if (campaign.reward_type === 'membership_days' || campaign.reward_type === 'vip_trial') {
    return `会员 ${value.days || 1} 天`
  }
  if (campaign.reward_type === 'token_units') return `${value.units || 0} 点 AI 额度`
  if (campaign.reward_type === 'coupon' && value.kind === 'token_units')
    return `${value.units || 0} 点额度券`
  if (campaign.reward_type === 'coupon')
    return { discount: '折扣券', membership_days: '会员券' }[value.kind] || '优惠券'
  if (campaign.reward_type === 'feature') return '功能权益'
  return '人工发放'
}

function couponText(item) {
  if (item.status === 'unavailable') return item.unavailable_reason || '暂不可用，请联系管理员'
  if (item.kind === 'discount') {
    const percent = Number(item.value?.percent_off || 0)
    return `${percent}% 减免 · 确认订单前可看实付金额`
  }
  return item.kind === 'membership_days' ? '会员天数' : ticketTerms(item, now.value)
}

function statusText(status) {
  return (
    { pending: '待审核', granted: '已发放', rejected: '已驳回', revoked: '已撤销' }[status] ||
    status
  )
}

function idem(prefix) {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

async function load() {
  const sequence = ++generation
  loading.value = true
  try {
    const [c, cl, cp] = await Promise.all([
      requested.value
        ? marketingApi.campaigns('all', requested.value)
        : marketingApi.campaigns('activity'),
      marketingApi.claims(),
      marketingApi.coupons(),
    ])
    if (generation !== sequence) return
    campaigns.value = c
    claims.value = cl
    coupons.value = cp
  } catch (e) {
    toast(e.message)
  } finally {
    if (generation === sequence) loading.value = false
  }
}

async function claim(item) {
  if (busy.value) return
  busy.value = item.id
  try {
    const result = await marketingApi.claim(item.id, idem(`claim-${item.id}`), item.version)
    toast(
      result.status === 'granted'
        ? `领取成功，${claimTerms(result, Date.now()) || result.reward_snapshot?.coupon_code || rewardText(item)}`
        : '已提交，等待管理员审核',
    )
    await load()
  } catch (e) {
    toast(e.message)
    if (e.status === 409) await load()
  } finally {
    busy.value = 0
  }
}

async function redeem(item) {
  if (busy.value) return
  busy.value = item.id
  try {
    const result = await marketingApi.redeem(item.code)
    toast(result?.kind === 'token_units' ? ticketTerms(result, Date.now()) : '优惠券已兑换')
    await load()
  } catch (e) {
    toast(e.message)
    if (e.status === 409) await load()
  } finally {
    busy.value = 0
  }
}

async function openCta(item) {
  try {
    await marketingApi.event(item.id, 'click')
  } catch {
    // 点击埋点失败不阻断活动入口。
  }
  if (item.cta_url?.startsWith('/')) router.push(item.cta_url)
  else if (item.cta_url) window.open(item.cta_url, '_blank', 'noopener,noreferrer')
}

onMounted(() => {
  load()
  timer = setInterval(() => {
    now.value = Date.now()
  }, 1000)
})
onBeforeUnmount(() => clearInterval(timer))
watch(requested, () => {
  campaigns.value = []
  load()
})
</script>

<template>
  <div class="ub-r2">
    <div class="nav">
      <button class="back" @click="router.push('/me')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">活动中心</div>
      <button class="back" :disabled="loading" @click="load"><RefreshCw :size="18" /></button>
    </div>

    <div class="page">
      <div class="hero">
        <Trophy :size="26" />
        <div>
          <h2>研时活动中心</h2>
          <p>领取进度见下方，时间为本地时间。</p>
        </div>
      </div>

      <router-link v-if="requested" to="/activities">返回活动列表</router-link>
      <div v-if="loading" class="empty">读取中…</div>
      <div v-else-if="!campaigns.length" class="empty">
        <Gift :size="32" />
        <p>当前没有进行中的活动</p>
        <small>{{
          requested ? '活动可能已结束或不在你的参与范围内。' : '这里会显示对你开放的活动。'
        }}</small>
      </div>
      <div v-else class="campaign-list">
        <article v-for="item in campaigns" :key="item.id" class="card campaign">
          <VerifiedAttachmentImage
            v-if="item.banner_key"
            class="campaign-banner"
            :image-key="item.banner_key"
          />
          <div class="campaign-head">
            <VerifiedAttachmentImage
              v-if="item.cover_key"
              class="campaign-icon"
              :image-key="item.cover_key"
            >
              <div class="campaign-icon">{{ item.icon || '✦' }}</div>
            </VerifiedAttachmentImage>
            <div v-else class="campaign-icon">{{ item.icon || '✦' }}</div>
            <div>
              <div class="campaign-title">{{ item.title }}</div>
              <div class="campaign-sub">{{ item.subtitle || item.description }}</div>
            </div>
            <span class="reward">{{ rewardText(item) }}</span>
          </div>
          <p v-if="campaignTerms(item)" class="credit-terms">{{ campaignTerms(item) }}</p>
          <div class="campaign-meta">
            <span v-if="item.starts_at">活动开始 {{ fmtDateTime(item.starts_at) }}</span>
            <span v-if="item.ends_at">活动结束 {{ fmtDateTime(item.ends_at) }}</span>
            <span v-if="item.total_quota">限 {{ item.total_quota }} 份</span>
          </div>
          <div class="campaign-actions">
            <button
              v-if="item.eligible"
              class="primary"
              :disabled="busy === item.id"
              @click="claim(item)"
            >
              {{ busy === item.id ? '领取中…' : item.cta_label || '立即参与' }}
            </button>
            <button v-else class="ghost" disabled>{{ item.reason || '暂不可参与' }}</button>
            <button
              v-if="item.cta_url && item.cta_url !== '/activities'"
              class="ghost"
              @click="openCta(item)"
            >
              查看详情
            </button>
          </div>
        </article>
      </div>

      <section v-if="activeClaims.length" class="section">
        <h3>我的参与记录</h3>
        <div v-for="item in activeClaims" :key="item.claim_no" class="card row">
          <div>
            <strong>{{ item.reward_snapshot?.campaign_title || '活动奖励' }}</strong>
            <p v-if="claimTerms(item, now)" class="credit-terms">{{ claimTerms(item, now) }}</p>
            <p v-if="item.note">{{ item.note }}</p>
            <small>{{ item.claim_no }} · {{ fmtDateTime(item.created_at) }}</small>
          </div>
          <span :class="['chip', item.status]">{{ statusText(item.status) }}</span>
        </div>
      </section>

      <section v-if="visibleCoupons.length" class="section">
        <h3>我的优惠券</h3>
        <div v-for="item in visibleCoupons" :key="item.id" class="card coupon">
          <Ticket :size="20" />
          <div>
            <strong>{{ item.code }}</strong>
            <small>{{ couponText(item) }}</small>
          </div>
          <button
            v-if="item.status === 'active' && item.kind !== 'discount' && !ticketExpired(item, now)"
            class="primary"
            :disabled="busy === item.id"
            @click="redeem(item)"
          >
            兑换
          </button>
          <button
            v-else-if="item.status === 'active' && item.kind === 'discount'"
            class="primary"
            @click="router.push({ path: '/vip', state: { selectedCouponId: item.id } })"
          >
            去使用
          </button>
          <span v-else class="chip">{{ ticketExpired(item, now) ? '已过期' : '暂不可用' }}</span>
        </div>
      </section>

      <p class="fineprint">
        活动奖励由后台规则发放，赠送与活动额度不计现金营业收入；若对奖励有疑问，请通过客服中心联系官方。
      </p>
    </div>
  </div>
</template>

<style scoped>
.page {
  max-width: 860px;
  margin: 0 auto;
  padding: 16px 16px 80px;
}
.nav {
  position: sticky;
  top: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  background: var(--bg, #f7f8f6);
}
.back {
  border: 0;
  background: transparent;
  color: inherit;
  padding: 4px;
}
.nav-title {
  flex: 1;
  text-align: center;
  font-weight: 700;
}
.hero {
  display: flex;
  gap: 12px;
  align-items: center;
  margin: 6px 0 18px;
  padding: 18px;
  border-radius: 18px;
  background: linear-gradient(135deg, #fdf3dc, #f6f8f2);
}
.hero h2 {
  margin: 0 0 4px;
  font-size: 19px;
}
.hero p {
  margin: 0;
  color: var(--muted, #6b7280);
  font-size: 13px;
  line-height: 1.55;
}
.campaign-list {
  grid-template-columns: minmax(0, 1fr);
  display: grid;
  gap: 14px;
}
.card {
  border: 1px solid var(--line, #e6e8e2);
  border-radius: 16px;
  background: var(--card, #fff);
  padding: 16px;
}
.campaign-head {
  display: flex;
  gap: 12px;
  align-items: flex-start;
}
.campaign-banner {
  display: block;
  width: 100%;
  max-height: 200px;
  object-fit: contain;
  border-radius: 10px;
  margin-bottom: 12px;
}
.campaign-icon {
  object-fit: cover;
  flex: none;
  width: 42px;
  height: 42px;
  display: grid;
  place-items: center;
  border-radius: 12px;
  background: #fff4d8;
  font-size: 20px;
}
.campaign-title {
  font-weight: 700;
  font-size: 16px;
}
.campaign-sub {
  margin-top: 4px;
  color: var(--muted, #6b7280);
  font-size: 13px;
  line-height: 1.5;
}
.reward {
  margin-left: auto;
  white-space: nowrap;
  color: #8a5a00;
  background: #fff6df;
  padding: 4px 8px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
}
.campaign-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 14px;
  margin: 12px 0;
  color: var(--muted, #6b7280);
  font-size: 12px;
}
.campaign-actions {
  display: flex;
  gap: 10px;
}
.primary,
.ghost {
  border-radius: 10px;
  padding: 9px 14px;
  font-size: 13px;
  font-weight: 600;
  border: 1px solid transparent;
}
.primary {
  background: #2f6b4f;
  color: #fff;
}
.primary:disabled,
.ghost:disabled {
  opacity: 0.55;
}
.ghost {
  background: transparent;
  border-color: var(--line, #e6e8e2);
  color: inherit;
}
.empty {
  display: grid;
  place-items: center;
  gap: 8px;
  padding: 60px 20px;
  text-align: center;
  color: var(--muted, #6b7280);
}
.section {
  margin-top: 28px;
}
.section h3 {
  margin: 0 0 10px;
  font-size: 16px;
}
.row,
.coupon {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 8px;
}
.credit-terms {
  margin: 8px 0 0;
  font-size: 13px;
  line-height: 1.6;
  color: var(--text);
}
.row > div,
.coupon > div {
  min-width: 0;
  overflow-wrap: anywhere;
}
.row .chip,
.coupon > :is(svg, .chip, button) {
  flex: none;
}
.row strong,
.coupon strong {
  display: block;
  font-size: 14px;
}
.row small,
.coupon small {
  display: block;
  margin-top: 3px;
  color: var(--muted, #6b7280);
  font-size: 12px;
}
.chip {
  padding: 4px 8px;
  border-radius: 999px;
  font-size: 12px;
  background: #f1f3ee;
}
.chip.granted {
  background: #e5f5eb;
  color: #2f6b4f;
}
.chip.pending {
  background: #fff4d8;
  color: #8a5a00;
}
.chip.rejected {
  background: #fde8e8;
  color: #a33a3a;
}
.fineprint {
  margin-top: 24px;
  color: var(--muted, #6b7280);
  font-size: 12px;
  line-height: 1.6;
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
.ub-r2 .campaign-list {
  gap: 12px;
}
.ub-r2 .campaign {
  border: 1px solid var(--line);
  border-radius: 16px;
  box-shadow: 0 4px 16px #243a5e08;
}
.ub-r2 .campaign-head {
  gap: 10px;
  flex-wrap: wrap;
}
.ub-r2 .campaign-head > div:nth-child(2) {
  flex: 1;
  min-width: 0;
}
.ub-r2 .campaign-icon {
  border-radius: 13px;
}
.ub-r2 :is(.campaign-title, .campaign-sub) {
  overflow-wrap: anywhere;
}
.ub-r2 .campaign-sub {
  line-height: 1.65;
}
.ub-r2 .campaign-actions {
  gap: 8px;
  flex-wrap: wrap;
}
.ub-r2 .campaign-actions button {
  min-height: 42px;
}
.ub-r2 .campaign-meta {
  flex-wrap: wrap;
}
.ub-r2 .coupon {
  border-radius: 12px;
}
</style>
