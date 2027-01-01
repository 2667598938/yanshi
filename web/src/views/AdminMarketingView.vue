<script setup>
import { useReviewQueue } from '../composables/useReviewQueue'
import VerifiedAttachmentImage from '../components/VerifiedAttachmentImage.vue'
import { campaignTerms, claimTerms, ticketTerms } from '../utils/creditTerms'
import RecipientPicker from '../components/RecipientPicker.vue'
import { askConfirm, askInput } from '../composables/useConfirm'
import {
  publicationPreview,
  positionLabel,
  statusLabel,
  optionLabel,
  timing,
  inboxLabel,
  localTime as toLocal,
  publicationResult,
} from '../utils/publication'
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, BarChart3, Gift, Plus, RefreshCw, Ticket, X } from 'lucide-vue-next'
import { adminMarketingApi, attachmentApi } from '../api'
import { useToast } from '../composables/useToast'

const router = useRouter()
const { toast } = useToast()
const loading = ref(true)
const saving = ref(false)
const campaigns = ref([])
const imageFields = { cover_key: '封面', banner_key: '横幅' }
const uploading = ref('')
const showArtwork = ref(false)
let editorSession = 0

function closeEditor() {
  editorSession++
  uploading.value = ''
  showForm.value = false
}

async function uploadImage(event, field) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file || uploading.value || saving.value) return
  const session = editorSession
  uploading.value = field
  try {
    const { key } = await attachmentApi.uploadImage(file, 'ops')
    if (session === editorSession) form[field] = key
  } catch (error) {
    if (session === editorSession) toast(error.message || '上传失败，请重试')
  } finally {
    if (session === editorSession) uploading.value = ''
  }
}

const {
  rows: pendingClaims,
  total,
  cursor,
  more,
  loadingMore,
  refresh,
} = useReviewQueue({
  read: ({ status, ...page }) => adminMarketingApi.claims(status, page),
  status: 'pending',
  key: 'claim_no',
  toast,
})
const coupons = ref([])
const editingId = ref(null)
const showForm = ref(false)
const stats = ref(null)
const statsFor = ref(null)

const types = [
  ['new_user', '新用户注册赠送'],
  ['vip_trial', '会员限时体验'],
  ['membership_discount', '限时会员折扣'],
  ['renewal_discount', '会员续费优惠'],
  ['plan_promo', '会员套餐促销'],
  ['token_gift', '赠送 AI 额度'],
  ['token_discount', 'AI 额度包折扣'],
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
  ['token_units', 'AI 额度'],
  ['coupon', '优惠券'],
  ['feature', '功能权益'],
  ['manual', '后台人员手动发放'],
]
const audiences = [
  ['all', '全体用户'],
  ['user', '指定用户'],
  ['vip', '会员用户'],
  ['new_user', '新注册用户'],
  ['segment', '指定用户组'],
]

function campaignCode() {
  return (
    'event_' +
    Array.from(crypto.getRandomValues(new Uint8Array(8)), (n) =>
      n.toString(16).padStart(2, '0'),
    ).join('')
  )
}
const emptyForm = () => ({
  code: campaignCode(),
  activity_type: 'custom',
  title: '',
  subtitle: '',
  description: '',
  cover_key: '',
  banner_key: '',
  send_inbox: true,
  version: null,
  inbox_locked: false,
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
  extra: {},
  vip_required: false,
  new_user_days: 7,
})
const form = reactive(emptyForm())

const formTerms = computed(() =>
  campaignTerms({ ...form, reward_value: { kind: form.coupon_kind } }),
)

const campaignTitle = computed(() => {
  const map = new Map(campaigns.value.map((item) => [item.id, item.title]))
  return (id) => map.get(id) || `活动 #${id}`
})

function fmt(cents) {
  return `¥${(Number(cents || 0) / 100).toFixed(2)}`
}

function iso(value) {
  return value ? new Date(value).toISOString() : null
}

