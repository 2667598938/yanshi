<script setup>
import './admin-unbound.css'
import { onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, Plus, RefreshCw, SlidersHorizontal, Users, X } from 'lucide-vue-next'
import { adminSegmentApi } from '../api'
import { useToast } from '../composables/useToast'

const router = useRouter()
const { toast } = useToast()
const loading = ref(true)
const rows = ref([])
const showForm = ref(false)
const editingId = ref(null)
const preview = ref(null)
const previewing = ref(false)
const previewNeedsRefresh = ref(false)
let previewAttempt = 0
const memberPanel = ref(null)
const members = ref(null)
const memberLoading = ref(false)

const empty = () => ({
  code: '',
  name: '',
  description: '',
  vip: '',
  registered_days_min: '',
  registered_days_max: '',
  last_seen_days_max: '',
  ai_requests_min: '',
  token_balance_min: '',
  has_purchase: false,
  has_support: false,
  onboarding: '',
})
const form = reactive(empty())

function rulesFromForm() {
  const rules = {}
  if (form.vip) rules.vip = form.vip
  for (const key of [
    'registered_days_min',
    'registered_days_max',
    'last_seen_days_max',
    'ai_requests_min',
    'token_balance_min',
  ]) {
    if (form[key] !== '' && form[key] !== null) rules[key] = Number(form[key])
  }
  if (form.has_purchase) rules.has_purchase = true
  if (form.has_support) rules.has_support = true
  if (form.onboarding) rules.onboarding = form.onboarding
  return rules
}

function clearPreview(needsRefresh = false) {
  previewAttempt += 1
  preview.value = null
  previewing.value = false
  previewNeedsRefresh.value = needsRefresh
}

watch(
  () => JSON.stringify(rulesFromForm()),
  () => {
    if (preview.value || previewing.value) clearPreview(true)
  },
  { flush: 'sync' },
)
watch(showForm, (visible) => {
  if (!visible) clearPreview()
})

function displayRules(rules) {
  const labels = []
  if (rules.vip)
    labels.push({ active: '有效会员', expired: '会员已过期', never: '从未开通会员' }[rules.vip])
  if (rules.registered_days_min) labels.push(`注册满 ${rules.registered_days_min} 天`)
  if (rules.registered_days_max) labels.push(`注册不超过 ${rules.registered_days_max} 天`)
  if (rules.last_seen_days_max) labels.push(`${rules.last_seen_days_max} 天内活跃`)
  if (rules.ai_requests_min) labels.push(`AI 请求 ≥ ${rules.ai_requests_min}`)
  if (rules.token_balance_min) labels.push(`Token 余额 ≥ ${rules.token_balance_min}`)
  if (rules.has_purchase) labels.push('有过已确认购买')
  if (rules.has_support) labels.push('提交过客服工单')
  if (rules.onboarding) labels.push(rules.onboarding === 'done' ? '完成新手引导' : '未完成新手引导')
  return labels.length ? labels : ['全部成员']
}
async function load() {
  loading.value = true
  try {
    rows.value = await adminSegmentApi.list()
  } catch (e) {
    toast(e.message)
  } finally {
    loading.value = false
  }
}
function openCreate() {
  Object.assign(form, empty())
  editingId.value = null
  clearPreview()
  showForm.value = true
}
function openEdit(row) {
  Object.assign(form, empty())
  const rules = row.rules || {}
  form.code = row.code
  form.name = row.name
  form.description = row.description
  for (const key of [
    'vip',
    'registered_days_min',
    'registered_days_max',
    'last_seen_days_max',
    'ai_requests_min',
    'token_balance_min',
    'onboarding',
  ]) {
    form[key] = rules[key] ?? ''
  }
  form.has_purchase = !!rules.has_purchase
  form.has_support = !!rules.has_support
  editingId.value = row.id
  clearPreview()
  showForm.value = true
}
async function runPreview() {
  if (previewing.value) return
  clearPreview()
  const attempt = previewAttempt
  previewing.value = true
  try {
    const result = await adminSegmentApi.preview(rulesFromForm())
    if (attempt === previewAttempt) preview.value = result
  } catch (e) {
    if (attempt === previewAttempt) toast(e.message)
  } finally {
    if (attempt === previewAttempt) previewing.value = false
  }
}
async function save() {
  try {
    const body = {
      code: form.code.trim(),
      name: form.name.trim(),
      description: form.description.trim(),
      rules: rulesFromForm(),
    }
    if (editingId.value) await adminSegmentApi.patch(editingId.value, body)
    else await adminSegmentApi.create(body)
    toast('分群已保存')
    showForm.value = false
    await load()
  } catch (e) {
    toast(e.message)
  }
}
async function disable(row) {
  try {
    await adminSegmentApi.disable(row.id)
    toast('分群已停用，公告与活动将不再命中该分群')
    await load()
  } catch (e) {
    toast(e.message)
  }
}
async function openMembers(row) {
  memberPanel.value = row
  memberLoading.value = true
  try {
    members.value = await adminSegmentApi.members(row.id)
  } catch (e) {
    toast(e.message)
    memberPanel.value = null
  } finally {
    memberLoading.value = false
  }
}
onMounted(load)
</script>

