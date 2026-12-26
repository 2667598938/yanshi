<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, Gift, RefreshCw, Ticket, Trophy } from 'lucide-vue-next'
import { marketingApi } from '../../../api'
import { useToast } from '../../../shared/composables/useToast'

const router = useRouter()
const { toast } = useToast()
const loading = ref(true)
const busy = ref(0)
const campaigns = ref([])
const claims = ref([])
const coupons = ref([])

const activeClaims = computed(() => claims.value.filter((item) => item.status !== 'revoked'))
const visibleCoupons = computed(() =>
  coupons.value.filter((item) => ['active', 'invalid'].includes(item.status)),
)

function rewardText(campaign) {
  const value = campaign.reward_value || {}
  if (campaign.reward_type === 'membership_days' || campaign.reward_type === 'vip_trial') {
    return `会员 ${value.days || 1} 天`
  }
  if (campaign.reward_type === 'token_units') return `Token ${value.units || 0}`
  if (campaign.reward_type === 'coupon') return `优惠券 ${value.kind || ''}`
  if (campaign.reward_type === 'feature') return '功能权益'
  return '人工审核奖励'
}

function couponText(item) {
  if (item.status === 'invalid') return '折扣券配置无效，请联系客服核对'
  if (item.kind === 'discount') {
    const percent = Number(item.value?.percent_off || 0)
    return `${percent}% 折扣券 · 下单时填写代码抵扣`
  }
  return item.kind === 'membership_days' ? '会员天数' : 'Token 额度'
}

function statusText(status) {
  return (
    { pending: '待审核', granted: '已发放', rejected: '已驳回', revoked: '已撤销' }[status] ||
    status
  )
}

function fmt(cents) {
  return `¥${(Number(cents || 0) / 100).toFixed(2)}`
}

function idem(prefix) {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

async function load() {
  loading.value = true
  try {
    const [c, cl, cp] = await Promise.all([
      marketingApi.campaigns('activity'),
      marketingApi.claims(),
      marketingApi.coupons(),
    ])
    campaigns.value = c
    claims.value = cl
    coupons.value = cp
  } catch (e) {
    toast(e.message)
  } finally {
    loading.value = false
  }
}

async function claim(item) {
  if (busy.value) return
  busy.value = item.id
  try {
    const result = await marketingApi.claim(item.id, idem(`claim-${item.id}`))
    toast(
      result.status === 'granted'
        ? `领取成功：${result.reward_snapshot?.coupon_code || rewardText(item)}`
        : '已提交，等待管理员审核',
    )
    await load()
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = 0
  }
}

async function redeem(item) {
  if (busy.value) return
  busy.value = item.id
  try {
    await marketingApi.redeem(item.code)
    toast('优惠券已兑换')
    await load()
  } catch (e) {
    toast(e.message)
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

onMounted(load)
</script>

<template>
  <div class="ub-r2">
    <div class="nav">
      <button aria-label="返回" class="back" @click="router.push('/me')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">活动中心</div>
      <button aria-label="刷新" class="back" :disabled="loading" @click="load"><RefreshCw :size="18" /></button>
    </div>

    <div class="page">
      <div class="hero">
        <Trophy :size="26" />
        <div>
          <h2>研时活动中心</h2>
          <p>真实活动、真实奖励。奖励到账后可在会员与 Token 钱包查看。</p>
        </div>
      </div>

      <div v-if="loading" class="empty">读取中…</div>
      <div v-else-if="!campaigns.length" class="empty">
        <Gift :size="32" />
        <p>当前没有进行中的活动</p>
        <small>活动发布后会在这里出现，并同步站内消息。</small>
      </div>
      <div v-else class="campaign-list">
        <article v-for="item in campaigns" :key="item.id" class="card campaign">
          <div class="campaign-head">
            <div class="campaign-icon">{{ item.icon || '✦' }}</div>
            <div>
              <div class="campaign-title">{{ item.title }}</div>
              <div class="campaign-sub">{{ item.subtitle || item.description }}</div>
            </div>
            <span class="reward">{{ rewardText(item) }}</span>
          </div>
          <div class="campaign-meta">
            <span v-if="item.starts_at"
              >{{ new Date(item.starts_at).toLocaleDateString() }} 起</span
            >
            <span v-if="item.ends_at">至 {{ new Date(item.ends_at).toLocaleDateString() }}</span>
            <span v-if="item.total_quota">限 {{ item.total_quota }} 份</span>
            <span v-if="item.unit_cost_cents">价值 {{ fmt(item.unit_cost_cents) }}</span>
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
            <button class="ghost" @click="openCta(item)">查看详情</button>
          </div>
        </article>
      </div>

      <section v-if="activeClaims.length" class="section">
        <h3>我的参与记录</h3>
        <div v-for="item in activeClaims" :key="item.claim_no" class="card row">
          <div>
            <strong>{{ item.reward_snapshot?.campaign_title || '活动奖励' }}</strong>
            <small>{{ item.claim_no }} · {{ item.created_at?.slice(0, 10) }}</small>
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
          <span v-if="item.status === 'invalid'" class="chip">暂不可用</span>
          <button
            v-else-if="item.kind !== 'discount'"
            class="primary"
            :disabled="busy === item.id"
            @click="redeem(item)"
          >
            兑换
          </button>
          <span v-else class="chip">下单抵扣</span>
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
.campaign-icon {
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
.ub-r2{min-width:0;}.ub-r2 :is(a,button,input,textarea,select,[tabindex]):focus-visible{outline:2px solid var(--primary,#2866d2);outline-offset:3px;}.ub-r2 .tnum{font-variant-numeric:tabular-nums;}@keyframes ub-local-in{from{opacity:.5;transform:translateY(4px)}to{opacity:1;transform:none}}@media(prefers-reduced-motion:reduce){.ub-r2 :where(*,*::before,*::after){animation:none!important;transition:none!important;}}
.ub-r2 .campaign-list{gap:12px;}.ub-r2 .campaign{border:1px solid var(--line);border-radius:16px;box-shadow:0 4px 16px #243a5e08;}.ub-r2 .campaign-head{gap:10px;flex-wrap:wrap;}.ub-r2 .campaign-head>div:nth-child(2){flex:1;min-width:0;}.ub-r2 .campaign-icon{border-radius:13px;}.ub-r2 :is(.campaign-title,.campaign-sub){overflow-wrap:anywhere;}.ub-r2 .campaign-sub{line-height:1.65;}.ub-r2 .campaign-actions{gap:8px;flex-wrap:wrap;}.ub-r2 .campaign-actions button{min-height:42px;}.ub-r2 .campaign-meta{flex-wrap:wrap;}.ub-r2 .coupon{border-radius:12px;}
</style>