function setForm(item) {
  showArtwork.value = !!item.unavailable_images?.length
  Object.assign(form, emptyForm())
  editingId.value = item.id
  form.version = item.version
  form.inbox_locked = ['sent', 'legacy'].includes(item.inbox_state)
  form.send_inbox = item.send_inbox !== false
  form.code = item.code
  form.activity_type = item.activity_type
  form.title = item.title
  form.subtitle = item.subtitle || ''
  form.description = item.description
  for (const field of Object.keys(imageFields)) {
    // null keeps an unavailable legacy reference untouched. Only an explicit
    // clear sends the empty string back to the server.
    form[field] = item.unavailable_images?.includes(field) ? null : item[field] || ''
  }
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
  form.discount_percent = item.reward_value?.percent_off ?? ''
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
  form.extra = item.config || {}
  form.vip_required = item.config?.condition?.vip_required === true
  form.new_user_days = item.config?.new_user_days ?? 7
  showForm.value = true
}

function duplicate(item) {
  setForm(item)
  form.cover_key ??= ''
  form.banner_key ??= ''
  editingId.value = null
  Object.assign(form, {
    code: campaignCode(),
    version: null,
    inbox_locked: false,
    starts_at: '',
    ends_at: '',
    send_inbox: false,
  })
}
function newCampaign() {
  showArtwork.value = false
  Object.assign(form, emptyForm())
  editingId.value = null
  showForm.value = true
}

