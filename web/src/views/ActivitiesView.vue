<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, Gift, RefreshCw, Ticket, Trophy } from 'lucide-vue-next'
import { marketingApi } from '../api'
import { useToast } from '../composables/useToast'

const router = useRouter()
const { toast } = useToast()
const loading = ref(true)
const busy = ref(0)
const campaigns = ref([])
const claims = ref([])
const coupons = ref([])

const activeClaims = computed(() => claims.value.filter((item) => item.status !== 'revoked'))
const availableCoupons = computed(() => coupons.value.filter((item) => item.status === 'active'))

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
  <div class="b-root">
    <div class="b-nav">
      <button class="ub-icon-btn" @click="router.push('/me')"><ArrowLeft :size="20" /></button>
      <div class="b-nav-title">活动中心</div>
      <button class="ub-icon-btn" :disabled="loading" @click="load"><RefreshCw :size="18" /></button>
    </div>

    <div class="ub-page ub-page--narrow b-page">
      <div class="ub-card ub-card--lg b-hero">
        <Trophy :size="26" />
        <div>
          <h2>研时活动中心</h2>
          <p>真实活动、真实奖励。奖励到账后可在会员与 Token 钱包查看。</p>
        </div>
      </div>

      <div v-if="loading" class="ub-empty">读取中…</div>
      <div v-else-if="!campaigns.length" class="ub-empty b-empty-card">
        <Gift :size="32" />
        <p>当前没有进行中的活动</p>
        <small>活动发布后会在这里出现，并同步站内消息。</small>
      </div>
      <div v-else class="campaign-list">
        <article v-for="item in campaigns" :key="item.id" class="ub-card b-campaign">
          <div class="campaign-head">
            <div class="campaign-icon">{{ item.icon || '✦' }}</div>
            <div>
              <div class="campaign-title">{{ item.title }}</div>
              <div class="campaign-sub">{{ item.subtitle || item.description }}</div>
            </div>
            <span class="ub-tag ub-tag--warning b-reward">{{ rewardText(item) }}</span>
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
              class="ub-btn ub-btn--primary"
              :disabled="busy === item.id"
              @click="claim(item)"
            >
              {{ busy === item.id ? '领取中…' : item.cta_label || '立即参与' }}
            </button>
            <button v-else class="ub-btn ub-btn--secondary" disabled>{{ item.reason || '暂不可参与' }}</button>
            <button class="ub-btn ub-btn--secondary" @click="openCta(item)">查看详情</button>
          </div>
        </article>
      </div>

      <section v-if="activeClaims.length" class="ub-section b-section">
        <h3>我的参与记录</h3>
        <div v-for="item in activeClaims" :key="item.claim_no" class="ub-card b-row">
          <div>
            <strong>{{ item.reward_snapshot?.campaign_title || '活动奖励' }}</strong>
            <small>{{ item.claim_no }} · {{ item.created_at?.slice(0, 10) }}</small>
          </div>
          <span :class="['ub-tag', item.status]">{{ statusText(item.status) }}</span>
        </div>
      </section>

      <section v-if="availableCoupons.length" class="ub-section b-section">
        <h3>我的优惠券</h3>
        <div v-for="item in availableCoupons" :key="item.id" class="ub-card b-coupon">
          <Ticket :size="20" />
          <div>
            <strong>{{ item.code }}</strong>
            <small>{{ couponText(item) }}</small>
          </div>
          <button
            v-if="item.kind !== 'discount'"
            class="ub-btn ub-btn--primary"
            :disabled="busy === item.id"
            @click="redeem(item)"
          >
            兑换
          </button>
          <span v-else class="ub-tag">下单抵扣</span>
        </div>
      </section>

      <p class="fineprint">
        活动奖励由后台规则发放，赠送与活动额度不计现金营业收入；若对奖励有疑问，请通过客服中心联系官方。
      </p>
    </div>
  </div>
</template>

