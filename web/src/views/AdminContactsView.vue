<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, ImagePlus, Pencil, Plus, Power, Trash2 } from 'lucide-vue-next'
import { adminCommerceApi, attachmentApi } from '../api'
import BlobImage from '../components/BlobImage.vue'
import { useToast } from '../composables/useToast'

const router = useRouter()
const { toast } = useToast()
const loading = ref(true)
const contacts = ref([])
const editing = ref(null)
const saving = ref(false)
const uploading = ref(false)
const qrInput = ref(null)

const CHANNELS = [
  ['wechat', '微信号'],
  ['wechat_qr', '微信二维码'],
  ['qq', 'QQ 号'],
  ['qq_qr', 'QQ 二维码'],
  ['email', '客服邮箱'],
  ['phone', '客服电话'],
  ['group', '官方群号'],
  ['group_qr', '群二维码'],
  ['official_account', '公众号'],
  ['work_wechat', '企业微信'],
  ['custom', '自定义/外链'],
]
const PLACEMENTS = [
  ['vip', '会员中心'],
  ['token', 'Token 商城'],
  ['support', '客服中心'],
  ['me', '个人中心'],
  ['activity', '活动页'],
  ['all', '全部位置'],
]

function blank() {
  return {
    name: '',
    category: 'official_customer',
    channel: 'wechat',
    account: '',
    contact_name: '',
    icon: '',
    qr_key: '',
    note: '',
    service_hours: '',
    sort_order: 0,
    active: true,
    placements: ['vip', 'support'],
    audience: 'all',
    starts_at: '',
    ends_at: '',
  }
}

const form = ref(blank())
const isEditing = computed(() => Boolean(editing.value))