function buildBody() {
  const config = {
    ...form.extra,
    condition: { ...form.extra.condition, vip_required: form.vip_required },
    new_user_days: form.new_user_days,
  }
  if (
    !Number.isInteger(config.new_user_days) ||
    config.new_user_days < 0 ||
    config.new_user_days > 36500
  )
    throw new Error('请填写 0 至 36500 之间的整数天数')
  const reward_value = {}
  if (form.reward_type === 'membership_days' || form.reward_type === 'vip_trial') {
    reward_value.days = Number(form.reward_days || (form.reward_type === 'vip_trial' ? 1 : 0))
  } else if (form.reward_type === 'token_units') {
    reward_value.units = Number(form.reward_units || 0)
  } else if (form.reward_type === 'coupon') {
    reward_value.kind = form.coupon_kind
    if (form.coupon_kind === 'discount') {
      const percent = Number(form.discount_percent)
      if (!Number.isInteger(percent) || percent < 1 || percent > 90) {
        throw new Error('请明确填写 1–90 的整数减免比例，不自动推定历史券比例')
      }
      reward_value.percent_off = percent
      reward_value.max_discount_cents = Math.round(Number(form.discount_max_yuan || 0) * 100)
      reward_value.min_amount_cents = Math.round(Number(form.discount_min_yuan || 0) * 100)
    } else {
      if (form.coupon_kind === 'membership_days') reward_value.days = Number(form.reward_days || 1)
      else reward_value.units = Number(form.reward_units || 0)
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
    ...(form.cover_key !== null ? { cover_key: form.cover_key } : {}),
    ...(form.banner_key !== null ? { banner_key: form.banner_key } : {}),
    send_inbox: form.send_inbox,
    ...(form.version ? { expected_version: form.version } : {}),
    starts_at: iso(form.starts_at),
    ends_at: iso(form.ends_at),
    audience: form.audience,
    audience_value: (['user', 'segment'].includes(form.audience) ? form.audience_value : '')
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
    auto_approve: form.reward_type !== 'manual' && form.auto_approve,
    stackable: form.stackable,
    priority: Number(form.priority || 0),
    placements: form.placements,
    cta_label: form.cta_label.trim() || '立即参与',
    cta_url: form.cta_url.trim() || '/activities',
    config,
  }
}

async function load() {
  loading.value = true
  try {
    const [c, , cp] = await Promise.all([
      adminMarketingApi.campaigns(),
      refresh(),
      adminMarketingApi.coupons(),
    ])
    campaigns.value = c
    coupons.value = cp
  } catch (e) {
    toast(e.message)
  } finally {
    loading.value = false
  }
}

async function save() {
  if (['user', 'segment'].includes(form.audience) && !form.audience_value.trim())
    return toast('请先选择收件人或用户组')
  if (!form.placements.length) return toast('请至少选择一个展示位置')
  if (saving.value || uploading.value) return
  saving.value = true
  try {
    const body = buildBody()
    if (
      editingId.value &&
      campaigns.value.some((x) => x.id === editingId.value && x.status === 'published') &&
      !(await askConfirm(
        '这是已经发布的活动。保存后立即生效，之前的领取记录按原奖励发放。' + formTerms.value,
        {
          confirmLabel: '确认修改',
        },
      ))
    )
      return
    if (editingId.value) {
      delete body.code
      delete body.activity_type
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
  if (status === 'published') {
    const quota = item.total_quota ? '共 ' + item.total_quota + ' 份' : '不限名额'
    const budget = item.budget_cents ? '预算 ' + fmt(item.budget_cents) : '不限预算'
    const summary =
      publicationPreview(item, audiences) +
      rewardSummary(item.reward_type, item.reward_value) +
      (campaignTerms(item) ? '，' + campaignTerms(item) : '') +
      '，每人限领 ' +
      item.per_user_limit +
      ' 次，' +
      quota +
      '，' +
      budget +
      '。'
    if (!(await askConfirm(summary, { confirmLabel: '确认发布' }))) return
  }
  try {
    const result = await adminMarketingApi.setStatus(item.id, status, item.version)
    toast(status === 'published' ? publicationResult(result) : '状态已更新')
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

function rewardSummary(kind, value = {}) {
  if (kind === 'token_units') return 'AI 额度 ' + value.units
  if (['membership_days', 'vip_trial'].includes(kind)) return '会员 ' + (value.days || 1) + ' 天'
  if (kind === 'coupon') {
    if (value.kind === 'discount')
      return value.percent_off == null
        ? '折扣券缺少减免比例'
        : '优惠券减免 ' + value.percent_off + '%'
    return value.kind === 'token_units'
      ? 'AI 额度券 ' + value.units
      : '会员券 ' + value.days + ' 天'
  }
  return optionLabel(rewards, kind)
}
async function review(item, decision) {
  try {
    let note = ''
    if (decision === 'approve' && item.reward_snapshot?.type === 'manual') {
      note = await askInput(
        '请先将奖励交给用户 ' + item.user_id + '。确认交付后，填写给领取人的说明。',
        { minLength: 1, confirmLabel: '确认已发放' },
      )
      if (!note?.trim()) return
    } else if (
      !(await askConfirm(
        (decision === 'approve' ? '确认发放给用户 ' : '确认驳回用户 ') +
          item.user_id +
          ' 的「' +
          item.reward_snapshot?.campaign_title +
          '」申请？',
        { confirmLabel: decision === 'approve' ? '确认发放' : '确认驳回' },
      ))
    )
      return
    await adminMarketingApi.reviewClaim(item.claim_no, decision, note)
    toast(decision === 'approve' ? '已发放奖励' : '已驳回')
    await load()
  } catch (e) {
    toast(e.message)
  }
}

function couponOwner(item) {
  if (item.user_id === null) return '未绑定'
  return item.user_id === undefined ? '归属未知' : '用户 #' + item.user_id
}
async function revokeCoupon(item) {
  if (
    !(await askConfirm(
      `确认撤销优惠券「${item.code}」（${couponOwner(item)}）？撤销后无法恢复，也不会自动补发。`,
      { confirmLabel: '确认撤销', danger: true },
    ))
  )
    return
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
      <div class="nav-title">办活动</div>
      <button class="back" :disabled="loading" @click="load"><RefreshCw :size="18" /></button>
    </div>

    <div class="page">
      <div v-if="!showForm" class="intro">
        <div>
          <h2>办活动</h2>
          <p>新活动先存草稿。发布前，请确认谁能领、领多少、是否限制名额。</p>
        </div>
        <button class="primary" @click="newCampaign"><Plus :size="16" /> 新建活动</button>
      </div>

      <div v-if="showForm" class="drawer">
        <div class="drawer-head">
          <h3>{{ editingId ? '编辑活动' : '新建活动' }}</h3>
          <button class="back" aria-label="关闭编辑" :disabled="saving" @click="closeEditor">
            <X :size="18" />
          </button>
        </div>
        <div class="form-grid">
          <label class="wide">活动名称<input v-model="form.title" placeholder="开学福利" /></label>
          <label
            >谁能参加<select v-model="form.audience" @change="form.audience_value = ''">
              <option v-for="a in audiences" :key="a[0]" :value="a[0]">{{ a[1] }}</option>
            </select></label
          >
          <RecipientPicker
            v-if="['user', 'segment'].includes(form.audience)"
            class="wide"
            :key="form.audience"
            :audience="form.audience"
            v-model="form.audience_value"
          />
          <label v-if="form.audience === 'new_user'"
            >注册不超过（天）<input
              v-model.number="form.new_user_days"
              type="number"
              min="0"
              max="36500"
          /></label>
          <label
            >发什么奖励<select v-model="form.reward_type">
              <option v-for="r in rewards" :key="r[0]" :value="r[0]">{{ r[1] }}</option>
            </select></label
          >
          <label v-if="form.reward_type === 'coupon'"
            >优惠券类型<select v-model="form.coupon_kind">
              <option value="membership_days">会员天数</option>
              <option value="token_units">AI 额度</option>
              <option value="discount">折扣</option>
            </select></label
          >
          <label
            v-if="
              ['membership_days', 'vip_trial'].includes(form.reward_type) ||
              (form.reward_type === 'coupon' && form.coupon_kind === 'membership_days')
            "
            >会员天数<input v-model.number="form.reward_days" type="number" min="0"
          /></label>
          <label
            v-if="
              form.reward_type === 'token_units' ||
              (form.reward_type === 'coupon' && form.coupon_kind === 'token_units')
            "
            >赠送额度<input v-model.number="form.reward_units" type="number" min="0"
          /></label>
          <label v-if="formTerms"
            >{{ form.reward_type === 'coupon' ? '兑换期限（天）' : '额度有效期（天）' }}
            <input v-model.number="form.reward_valid_days" type="number" min="0" max="3650" />
          </label>
          <div v-if="formTerms" class="wide" role="status">
            {{ formTerms }}。填 0 时按 30 天计算。
          </div>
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
          <label class="wide checks">
            <input v-model="form.send_inbox" type="checkbox" :disabled="form.inbox_locked" />
            {{ form.inbox_locked ? '已发布过站内信，不重复投递' : '开始时同时发站内信' }}
          </label>
          <details class="wide more">
            <summary>时间 · {{ timing(form) }}</summary>
            <div class="form-grid">
              <small class="wide">按你所在地区的时间填写，留空表示不限制。</small>
              <label>开始时间<input v-model="form.starts_at" type="datetime-local" /></label>
              <label>结束时间<input v-model="form.ends_at" type="datetime-local" /></label>
            </div>
          </details>
          <details class="wide more">
            <summary>
              名额和预算 ·
              {{ form.total_quota ? '共 ' + form.total_quota + ' 份' : '不限名额' }}，{{
                form.budget_yuan ? form.budget_yuan + ' 元' : '不限预算'
              }}
            </summary>
            <div class="form-grid">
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
            </div>
          </details>
          <details class="wide more">
            <summary>
              领取方式 · 每人 {{ form.per_user_limit }} 次，{{
                form.auto_approve && form.reward_type !== 'manual' ? '自动发放' : '人工审核'
              }}{{ form.vip_required ? '，仅会员' : '' }}
            </summary>
            <div class="form-grid">
              <label class="checks"
                ><input v-model="form.vip_required" type="checkbox" />
                仅限有效会员参与和接收站内信</label
              >
              <label v-if="!formTerms"
                >奖励有效期（天）<input
                  v-model.number="form.reward_valid_days"
                  type="number"
                  min="0"
              /></label>
              <label v-if="form.reward_type !== 'manual'" class="checks"
                ><input v-model="form.auto_approve" type="checkbox" />
                自动发放（人工奖励除外）</label
              >
              <label class="checks"
                ><input v-model="form.stackable" type="checkbox" /> 允许与其他活动叠加</label
              >
            </div>
          </details>
          <details class="wide more" :open="showArtwork">
            <summary>活动配图 · 封面和横幅（可选）</summary>
            <p>
              上传后即为公开运营素材。请勿上传个人照片、付款凭证等私密内容。清空仅移除活动引用，保存后生效。
            </p>
            <div class="form-grid">
              <div v-for="(label, field) in imageFields" :key="field" class="artwork">
                <label
                  >{{ label }}
                  <input
                    type="file"
                    :aria-label="'上传' + label"
                    accept="image/jpeg,image/png,image/webp"
                    :disabled="saving || !!uploading"
                    @change="uploadImage($event, field)"
                  />
                </label>
                <small v-if="uploading === field" role="status">正在上传…</small>
                <small v-else-if="form[field] === null"
                  >原{{ label }}不可用，未向用户展示。请更换或清空。</small
                >
                <VerifiedAttachmentImage v-else-if="form[field]" :image-key="form[field]">
                  <small>{{ label }}加载失败，请核对或更换。</small>
                </VerifiedAttachmentImage>
                <button
                  v-if="form[field] !== ''"
                  class="ghost"
                  type="button"
                  :disabled="saving || !!uploading"
                  @click="form[field] = ''"
                >
                  清空{{ label }}
                </button>
              </div>
            </div>
          </details>
          <details class="wide more">
            <summary>
              活动介绍和展示位置 · {{ form.placements.map(positionLabel).join('、') || '还没选择' }}
            </summary>
            <div class="form-grid">
              <label
                >活动分类（只用于整理）<select v-model="form.activity_type" :disabled="!!editingId">
                  <option v-for="t in types" :key="t[0]" :value="t[0]">{{ t[1] }}</option>
                </select></label
              >
              <label class="wide"
                >副标题<input v-model="form.subtitle" placeholder="登录即可领取"
              /></label>
              <label class="wide">介绍<textarea v-model="form.description" rows="3" /></label>
              <label
                >显示顺序（数字大的在前）<input v-model.number="form.priority" type="number"
              /></label>
              <label>按钮文字<input v-model="form.cta_label" /></label>
              <label>点按钮后打开的页面<input v-model="form.cta_url" /></label>
              <label class="wide"
                >展示位置
                <div class="checks">
                  <label v-for="p in ['activity', 'home', 'vip', 'me', 'all']" :key="p"
                    ><input v-model="form.placements" type="checkbox" :value="p" />{{
                      positionLabel(p)
                    }}</label
                  >
                </div>
              </label>
              <label
                >活动编号（已自动填写）<input
                  v-model="form.code"
                  :disabled="!!editingId"
                  placeholder="token_gift_2026"
              /></label>
            </div>
          </details>
        </div>
        <div class="drawer-actions">
          <button class="ghost" :disabled="saving" @click="closeEditor">取消</button>
          <button class="primary" :disabled="saving || !!uploading" @click="save">
            {{ saving ? '保存中…' : '保存活动' }}
          </button>
        </div>
      </div>
      <template v-if="!showForm"
        ><div v-if="loading" class="empty">读取中…</div>
        <div v-else-if="!campaigns.length" class="empty">还没有活动，先创建一个。</div>
        <div v-else class="campaign-list">
          <article v-for="item in campaigns" :key="item.id" class="card campaign">
            <div class="campaign-head">
              <strong>{{ item.title }}</strong>
              <span :class="['chip', item.status]">{{ statusLabel(item.status) }}</span>
            </div>
            <div class="meta">
              <span>{{ inboxLabel(item) }}</span>
              <span v-if="item.starts_at">{{ toLocal(item.starts_at).replace('T', ' ') }} 起</span>
              <span v-if="item.ends_at">至 {{ toLocal(item.ends_at).replace('T', ' ') }}</span>

              <span
                >{{ optionLabel(audiences, item.audience) }} ·
                {{ optionLabel(types, item.activity_type) }}</span
              >
              <span v-if="item.unavailable_images?.length"
                >{{
                  item.unavailable_images.map((field) => imageFields[field]).join('、')
                }}不可用，请编辑活动更换或清空</span
              >
              <span v-if="item.reward_issue">{{ item.reward_issue }}，请编辑并核对折扣条件</span>
              <span
                v-else-if="item.reward_type === 'coupon' && item.reward_value?.kind === 'discount'"
              >
                {{ rewardSummary(item.reward_type, item.reward_value) }}
              </span>
              <span v-else
                >{{ optionLabel(rewards, item.reward_type) }} ·
                {{ item.reward_value?.days || item.reward_value?.units || '' }}</span
              >
              <span v-if="campaignTerms(item)">{{ campaignTerms(item) }}</span>
              <span>{{ item.budget_cents ? '预算 ' + fmt(item.budget_cents) : '不限预算' }}</span>
              <span>名额 {{ item.total_quota || '不限' }}</span>
            </div>
            <div class="actions">
              <button class="ghost" @click="setForm(item)">编辑</button>
              <button class="ghost" @click="duplicate(item)">复制为草稿</button>
              <button
                v-if="item.status === 'draft'"
                class="primary"
                :disabled="!!item.reward_issue || !!item.unavailable_images?.length"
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
                :disabled="!!item.reward_issue || !!item.unavailable_images?.length"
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
          <h3>
            <Gift :size="18" /> 待审核领取 ·
            {{ total === null ? '仅显示近期记录' : '待审 ' + total }}
          </h3>
          <button v-if="cursor" class="ghost" :disabled="loadingMore" @click="more">
            加载更多待审
          </button>
          <div v-for="item in pendingClaims" :key="item.claim_no" class="card row">
            <div>
              <strong
                >{{ item.reward_snapshot?.campaign_title || campaignTitle(item.campaign_id) }} ·
                {{
                  item.reward_issue ||
                  rewardSummary(item.reward_snapshot?.type, item.reward_snapshot?.value)
                }}</strong
              >
              <small v-if="item.reward_issue">无法发放。编辑活动不会更改这份申请的原始条件。</small>
              <small v-if="claimTerms(item, Date.now())">{{ claimTerms(item, Date.now()) }}</small>
              <small
                >{{ item.claim_no }} · 用户 #{{ item.user_id }} · {{ fmt(item.cost_cents) }}</small
              >
            </div>
            <div class="actions">
              <button
                class="primary"
                :disabled="!!item.reward_issue"
                @click="review(item, 'approve')"
              >
                通过
              </button>
              <button class="ghost" @click="review(item, 'reject')">驳回</button>
            </div>
          </div>
        </section>

        <section v-if="coupons.length" class="section">
          <h3><Ticket :size="18" /> 优惠券</h3>
          <div v-for="item in coupons" :key="item.id" class="card row">
            <div>
              <strong>{{ item.code }}</strong>
              <small v-if="ticketTerms(item, Date.now())">{{
                ticketTerms(item, Date.now())
              }}</small>
              <small
                >{{ item.kind === 'discount' ? '折扣券' : optionLabel(rewards, item.kind) }} ·
                {{ statusLabel(item.status) }} · {{ couponOwner(item) }}</small
              >
              <small v-if="item.unavailable_reason">{{ item.unavailable_reason }}</small>
            </div>
            <button
              v-if="['active', 'unavailable'].includes(item.status)"
              class="ghost"
              @click="revokeCoupon(item)"
            >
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
      </template>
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
.primary:disabled {
  opacity: 0.55;
  cursor: not-allowed;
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
  overflow-wrap: anywhere;
}
.row > button {
  flex-shrink: 0;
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
.artwork {
  display: grid;
  min-width: 0;
  align-content: start;
  gap: 8px;
}
.artwork label,
.artwork input {
  min-width: 0;
}
.artwork img {
  width: 100%;
  max-height: 110px;
  object-fit: contain;
}
.artwork small {
  color: var(--muted);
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
.more {
  border-top: 1px solid var(--line);
  padding: 0.7rem 0;
  min-width: 0;
}
.more summary {
  cursor: pointer;
  font-weight: 600;
  font-size: 0.89rem;
  line-height: 1.6;
  overflow-wrap: anywhere;
}
.more[open] summary {
  margin-bottom: 0.8rem;
}
.more > div {
  margin-top: 0;
}
.ub-studio label.checks,
.ub-studio .checks label {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-height: 2.4rem;
  cursor: pointer;
}
.ub-studio .checks input[type='checkbox'] {
  accent-color: var(--primary);
  width: 18px;
  min-width: 18px;
  height: 18px;
  padding: 0;
  margin: 0;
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
  scroll-margin-top: 5rem;
}
.ub-studio .artwork {
  display: grid;
  min-width: 0;
  align-content: start;
  gap: 8px;
}
.artwork label,
.artwork input {
  min-width: 0;
}
.artwork img {
  width: 100%;
  max-height: 110px;
  object-fit: contain;
}
.artwork small {
  color: var(--muted);
}
.drawer-actions {
  gap: 8px;
  flex-wrap: wrap;
}
.more {
  border-top: 1px solid var(--line);
  padding: 0.7rem 0;
  min-width: 0;
}
.more summary {
  cursor: pointer;
  font-weight: 600;
  font-size: 0.89rem;
  line-height: 1.6;
  overflow-wrap: anywhere;
}
.more[open] summary {
  margin-bottom: 0.8rem;
}
.more > div {
  margin-top: 0;
}
.ub-studio label.checks,
.ub-studio .checks label {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-height: 2.4rem;
  cursor: pointer;
}
.ub-studio .checks input[type='checkbox'] {
  accent-color: var(--primary);
  width: 18px;
  min-width: 18px;
  height: 18px;
  padding: 0;
  margin: 0;
}
</style>