<template>
  <div class="ub-studio ub-page ub-admin">
    <div class="nav">
      <button class="icon ub-icon-btn" @click="router.push('/admin')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">用户分群</div>
      <button class="icon ub-icon-btn" :disabled="loading" @click="load"><RefreshCw :size="18" /></button>
    </div>
    <div class="page">
      <div class="intro">
        <div>
          <h2>按行为圈人，不用导名单</h2>
          <p>规则只接受白名单条件，成员每次实时计算；公告和营销活动可直接选择分群。</p>
        </div>
        <button class="primary ub-btn ub-btn--primary" @click="openCreate"><Plus :size="15" /> 新建分群</button>
      </div>
      <div v-if="loading" class="ub-empty">读取中…</div>
      <div v-else-if="!rows.length" class="ub-empty">
        <Users :size="30" />
        <p>还没有分群</p>
      </div>
      <div v-else class="list">
        <article v-for="row in rows" :key="row.id" class="ub-card">
          <div class="head">
            <strong>{{ row.name }}</strong>
            <span class="ub-tag" :class="{ off: !row.enabled }">{{
              row.enabled ? '启用' : '停用'
            }}</span>
          </div>
          <div class="code">{{ row.code }} · {{ row.member_count ?? 0 }} 人</div>
          <p class="desc">{{ row.description || '未填写说明' }}</p>
          <div class="tags">
            <span v-for="label in displayRules(row.rules)" :key="label">{{ label }}</span>
          </div>
          <div class="actions">
            <button class="ghost ub-btn ub-btn--ghost" @click="openEdit(row)">编辑</button>
            <button class="ghost ub-btn ub-btn--ghost" @click="openMembers(row)">查看成员</button>
            <button class="ghost danger ub-btn ub-btn--ghost" @click="disable(row)">停用</button>
          </div>
        </article>
      </div>

      <div v-if="showForm" class="ub-card form">
        <div class="head">
          <h3>{{ editingId ? '编辑分群' : '新建分群' }}</h3>
          <button class="icon ub-icon-btn" @click="showForm = false"><X :size="18" /></button>
        </div>
        <div class="grid">
          <label
            >分群标识<input v-model="form.code" placeholder="support_users" maxlength="48"
          /></label>
          <label>名称<input v-model="form.name" maxlength="60" /></label>
          <label class="wide">说明<input v-model="form.description" maxlength="300" /></label>
          <label
            >会员状态<select v-model="form.vip">
              <option value="">不限</option>
              <option value="active">有效会员</option>
              <option value="expired">会员已过期</option>
              <option value="never">从未开通</option>
            </select></label
          >
          <label
            >新手引导<select v-model="form.onboarding">
              <option value="">不限</option>
              <option value="done">已完成</option>
              <option value="not_done">未完成</option>
            </select></label
          >
          <label
            >注册天数下限<input v-model="form.registered_days_min" type="number" min="0"
          /></label>
          <label
            >注册天数上限<input v-model="form.registered_days_max" type="number" min="0"
          /></label>
          <label
            >最近活跃天数<input v-model="form.last_seen_days_max" type="number" min="1"
          /></label>
          <label>AI 请求下限<input v-model="form.ai_requests_min" type="number" min="0" /></label>
          <label
            >Token 余额下限<input v-model="form.token_balance_min" type="number" min="0"
          /></label>
          <div class="checks wide">
            <label
              ><input v-model="form.has_purchase" type="checkbox" />
              有过已确认/已履约人工购买</label
            >
            <label><input v-model="form.has_support" type="checkbox" /> 提交过客服工单</label>
          </div>
        </div>
        <div class="preview">
          <button class="ghost ub-btn ub-btn--ghost" :disabled="previewing" @click="runPreview">
            <SlidersHorizontal :size="14" /> {{ previewing ? '计算中…' : '预览人数' }}
          </button>
          <span v-if="preview" role="status"
            >当前命中 <b>{{ preview.member_count }}</b> 人<span v-if="preview.sample?.length"
              >，例如 {{ preview.sample.map((x) => x.nickname).join('、') }}</span
            ></span
          >
          <span v-else-if="previewNeedsRefresh" role="status">条件已修改，请重新预览。</span>
        </div>
        <div class="actions end">
          <button class="ghost ub-btn ub-btn--ghost" @click="showForm = false">取消</button>
          <button class="primary ub-btn ub-btn--primary" @click="save">保存分群</button>
        </div>
      </div>

      <div v-if="memberPanel" class="ub-card form">
        <div class="head">
          <h3>{{ memberPanel.name }} · 成员</h3>
          <button class="icon ub-icon-btn" @click="memberPanel = null"><X :size="18" /></button>
        </div>
        <div v-if="memberLoading" class="ub-empty small">读取中…</div>
        <template v-else-if="members">
          <p class="desc">共 {{ members.total }} 人，最多展示前 {{ members.limit }} 人。</p>
          <div class="member-list">
            <div v-for="item in members.items" :key="item.id" class="member">
              <strong>{{ item.nickname }}</strong><span>{{ item.email }}</span
              ><em>{{ item.vip_state }}</em>
            </div>
          </div>
        </template>
      </div>
      <p class="fine">
        规则是 AND
        关系；成员数为实时计算，不保存历史快照。停用后公告和活动不再命中该分群，但已发送消息不撤回。
      </p>
    </div>
  </div>