<style scoped>
.b-hero {
  display: flex;
  gap: 12px;
  align-items: center;
  margin-bottom: var(--ub-space-5);
}
.b-hero h2 {
  margin: 0 0 4px;
  font-size: 19px;
}
.b-hero p {
  margin: 0;
  color: var(--ub-sub);
  font-size: 13px;
  line-height: 1.55;
}
.campaign-list {
  display: grid;
  gap: 14px;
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
  background: var(--ub-warning-soft);
  font-size: 20px;
}
.campaign-title {
  font-weight: 650;
  font-size: 16px;
}
.campaign-sub {
  margin-top: 4px;
  color: var(--ub-sub);
  font-size: 13px;
  line-height: 1.5;
}
.b-reward {
  margin-left: auto;
  white-space: nowrap;
  color: var(--ub-warning);
  background: var(--ub-warning-soft);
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
  color: var(--ub-sub);
  font-size: 12px;
}
.campaign-actions {
  display: flex;
  gap: 10px;
}
.b-empty-card {
  border: 1px solid var(--ub-border);
  border-radius: var(--ub-radius-xl);
  background: var(--ub-surface);
  text-align: center;
  color: var(--ub-sub);
}
.b-section {
  margin-top: 28px;
}
.b-section h3 {
  margin: 0 0 10px;
  font-size: 16px;
}
.b-row,
.b-coupon {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 8px;
}
.b-row strong,
.b-coupon strong {
  display: block;
  font-size: 14px;
}
.b-row small,
.b-coupon small {
  display: block;
  margin-top: 3px;
  color: var(--ub-sub);
  font-size: 12px;
}
.ub-tag.granted {
  background: var(--ub-success-soft);
  color: var(--ub-success);
}
.ub-tag.pending {
  background: var(--ub-warning-soft);
  color: var(--ub-warning);
}
.ub-tag.rejected {
  background: var(--ub-danger-soft);
  color: var(--ub-danger);
}
.fineprint {
  margin-top: 24px;
  color: var(--ub-sub);
  font-size: 12px;
  line-height: 1.6;
}

/* Unbound B组：页面骨架（规范 §7）——布局差异留本地，颜色/圆角/阴影只引令牌 */
.b-root{background:var(--ub-canvas);color:var(--ub-ink);font-family:var(--ub-font-sans);min-height:100%;}
.b-nav{display:flex;align-items:center;gap:var(--ub-space-3);max-width:1160px;margin-inline:auto;padding:var(--ub-space-5) var(--ub-page-pad) 0;box-sizing:border-box;}
.b-nav-title{flex:1;min-width:0;font-size:var(--ub-text-xl);font-weight:var(--ub-weight-heading);letter-spacing:var(--ub-tracking-tight);line-height:var(--ub-leading-tight);color:var(--ub-ink);overflow-wrap:anywhere;}
.b-page{padding-top:var(--ub-space-4);padding-bottom:calc(var(--tabbar-h,0px) + var(--ub-space-8));}
.b-nav-sub{font-size:var(--ub-text-sm);color:var(--ub-faint);margin-top:2px;}
.b-nav-actions{display:flex;gap:var(--ub-space-2);}
.b-mt8{margin-top:var(--ub-space-2);}
.b-mt16{margin-top:var(--ub-space-4);}
.b-section-title{margin:var(--ub-space-6) 0 var(--ub-space-3);}
.b-danger{color:var(--ub-danger);}
.b-mask{position:fixed;inset:0;z-index:120;display:flex;align-items:flex-end;justify-content:center;background:rgba(23,38,60,.44);padding:var(--ub-space-4);box-sizing:border-box;}
.b-sheet{box-sizing:border-box;width:100%;max-width:560px;max-height:calc(100dvh - 32px);overflow-y:auto;background:var(--ub-surface);color:var(--ub-ink);border:1px solid var(--ub-border);border-radius:var(--ub-radius-2xl);box-shadow:var(--ub-shadow-raised);padding:var(--ub-space-6);animation:ub-b-sheet-in var(--ub-duration-control) var(--ub-ease-control) both;}
.b-sheet-title{font-size:var(--ub-text-xl);font-weight:var(--ub-weight-heading);letter-spacing:var(--ub-tracking-tight);margin-bottom:var(--ub-space-4);}
.b-sheet-tip{color:var(--ub-sub);font-size:var(--ub-text-sm);line-height:var(--ub-leading-normal);}
.b-sheet-foot{display:flex;gap:var(--ub-space-3);justify-content:flex-end;flex-wrap:wrap;margin-top:var(--ub-space-5);}
@keyframes ub-b-sheet-in{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:none}}
.b-root :is(a,button,input,textarea,select,[tabindex]):focus-visible{outline:2px solid var(--ub-focus);outline-offset:3px;}
.b-root :is(button,a,[role='button']){-webkit-tap-highlight-color:transparent;}
.b-root input[type='checkbox'],.b-root input[type='radio']{width:20px;height:20px;accent-color:var(--ub-blue);flex-shrink:0;}
@media (max-width:720px){.b-nav{padding-inline:var(--ub-space-4);}.b-sheet{padding:var(--ub-space-5);border-radius:var(--ub-radius-xl);}}
@media (prefers-reduced-motion:reduce){.b-root :where(*,*::before,*::after){animation:none!important;transition:none!important;}}
.ub-tag.pending {
  background: var(--ub-warning-soft);
  color: var(--ub-warning);
}
.ub-tag.granted {
  background: var(--ub-success-soft);
  color: var(--ub-success);
}
.ub-tag.rejected,
.ub-tag.revoked {
  background: var(--ub-danger-soft);
  color: var(--ub-danger);
}
</style>
