<script setup>
import './admin-unbound.css'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, ImagePlus, Pencil, Plus, Power } from 'lucide-vue-next'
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

function toLocal(value) {
  return value ? String(value).slice(0, 16) : ''
}

function openCreate() {
  editing.value = 0
  form.value = blank()
}

function openEdit(item) {
  editing.value = item.id
  form.value = {
    ...item,
    starts_at: toLocal(item.starts_at),
    ends_at: toLocal(item.ends_at),
  }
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
    starts_at: form.value.starts_at ? new Date(form.value.starts_at).toISOString() : null,
    ends_at: form.value.ends_at ? new Date(form.value.ends_at).toISOString() : null,
  }
  if (!body.placements?.length) body.placements = ['all']
  try {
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

// 后端无硬删除：DELETE 只是停用（set_contact_active false），
// 已停用项的原垃圾桶按钮无 handler；改为接 PATCH 重新启用。
async function enable(item) {
  try {
    await adminCommerceApi.updateContact(item.id, { active: true })
    toast('已重新启用')
    await load()
  } catch (e) {
    toast(e.message)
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
  <div class="ub-studio ub-page ub-admin">
    <div class="nav">
      <button class="back ub-icon-btn" @click="router.push('/admin/commerce')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">运营联系方式</div>
      <button class="back ub-icon-btn" @click="openCreate"><Plus :size="19" /></button>
    </div>

    <div class="page">
      <div v-if="editing !== null" class="ub-card form-card">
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
          <label>生效时间<input v-model="form.starts_at" type="datetime-local" /></label>
          <label>失效时间<input v-model="form.ends_at" type="datetime-local" /></label>
        </div>
        <label class="full">说明<textarea v-model="form.note" rows="2" maxlength="500" /></label>
        <div class="full">
          <span class="field-label ub-label">展示位置</span>
          <div class="chips">
            <label v-for="[value, label] in PLACEMENTS" :key="value" class="contact-chip">
              <input v-model="form.placements" type="checkbox" :value="value" />{{ label }}
            </label>
          </div>
        </div>
        <div class="qr-edit">
          <BlobImage v-if="form.qr_key" :src="form.qr_key" class="qr-preview" alt="二维码" />
          <div>
            <button class="ghost ub-btn ub-btn--ghost" :disabled="uploading" @click="qrInput?.click()">
              <ImagePlus :size="15" />{{ uploading ? '上传中…' : '上传二维码' }}
            </button>
            <p class="hint">图片会转为 JPEG 并存入私有附件，用户端通过鉴权接口查看。</p>
          </div>
          <input ref="qrInput" type="file" accept="image/*" hidden @change="uploadQr" />
        </div>
        <label class="switch"><input v-model="form.active" type="checkbox" />启用展示</label>
        <div class="form-actions">
          <button class="ghost ub-btn ub-btn--ghost" @click="close">取消</button>
          <button class="primary ub-btn ub-btn--primary" :disabled="saving" @click="save">
            {{ saving ? '保存中…' : '保存' }}
          </button>
        </div>
      </div>

      <div v-if="loading" class="ub-empty">读取中…</div>
      <div v-else-if="!contacts.length" class="ub-empty">还没有配置联系方式</div>
      <div v-else class="list">
        <div
          v-for="item in contacts"
          :key="item.id"
          class="ub-card item"
          :class="{ off: !item.active }"
        >
          <div class="item-head">
            <div>
              <strong>{{ item.name }}</strong>
              <em>{{ item.active ? '展示中' : '已停用' }}</em>
            </div>
            <div class="item-actions">
              <button title="编辑" aria-label="编辑" @click="openEdit(item)"><Pencil :size="15" /></button>
              <button v-if="item.active" title="停用" aria-label="停用" @click="disable(item)">
                <Power :size="15" />
              </button>
              <button v-else title="重新启用" aria-label="重新启用" @click="enable(item)"><Power :size="15" /></button>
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
  background: var(--ub-canvas);
  border-bottom: 1px solid var(--ub-border);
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
.ub-card {
  border: 1px solid var(--ub-border);
  background: var(--ub-surface);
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
  color: var(--ub-sub);
}
input,
select,
textarea {
  border: 1px solid var(--ub-border);
  border-radius: 8px;
  padding: 8px;
  font: inherit;
  background: var(--ub-canvas);
  color: var(--ub-ink);
  box-sizing: border-box;
  width: 100%;
}
.full {
  margin-top: 10px;
}
.field-label {
  font-size: 12px;
  color: var(--ub-sub);
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 6px;
}
.contact-chip {
  flex-direction: row;
  align-items: center;
  gap: 4px;
  border: 1px solid var(--ub-border);
  border-radius: 999px;
  padding: 3px 9px;
  font-size: 12px;
}
.contact-chip input {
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
  border: 1px solid var(--ub-border);
  border-radius: 8px;
}
.qr-thumb {
  margin-top: 8px;
}
.hint {
  font-size: 11px;
  color: var(--ub-sub);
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
  background: var(--ub-blue);
  color: #fff;
}
.ghost {
  background: transparent;
  border-color: var(--ub-border);
  color: var(--ub-ink);
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.ub-empty {
  padding: 50px 0;
  text-align: center;
  color: var(--ub-sub);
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
  color: var(--ub-success);
}
.item.off .item-head em {
  color: var(--ub-sub);
}
.item-actions {
  display: flex;
  gap: 4px;
}
.item-actions button {
  border: 1px solid var(--ub-border);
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
  color: var(--ub-sub);
}
</style>

<style scoped>
.ub-studio{min-width:0;}.ub-studio .ub-card{border:1px solid var(--ub-border);border-radius:15px;}.ub-studio :is(button,input,select,textarea,a):focus-visible{outline:2px solid var(--ub-blue);outline-offset:3px;}.ub-studio :is(.primary,.ghost,.danger,.ub-btn--primary,.ub-btn--secondary){min-height:38px;transition:background-color .18s,border-color .18s;}.ub-studio :is(.actions,.end,.row-actions){gap:8px;flex-wrap:wrap;}.ub-studio :is(.form,.field-grid,.grid,.grid2)>*{min-width:0;}@media(max-width:520px){.ub-studio :is(input:not([type=checkbox]):not([type=radio]):not([type=color]):not([type=range]),select,textarea){font-size:16px;max-width:100%;}.ub-studio .ub-card{padding-inline:12px;}}@media(prefers-reduced-motion:reduce){.ub-studio :where(*,*::before,*::after){animation:none!important;transition:none!important;}}
.ub-studio .form-card{padding:18px;}.ub-studio .qr-edit{gap:10px;flex-wrap:wrap;}.ub-studio .qr-preview,.ub-studio .qr-thumb{border:1px solid var(--ub-border);border-radius:10px;}.ub-studio .item{border:1px solid var(--ub-border);border-radius:13px;}.ub-studio .item-head,.ub-studio .item-actions,.ub-studio .form-actions{gap:8px;flex-wrap:wrap;}.ub-studio .item-line{overflow-wrap:anywhere;}
</style>
