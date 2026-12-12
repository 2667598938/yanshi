<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, BarChart3, Gift, Plus, RefreshCw, Ticket, X } from 'lucide-vue-next'
import { adminMarketingApi } from '../api'
import { useToast } from '../composables/useToast'

const router = useRouter()
const { toast } = useToast()
const readState = reactive({ campaigns: 'loading', claims: 'loading', coupons: 'loading' })
const labels = { campaigns: '活动', claims: '领取', coupons: '优惠券' }
const generation = { campaigns: 0, claims: 0, coupons: 0 }
const loading = computed(() => Object.values(readState).includes('loading'))
const saving = ref(false)
const campaigns = ref([])
const claims = ref([])
const coupons = ref([])
const editingId = ref(null)
const showForm = ref(false)
const stats = ref(null)
const statsFor = ref(null)

const types = [
  ['new_user', '新用户注册赠送'],
  ['vip_trial', 'VIP 限时体验'],
  ['membership_discount', '限时会员折扣'],
  ['renewal_discount', '会员续费优惠'],
  ['plan_promo', '会员套餐促销'],
  ['token_gift', 'Token 赠送'],
  ['token_discount', 'Token 商品折扣'],
  ['checkin', '签到活动'],
  ['streak', '连续学习打卡'],
  ['focus_minutes', '番茄钟累计时长'],
  ['task_reward', '学习任务完成'],
  ['countdown', '考研倒计时'],
  ['referral', '邀请好友'],
  ['targeted', '指定用户福利'],
  ['batch_vip', '批量会员赠送'],
  ['festival', '节日活动'],
  ['coupon', '优惠券'],
  ['redeem_code', '兑换码'],
  ['custom', '自定义活动'],
]
const rewards = [
  ['membership_days', '会员天数'],
  ['vip_trial', '会员体验'],
  ['token_units', 'Token 额度'],
  ['coupon', '优惠券'],
  ['feature', '功能权益'],
  ['manual', '人工审核'],
]
const audiences = [
  ['all', '全体用户'],
  ['user', '指定用户'],
  ['vip', '会员用户'],
  ['new_user', '新注册用户'],
  ['segment', '指定分群'],
]

const emptyForm = () => ({
  code: '',
  activity_type: 'token_gift',
  title: '',
  subtitle: '',
  description: '',
  starts_at: '',
  ends_at: '',
  audience: 'all',
  audience_value: '',
  total_quota: 0,
  per_user_limit: 1,
  budget_yuan: 0,
  unit_cost_yuan: 0,
  reward_type: 'token_units',
  reward_days: 0,
  reward_units: 0,
  coupon_kind: 'membership_days',
  discount_percent: 20,
  discount_max_yuan: 0,
  discount_min_yuan: 0,
  reward_feature: '',
  reward_valid_days: 30,
  auto_approve: true,
  stackable: false,
  priority: 0,
  placements: ['activity'],
  cta_label: '立即参与',
  cta_url: '/activities',
  config_json: '{}',
})
const form = reactive(emptyForm())

const pendingClaims = computed(() => claims.value.filter((item) => item.status === 'pending'))
const campaignTitle = computed(() => {
  const map = new Map(campaigns.value.map((item) => [item.id, item.title]))
  return (id) => map.get(id) || `活动 #${id}`
})

function fmt(cents) {
  return `¥${(Number(cents || 0) / 100).toFixed(2)}`
}