</template>

<style scoped>
.page {
  max-width: 1000px;
  margin: 0 auto;
  padding: 14px 18px 80px;
}
.nav {
  position: sticky;
  top: 0;
  z-index: 5;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  background: var(--ub-canvas);
}
.nav-title {
  flex: 1;
  text-align: center;
  font-weight: var(--ub-weight-heading);
}
.icon {
  width: 32px;
  height: 32px;
  display: grid;
  place-items: center;
  border: 0;
  background: none;
  color: inherit;
}
.intro {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: flex-start;
  margin: 10px 0 18px;
}
.intro h2 {
  margin: 0 0 5px;
  font-size: 20px;
}
.intro p {
  margin: 0;
  max-width: 620px;
  color: var(--ub-sub);
  font-size: 13px;
  line-height: 1.55;
}
.list {
  display: grid;
  gap: 12px;
}
.ub-card {
  border: 1px solid var(--ub-border);
  border-radius: 16px;
  background: var(--ub-surface);
  padding: 16px;
  margin-bottom: 12px;
}
.head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
}
.ub-tag {
  padding: 4px 8px;
  border-radius: 999px;
  background: var(--ub-success-soft);
  color: var(--ub-success);
  font-size: 12px;
}
.ub-tag.off {
  background: var(--ub-field-soft);
  color: var(--ub-sub);
}
.code {
  margin-top: 5px;
  color: var(--ub-faint);
  font-size: 12px;
}
.desc {
  margin: 8px 0;
  color: var(--ub-sub);
  font-size: 13px;
  line-height: 1.55;
}
.tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 10px;
}
.tags span {
  background: var(--ub-field-soft);
  border-radius: 999px;
  padding: 4px 8px;
  font-size: 11px;
  color: var(--ub-sub);
}
.actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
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
  background: var(--ub-success);
  color: #fff;
}
.ghost {
  background: transparent;
  border-color: var(--ub-border);
  color: inherit;
}
.ghost.danger {
  color: var(--ub-danger);
}
.form {
  margin-top: 18px;
}
.grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
  margin-top: 14px;
}
.grid label {
  display: grid;
  gap: 5px;
  font-size: 13px;
  color: var(--ub-sub);
}
.grid input,
.grid select {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid var(--ub-border);
  border-radius: 8px;
  padding: 8px 9px;
  font: inherit;
  color: inherit;
  background: var(--ub-surface);
}
.grid .wide,
.checks.wide {
  grid-column: 1 / -1;
}
.checks {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
  align-items: center;
}
.checks label {
  display: flex;
  align-items: center;
  gap: 6px;
  color: inherit;
}
.checks input {
  width: auto;
}
.preview {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--ub-border);
  color: var(--ub-sub);
  font-size: 12px;
}
.preview b {
  color: var(--ub-success);
}
.actions.end {
  justify-content: flex-end;
  margin-top: 14px;
}
.member-list {
  display: grid;
  gap: 8px;
}
.member {
  display: flex;
  gap: 10px;
  align-items: center;
  border: 1px solid var(--ub-border);
  border-radius: 10px;
  padding: 9px 11px;
  font-size: 12px;
}
.member strong {
  font-size: 13px;
}
.member span {
  color: var(--ub-sub);
  flex: 1;
}
.member em {
  font-style: normal;
  color: var(--ub-success);
}
.ub-empty {
  padding: 36px;
  text-align: center;
  color: var(--ub-sub);
}
.ub-empty.small {
  padding: 16px;
}
.fine {
  color: var(--ub-sub);
  font-size: 12px;
  line-height: 1.6;
}
@media (max-width: 680px) {
  .grid {
    grid-template-columns: 1fr;
  }
  .intro {
    flex-direction: column;
  }
}
</style>