const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone
let originalTimes = {}
function toLocal(value) {
  if (!value) return ''
  // Legacy API values without an offset are stored UTC, not browser wall time.
  const iso = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(value) ? value : value + 'Z'
  const d = new Date(iso)
  if (!Number.isFinite(d.getTime())) return ''
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function openCreate() {
  editing.value = 0
  form.value = blank()
}

function openEdit(item) {
  editing.value = item.id
  form.value = {
    ...Object.fromEntries(Object.keys(blank()).map((key) => [key, item[key]])),
    starts_at: toLocal(item.starts_at),
    ends_at: toLocal(item.ends_at),
  }
  originalTimes = { starts_at: form.value.starts_at, ends_at: form.value.ends_at }
}

function close() {
  editing.value = null
  form.value = blank()
}

async function uploadQr(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  uploading.value = true
  try {
    const result = await attachmentApi.uploadImage(file, 'ops')
    form.value.qr_key = result.key
    toast('二维码已上传')
  } catch (e) {
    toast(e.message)
  } finally {
    uploading.value = false
  }
}

async function save() {
  if (saving.value) return
  if (!form.value.name.trim()) {
    toast('请填写联系方式名称')
    return
  }
  saving.value = true
  const body = {
    ...form.value,
    sort_order: Number(form.value.sort_order || 0),
  }
  if (!body.placements?.length) body.placements = ['all']
  try {
    for (const field of ['starts_at', 'ends_at']) {
      if (isEditing.value && body[field] === originalTimes[field]) {
        // PATCH omits unchanged instants, retaining server sub-minute precision.
        delete body[field]
      } else if (!body[field]) body[field] = null
      else {
        const instant = new Date(body[field]).toISOString()
        if (toLocal(instant) !== body[field]) throw new Error('该时间在当前时区不存在，请重新选择')
        body[field] = instant
      }
    }
    if (isEditing.value) {
      await adminCommerceApi.updateContact(editing.value, body)
    } else {
      await adminCommerceApi.createContact(body)
    }
    toast('已保存')
    close()
    await load()
  } catch (e) {
    toast(e.message)
  } finally {
    saving.value = false
  }
}

async function disable(item) {
  try {
    await adminCommerceApi.disableContact(item.id)
    toast('已停用')
    await load()
  } catch (e) {
    toast(e.message)
  }
}

async function load() {
  loading.value = true
  try {
    contacts.value = await adminCommerceApi.contacts()
  } catch (e) {
    toast(e.message)
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="ub-studio">
    <div class="nav">
      <button class="back" @click="router.push('/admin/commerce')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">运营联系方式</div>
      <button class="back" @click="openCreate"><Plus :size="19" /></button>
    </div>

    <div class="page">
      <div v-if="editing !== null" class="card form-card">
        <div class="form-title">{{ isEditing ? '编辑联系方式' : '新增联系方式' }}</div>
        <div class="grid">
          <label>名称<input v-model="form.name" maxlength="80" placeholder="官方微信客服" /></label>
          <label
            >用途
            <select v-model="form.category">
              <option value="official_customer">官方客服</option>
              <option value="business">商务合作</option>
              <option value="technical">技术支持</option>
              <option value="community">官方社群</option>
            </select>
          </label>
          <label
            >类型
            <select v-model="form.channel">
              <option v-for="[value, label] in CHANNELS" :key="value" :value="value">
                {{ label }}
              </option>
            </select>
          </label>
          <label
            >账号/号码<input
              v-model="form.account"
              maxlength="200"
              placeholder="微信号 / 邮箱 / 电话 / 链接"
          /></label>
          <label
            >联系人<input v-model="form.contact_name" maxlength="80" placeholder="研时小助手"
          /></label>
          <label
            >图标（可选）<input v-model="form.icon" maxlength="80" placeholder="emoji 或图标名"
          /></label>
          <label
            >服务时间<input
              v-model="form.service_hours"
              maxlength="120"
              placeholder="每天 9:00-22:00"
          /></label>
          <label>排序<input v-model.number="form.sort_order" type="number" /></label>
          <label
            >可见人群
            <select v-model="form.audience">
              <option value="all">全部用户</option>
              <option value="user">仅普通用户</option>
              <option value="vip">仅会员</option>
            </select>
          </label>
          <label
            >生效时间（{{ timeZone }}）<input v-model="form.starts_at" type="datetime-local"
          /></label>
          <label
            >失效时间（{{ timeZone }}）<input v-model="form.ends_at" type="datetime-local"
          /></label>
        </div>
        <label class="full">说明<textarea v-model="form.note" rows="2" maxlength="500" /></label>
        <div class="full">
          <span class="field-label">展示位置</span>
          <div class="chips">
            <label v-for="[value, label] in PLACEMENTS" :key="value" class="chip">
              <input v-model="form.placements" type="checkbox" :value="value" />{{ label }}
            </label>
          </div>
        </div>
        <div class="qr-edit">
          <BlobImage v-if="form.qr_key" :src="form.qr_key" class="qr-preview" alt="二维码" />
          <div>
            <button class="ghost" :disabled="uploading" @click="qrInput?.click()">
              <ImagePlus :size="15" />{{ uploading ? '上传中…' : '上传二维码' }}
            </button>
            <p class="hint">图片会转为 JPEG 并存入私有附件，用户端通过鉴权接口查看。</p>
          </div>
          <input ref="qrInput" type="file" accept="image/*" hidden @change="uploadQr" />
        </div>
        <label class="switch"><input v-model="form.active" type="checkbox" />启用展示</label>
        <div class="form-actions">
          <button class="ghost" @click="close">取消</button>
          <button class="primary" :disabled="saving" @click="save">
            {{ saving ? '保存中…' : '保存' }}
          </button>
        </div>
      </div>

      <div v-if="loading" class="empty">读取中…</div>
      <div v-else-if="!contacts.length" class="empty">还没有配置联系方式</div>
      <div v-else class="list">
        <div
          v-for="item in contacts"
          :key="item.id"
          class="card item"
          :class="{ off: !item.active }"
        >
          <div class="item-head">
            <div>
              <strong>{{ item.name }}</strong>
              <em>{{ item.active ? '展示中' : '已停用' }}</em>
            </div>
            <div class="item-actions">
              <button title="编辑" @click="openEdit(item)"><Pencil :size="15" /></button>
              <button v-if="item.active" title="停用" @click="disable(item)">
                <Power :size="15" />
              </button>
              <button v-else title="已停用"><Trash2 :size="15" /></button>
            </div>
          </div>
          <div class="item-line">{{ item.channel }} · {{ item.account || '未填写账号' }}</div>
          <div v-if="item.note" class="item-line muted">{{ item.note }}</div>
          <div class="item-line muted">{{ item.placements.join(' / ') }} · {{ item.audience }}</div>
          <BlobImage v-if="item.qr_key" :src="item.qr_key" class="qr-thumb" alt="二维码" />
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page {
  max-width: 900px;
  margin: 0 auto;
  padding: 0 16px 30px;
}
.nav {
  position: sticky;
  top: 0;
  z-index: 5;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 12px;
  background: var(--bg, #fff);
  border-bottom: 1px solid var(--line, #eee);
}
.back {
  border: none;
  background: transparent;
  width: 36px;
  height: 36px;
  display: grid;
  place-items: center;
  cursor: pointer;
}
.nav-title {
  font-weight: 600;
}
.card {
  border: 1px solid var(--line, #eee);
  background: var(--card, #fff);
  border-radius: 14px;
  padding: 14px;
  margin-top: 14px;
}
.form-card {
  padding: 16px;
}
.form-title {
  font-weight: 600;
  margin-bottom: 12px;
}
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 10px;
}
label {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--muted, #666);
}
input,
select,
textarea {
  border: 1px solid var(--line, #ddd);
  border-radius: 8px;
  padding: 8px;
  font: inherit;
  background: var(--bg, #fff);
  color: var(--text, #111);
  box-sizing: border-box;
  width: 100%;
}
.full {
  margin-top: 10px;
}
.field-label {
  font-size: 12px;
  color: var(--muted, #666);
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 6px;
}
.chip {
  flex-direction: row;
  align-items: center;
  gap: 4px;
  border: 1px solid var(--line, #ddd);
  border-radius: 999px;
  padding: 3px 9px;
  font-size: 12px;
}
.chip input {
  width: auto;
}
.qr-edit {
  display: flex;
  gap: 12px;
  align-items: center;
  margin-top: 12px;
}
.qr-preview,
.qr-thumb {
  width: 88px;
  height: 88px;
  object-fit: contain;
  border: 1px solid var(--line, #eee);
  border-radius: 8px;
}
.qr-thumb {
  margin-top: 8px;
}
.hint {
  font-size: 11px;
  color: var(--muted, #777);
}
.switch {
  flex-direction: row;
  align-items: center;
  gap: 6px;
  margin-top: 10px;
}
.switch input {
  width: auto;
}
.form-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 14px;
}
.primary,
.ghost {
  border-radius: 9px;
  padding: 8px 16px;
  cursor: pointer;
  border: 1px solid transparent;
}
.primary {
  background: var(--accent, #7c3aed);
  color: #fff;
}
.ghost {
  background: transparent;
  border-color: var(--line, #ddd);
  color: var(--text, #333);
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.empty {
  padding: 50px 0;
  text-align: center;
  color: var(--muted, #777);
}
.list {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 12px;
}
.item.off {
  opacity: 0.55;
}
.item-head {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  align-items: center;
}
.item-head em {
  font-style: normal;
  font-size: 11px;
  margin-left: 6px;
  color: #047857;
}
.item.off .item-head em {
  color: #777;
}
.item-actions {
  display: flex;
  gap: 4px;
}
.item-actions button {
  border: 1px solid var(--line, #eee);
  background: transparent;
  border-radius: 7px;
  width: 28px;
  height: 28px;
  display: grid;
  place-items: center;
  cursor: pointer;
}
.item-line {
  font-size: 12px;
  margin-top: 6px;
  word-break: break-all;
}
.muted {
  color: var(--muted, #666);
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
.ub-studio :is(.form, .field-grid, .grid, .grid2) > * {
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
.ub-studio .form-card {
  padding: 18px;
}
.ub-studio .qr-edit {
  gap: 10px;
  flex-wrap: wrap;
}
.ub-studio .qr-preview,
.ub-studio .qr-thumb {
  border: 1px solid var(--line);
  border-radius: 10px;
}
.ub-studio .item {
  border: 1px solid var(--line);
  border-radius: 13px;
}
.ub-studio .item-head,
.ub-studio .item-actions,
.ub-studio .form-actions {
  gap: 8px;
  flex-wrap: wrap;
}
.ub-studio .item-line {
  overflow-wrap: anywhere;
}
</style>