function toLocal(value) {
  if (!value) return ''
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return ''
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(
    d.getHours(),
  )}:${pad(d.getMinutes())}`
}

function iso(value) {
  return value ? new Date(value).toISOString() : null
}

function setForm(item) {
  Object.assign(form, emptyForm())
  editingId.value = item.id
  form.code = item.code
  form.activity_type = item.activity_type
  form.title = item.title
  form.subtitle = item.subtitle
  form.description = item.description
  form.starts_at = toLocal(item.starts_at)
  form.ends_at = toLocal(item.ends_at)
  form.audience = item.audience
  form.audience_value = (item.audience_value || []).join(',')
  form.total_quota = item.total_quota
  form.per_user_limit = item.per_user_limit
  form.budget_yuan = Number(item.budget_cents || 0) / 100
  form.unit_cost_yuan = Number(item.unit_cost_cents || 0) / 100
  form.reward_type = item.reward_type
  form.reward_days = Number((item.reward_value || {}).days || 0)
  form.reward_units = Number((item.reward_value || {}).units || 0)
  form.coupon_kind = (item.reward_value || {}).kind || 'membership_days'
  form.discount_percent = Number((item.reward_value || {}).percent_off || 20)
  form.discount_max_yuan = Number((item.reward_value || {}).max_discount_cents || 0) / 100
  form.discount_min_yuan = Number((item.reward_value || {}).min_amount_cents || 0) / 100
  form.reward_feature = (item.reward_value || {}).feature || ''
  form.reward_valid_days = item.reward_valid_days
  form.auto_approve = item.auto_approve
  form.stackable = item.stackable
  form.priority = item.priority
  form.placements = item.placements?.length ? item.placements : ['activity']
  form.cta_label = item.cta_label
  form.cta_url = item.cta_url
  form.config_json = JSON.stringify(item.config || {}, null, 2)
  showForm.value = true
}

function newCampaign() {
  Object.assign(form, emptyForm())
  editingId.value = null
  showForm.value = true
}

function buildBody() {
  let config
  try {
    config = JSON.parse(form.config_json || '{}')
  } catch {
    throw new Error('活动条件 JSON 格式不正确')
  }
  const reward_value = {}
  if (form.reward_type === 'membership_days' || form.reward_type === 'vip_trial') {
    reward_value.days = Number(form.reward_days || (form.reward_type === 'vip_trial' ? 1 : 0))
  } else if (form.reward_type === 'token_units') {
    reward_value.units = Number(form.reward_units || 0)
  } else if (form.reward_type === 'coupon') {
    reward_value.kind = form.coupon_kind
    if (form.coupon_kind === 'discount') {
      reward_value.percent_off = Number(form.discount_percent || 0)
      reward_value.max_discount_cents = Math.round(Number(form.discount_max_yuan || 0) * 100)
      reward_value.min_amount_cents = Math.round(Number(form.discount_min_yuan || 0) * 100)
    } else {
      reward_value.days = Number(form.reward_days || 1)
      reward_value.units = Number(form.reward_units || 0)
    }
  } else if (form.reward_type === 'feature') {
    reward_value.feature = form.reward_feature.trim()
  }
  return {
    code: form.code.trim().toLowerCase(),
    activity_type: form.activity_type,
    title: form.title.trim(),
    subtitle: form.subtitle.trim(),
    description: form.description,
    starts_at: iso(form.starts_at),
    ends_at: iso(form.ends_at),
    audience: form.audience,
    audience_value: form.audience_value
      .split(',')
      .map((x) => x.trim())
      .filter(Boolean)
      .map((x) => (form.audience === 'user' ? Number(x) : x)),
    total_quota: Number(form.total_quota || 0),
    per_user_limit: Number(form.per_user_limit || 1),
    budget_cents: Math.round(Number(form.budget_yuan || 0) * 100),
    unit_cost_cents: Math.round(Number(form.unit_cost_yuan || 0) * 100),
    reward_type: form.reward_type,
    reward_value,
    reward_valid_days: Number(form.reward_valid_days || 0),
    auto_approve: form.auto_approve,
    stackable: form.stackable,
    priority: Number(form.priority || 0),
    placements: form.placements,
    cta_label: form.cta_label.trim() || '立即参与',
    cta_url: form.cta_url.trim() || '/activities',
    config,
  }
}

const lists = { campaigns, claims, coupons }
async function loadList(key) {
  const id = ++generation[key]
  readState[key] = 'loading'
  lists[key].value = []
  try {
    const rows = await adminMarketingApi[key]()
    if (id !== generation[key]) return
    lists[key].value = rows
    readState[key] = 'ready'
  } catch {
    if (id === generation[key]) readState[key] = 'error'
  }
}
function load() {
  return Promise.all(Object.keys(lists).map(loadList))
}

async function save() {
  if (saving.value) return
  saving.value = true
  try {
    const body = buildBody()
    if (editingId.value) {
      delete body.code
      await adminMarketingApi.patchCampaign(editingId.value, body)
    } else {
      await adminMarketingApi.createCampaign(body)
    }
    toast('活动已保存')
    showForm.value = false
    await load()
  } catch (e) {
    toast(e.message)
  } finally {
    saving.value = false
  }
}

async function setStatus(item, status) {
  try {
    const result = await adminMarketingApi.setStatus(item.id, status)
    toast(status === 'published' ? `已发布，站内通知 ${result.notified_users} 人` : '状态已更新')
    await load()
  } catch (e) {
    toast(e.message)
  }
}

async function openStats(item) {
  try {
    stats.value = await adminMarketingApi.stats(item.id)
    statsFor.value = item
  } catch (e) {
    toast(e.message)
  }
}

async function review(item, decision) {
  try {
    await adminMarketingApi.reviewClaim(item.claim_no, decision)
    toast(decision === 'approve' ? '已发放奖励' : '已驳回')
    await load()
  } catch (e) {
    toast(e.message)
  }
}

async function revokeCoupon(item) {
  try {
    await adminMarketingApi.revokeCoupon(item.id)
    toast('优惠券已撤销')
    await load()
  } catch (e) {
    toast(e.message)
  }
}

onMounted(load)
</script>

<template>
  <div class="ub-studio">
    <div class="nav">
      <button class="back" @click="router.push('/admin')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">营销活动</div>
      <button class="back" aria-label="刷新营销数据" :disabled="loading" @click="load">
        <RefreshCw :size="18" />
      </button>
    </div>

    <div class="page">
      <div class="intro">
        <div>
          <h2>营销活动管理中心</h2>
          <p>活动规则、资格判定、奖励发放、预算和统计均来自真实业务数据；不执行后台脚本。</p>
        </div>
        <button class="primary" @click="newCampaign"><Plus :size="16" /> 新建活动</button>
      </div>

      <template v-for="(label, key) in labels" :key="key">
        <div v-if="readState[key] === 'error'" class="empty" role="alert">
          {{ label }}读取失败。<button class="ghost" @click="loadList(key)">重试{{ label }}</button>
        </div>
        <div v-else-if="readState[key] === 'loading'" class="empty" role="status">
          {{ label }}读取中…
        </div>
      </template>
      <div v-if="readState.campaigns === 'ready' && !campaigns.length" class="empty">
        还没有活动，先创建一个。
      </div>
      <div v-else-if="campaigns.length" class="campaign-list">
        <article v-for="item in campaigns" :key="item.id" class="card campaign">
          <div class="campaign-head">
            <strong>{{ item.title }}</strong>
            <span :class="['chip', item.status]">{{ item.status }}</span>
          </div>
          <div class="meta">
            <span>{{ item.code }}</span>
            <span>{{ item.activity_type }}</span>
            <span
              >{{ item.reward_type }} ·
              {{ item.reward_value?.days || item.reward_value?.units || '' }}</span
            >
            <span>预算 {{ fmt(item.budget_cents) }}</span>
            <span>名额 {{ item.total_quota || '不限' }}</span>
          </div>
          <div class="actions">
            <button class="ghost" @click="setForm(item)">编辑</button>
            <button
              v-if="item.status === 'draft'"
              class="primary"
              @click="setStatus(item, 'published')"
            >
              发布
            </button>
            <button
              v-if="item.status === 'published'"
              class="ghost"
              @click="setStatus(item, 'paused')"
            >
              暂停
            </button>
            <button
              v-if="item.status === 'paused'"
              class="primary"
              @click="setStatus(item, 'published')"
            >
              恢复
            </button>
            <button
              v-if="['published', 'paused'].includes(item.status)"
              class="ghost"
              @click="setStatus(item, 'ended')"
            >
              结束
            </button>
            <button
              v-if="['ended', 'draft'].includes(item.status)"
              class="ghost"
              @click="setStatus(item, 'archived')"
            >
              归档
            </button>
            <button class="ghost" @click="openStats(item)"><BarChart3 :size="15" /> 数据</button>
          </div>
        </article>
      </div>

      <section v-if="pendingClaims.length" class="section">
        <h3><Gift :size="18" /> 待审核领取</h3>
        <div v-for="item in pendingClaims" :key="item.claim_no" class="card row">
          <div>
            <strong>{{ campaignTitle(item.campaign_id) }}</strong>
            <small
              >{{ item.claim_no }} · 用户 #{{ item.user_id }} · {{ fmt(item.cost_cents) }}</small
            >
          </div>
          <div class="actions">
            <button class="primary" @click="review(item, 'approve')">通过</button>
            <button class="ghost" @click="review(item, 'reject')">驳回</button>
          </div>
        </div>
      </section>

      <section v-if="coupons.length" class="section">
        <h3><Ticket :size="18" /> 优惠券</h3>
        <div v-for="item in coupons" :key="item.id" class="card row">
          <div>
            <strong>{{ item.code }}</strong>
            <small
              >{{ item.kind }} · {{ item.status }} ·
              {{ item.user_id ? `用户 #${item.user_id}` : '通用' }}</small
            >
          </div>
          <button v-if="item.status === 'active'" class="ghost" @click="revokeCoupon(item)">
            撤销
          </button>
        </div>
      </section>

      <div v-if="stats" class="card stats">
        <div class="campaign-head">
          <strong>{{ statsFor?.title }} · 数据</strong>
          <button class="back" @click="stats = null"><X :size="18" /></button>
        </div>
        <div class="stat-grid">
          <div>
            <b>{{ stats.exposure_users }}</b><span>曝光人数</span>
          </div>
          <div>
            <b>{{ stats.click_users }}</b><span>点击人数</span>
          </div>
          <div>
            <b>{{ stats.participants }}</b><span>参与人数</span>
          </div>
          <div>
            <b>{{ stats.granted }}</b><span>发放成功</span>
          </div>
          <div>
            <b>{{ stats.reward_cost_cny }}</b><span>奖励成本</span>
          </div>
          <div>
            <b>{{ stats.conversion_rate }}%</b><span>参与转化</span>
          </div>
          <div>
            <b>{{ stats.new_users }}</b><span>期间新增用户</span>
          </div>
          <div>
            <b>{{ stats.related_orders }}</b><span>参与用户订单</span>
          </div>
        </div>
        <p class="fineprint">
          曝光/点击为用户级去重事件；成本按活动配置的单份奖励成本累计，不代表现金收入。
        </p>
      </div>

      <div v-if="showForm" class="drawer">
        <div class="drawer-head">
          <h3>{{ editingId ? '编辑活动' : '新建活动' }}</h3>
          <button class="back" @click="showForm = false"><X :size="18" /></button>
        </div>
        <div class="form-grid">
          <label
            >活动编码<input
              v-model="form.code"
              :disabled="!!editingId"
              placeholder="token_gift_2026"
          /></label>
          <label
            >活动类型<select v-model="form.activity_type">
              <option v-for="t in types" :key="t[0]" :value="t[0]">{{ t[1] }}</option>
            </select></label
          >
          <label class="wide"
            >活动名称<input v-model="form.title" placeholder="冬日 Token 福利"
          /></label>
          <label class="wide"
            >副标题<input v-model="form.subtitle" placeholder="登录即可领取"
          /></label>
          <label class="wide">介绍<textarea v-model="form.description" rows="3" /></label>
          <label>开始时间<input v-model="form.starts_at" type="datetime-local" /></label>
          <label>结束时间<input v-model="form.ends_at" type="datetime-local" /></label>
          <label
            >参与人群<select v-model="form.audience">
              <option v-for="a in audiences" :key="a[0]" :value="a[0]">{{ a[1] }}</option>
            </select></label
          >
          <label
            >指定用户 ID<input v-model="form.audience_value" placeholder="逗号分隔，如 2,3"
          /></label>
          <label
            >总名额（0 不限）<input v-model.number="form.total_quota" type="number" min="0"
          /></label>
          <label
            >每人限领<input v-model.number="form.per_user_limit" type="number" min="1"
          /></label>
          <label
            >活动预算（元）<input
              v-model.number="form.budget_yuan"
              type="number"
              min="0"
              step="0.01"
          /></label>
          <label
            >单份成本（元）<input
              v-model.number="form.unit_cost_yuan"
              type="number"
              min="0"
              step="0.01"
          /></label>
          <label
            >奖励类型<select v-model="form.reward_type">
              <option v-for="r in rewards" :key="r[0]" :value="r[0]">{{ r[1] }}</option>
            </select></label
          >
          <label
            v-if="
              ['membership_days', 'vip_trial'].includes(form.reward_type) ||
              (form.reward_type === 'coupon' && form.coupon_kind !== 'discount')
            "
            >会员天数<input v-model.number="form.reward_days" type="number" min="0"
          /></label>
          <label
            v-if="
              form.reward_type === 'token_units' ||
              (form.reward_type === 'coupon' && form.coupon_kind !== 'discount')
            "
            >Token 数量<input v-model.number="form.reward_units" type="number" min="0"
          /></label>
          <label v-if="form.reward_type === 'coupon'"
            >优惠券类型<select v-model="form.coupon_kind">
              <option value="membership_days">会员天数</option>
              <option value="token_units">Token</option>
              <option value="discount">折扣</option>
            </select></label
          >
          <label v-if="form.reward_type === 'coupon' && form.coupon_kind === 'discount'"
            >减免比例（%）<input
              v-model.number="form.discount_percent"
              type="number"
              min="1"
              max="90"
          /></label>
          <label v-if="form.reward_type === 'coupon' && form.coupon_kind === 'discount'"
            >最低消费（元）<input
              v-model.number="form.discount_min_yuan"
              type="number"
              min="0"
              step="0.01"
          /></label>
          <label v-if="form.reward_type === 'coupon' && form.coupon_kind === 'discount'"
            >最高抵扣（元，0 不限）<input
              v-model.number="form.discount_max_yuan"
              type="number"
              min="0"
              step="0.01"
          /></label>
          <label v-if="form.reward_type === 'feature'"
            >功能标识<input v-model="form.reward_feature" placeholder="ai_unlimited"
          /></label>
          <label
            >奖励有效期（天）<input v-model.number="form.reward_valid_days" type="number" min="0"
          /></label>
          <label>活动优先级<input v-model.number="form.priority" type="number" /></label>
          <label>按钮文案<input v-model="form.cta_label" /></label>
          <label>跳转目标<input v-model="form.cta_url" /></label>
          <label class="wide"
            >展示位置
            <div class="checks">
              <label v-for="p in ['activity', 'home', 'vip', 'me', 'all']" :key="p"
                ><input v-model="form.placements" type="checkbox" :value="p" />{{ p }}</label
              >
            </div>
          </label>
          <label class="wide"
            >活动条件 JSON<textarea
              v-model="form.config_json"
              rows="4"
              placeholder='{"condition":{"vip_required":false},"new_user_days":7}'
            />
          </label>
          <label class="checks"
            ><input v-model="form.auto_approve" type="checkbox" /> 自动发放（人工奖励除外）</label
          >
          <label class="checks"
            ><input v-model="form.stackable" type="checkbox" /> 允许与其他活动叠加</label
          >
        </div>
        <div class="drawer-actions">
          <button class="ghost" @click="showForm = false">取消</button>
          <button class="primary" :disabled="saving" @click="save">
            {{ saving ? '保存中…' : '保存活动' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page {
  max-width: 1080px;
  margin: 0 auto;
  padding: 16px 18px 90px;
}
.nav {
  position: sticky;
  top: 0;
  z-index: 5;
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
.intro {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: flex-start;
  margin: 6px 0 18px;
}
.intro h2 {
  margin: 0 0 6px;
  font-size: 20px;
}
.intro p {
  margin: 0;
  max-width: 680px;
  color: var(--muted, #6b7280);
  font-size: 13px;
  line-height: 1.55;
}
.card,
.drawer {
  border: 1px solid var(--line, #e6e8e2);
  border-radius: 16px;
  background: var(--card, #fff);
  padding: 16px;
}
.campaign-list {
  display: grid;
  gap: 12px;
}
.campaign-head {
  display: flex;
  align-items: center;
  gap: 10px;
  justify-content: space-between;
}
.chip {
  padding: 4px 8px;
  border-radius: 999px;
  background: #f1f3ee;
  font-size: 12px;
}
.chip.published {
  background: #e5f5eb;
  color: #2f6b4f;
}
.chip.paused {
  background: #fff4d8;
  color: #8a5a00;
}
.chip.ended,
.chip.archived {
  background: #f1f3ee;
  color: #6b7280;
}
.meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 14px;
  color: var(--muted, #6b7280);
  font-size: 12px;
  margin: 10px 0;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.primary,
.ghost {
  border: 1px solid transparent;
  border-radius: 9px;
  padding: 7px 11px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.primary {
  background: #2f6b4f;
  color: #fff;
}
.ghost {
  background: transparent;
  border-color: var(--line, #e6e8e2);
  color: inherit;
}
.section {
  margin-top: 26px;
}
.section h3 {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0 0 10px;
  font-size: 16px;
}
.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 8px;
}
.row strong {
  display: block;
  font-size: 14px;
}
.row small {
  display: block;
  margin-top: 3px;
  color: var(--muted, #6b7280);
  font-size: 12px;
}
.empty {
  padding: 40px;
  text-align: center;
  color: var(--muted, #6b7280);
}
.stats {
  margin-top: 26px;
}
.stat-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
  gap: 12px;
  margin-top: 12px;
}
.stat-grid div {
  padding: 12px;
  border-radius: 12px;
  background: #f6f8f2;
}
.stat-grid b {
  display: block;
  font-size: 20px;
}
.stat-grid span {
  color: var(--muted, #6b7280);
  font-size: 12px;
}
.fineprint {
  margin: 12px 0 0;
  color: var(--muted, #6b7280);
  font-size: 12px;
}
.drawer {
  margin-top: 22px;
}
.drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.drawer-head h3 {
  margin: 0;
}
.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
  margin-top: 16px;
}
.form-grid label {
  display: grid;
  gap: 5px;
  font-size: 13px;
  color: var(--muted, #6b7280);
}
.form-grid input,
.form-grid select,
.form-grid textarea {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid var(--line, #e6e8e2);
  border-radius: 8px;
  padding: 8px 9px;
  font: inherit;
  color: inherit;
  background: var(--card, #fff);
}
.form-grid .wide {
  grid-column: 1 / -1;
}
.checks {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 14px;
  align-items: center;
}
.checks input {
  width: auto;
}
.drawer-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 16px;
}
@media (max-width: 680px) {
  .form-grid {
    grid-template-columns: 1fr;
  }
  .intro {
    flex-direction: column;
  }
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
.ub-studio .campaign {
  border-radius: 15px;
}
.ub-studio .campaign-head {
  flex-wrap: wrap;
  gap: 8px;
}
.ub-studio .meta {
  flex-wrap: wrap;
}
.ub-studio .stat-grid {
  gap: 8px;
}
.ub-studio .stats {
  font-variant-numeric: tabular-nums;
}
.ub-studio .drawer {
  max-height: 90dvh;
  overflow-y: auto;
  overscroll-behavior: contain;
}
.ub-studio .drawer-actions {
  gap: 8px;
  flex-wrap: wrap;
}
</style>