<style scoped>
.ub-studio{min-width:0;}.ub-studio .ub-card{border:1px solid var(--ub-border);border-radius:15px;}.ub-studio :is(button,input,select,textarea,a):focus-visible{outline:2px solid var(--ub-blue);outline-offset:3px;}.ub-studio :is(.primary,.ghost,.danger,.ub-btn--primary,.ub-btn--secondary){min-height:38px;transition:background-color .18s,border-color .18s;}.ub-studio :is(.actions,.end,.row-actions){gap:8px;flex-wrap:wrap;}.ub-studio :is(.form,.field-group,.grid,.grid2)>*{min-width:0;}@media(max-width:520px){.ub-studio :is(input:not([type=checkbox]):not([type=radio]):not([type=color]):not([type=range]),select,textarea){font-size:16px;max-width:100%;}.ub-studio .ub-card{padding-inline:12px;}}@media(prefers-reduced-motion:reduce){.ub-studio :where(*,*::before,*::after){animation:none!important;transition:none!important;}}
.ub-studio .list{gap:12px;}.ub-studio .head{flex-wrap:wrap;gap:8px;}.ub-studio .desc,.ub-studio .code{overflow-wrap:anywhere;line-height:1.65;}.ub-studio .preview{border:1px solid var(--ub-border);border-radius:13px;padding:14px;}.ub-studio .member-list{max-height:320px;overflow:auto;overscroll-behavior:contain;}.ub-studio .member{padding-block:10px;}.ub-studio .checks{gap:8px;}.ub-studio .form{min-width:0;}
</style>
