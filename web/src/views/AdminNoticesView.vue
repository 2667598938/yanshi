<script setup>
import './admin-unbound.css'
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, BarChart3, Megaphone, Plus, RefreshCw, X } from 'lucide-vue-next'
import { adminNoticeApi, attachmentApi } from '../api'
import RichTextEditor from '../components/RichTextEditor.vue'
import { useToast } from '../composables/useToast'

const router = useRouter()
const { toast } = useToast()
const loading = ref(true)
const saving = ref(false)
const rows = ref([])
const showForm = ref(false)
const editing = ref(null)
const stats = ref(null)
const statsFor = ref(null)

const kinds = [
  ['system', '系统公告'],
  ['update', '功能更新'],
  ['maintenance', '维护通知'],
  ['urgent', '紧急通知'],
  ['security', '安全提醒'],
  ['marketing', '营销活动'],
  ['benefit', '福利发放'],
  ['support', '客服回复'],
  ['custom', '自定义'],
]
const audiences = [
  ['all', '全体用户'],
  ['user', '指定用户'],
  ['vip', '会员用户'],
  ['new_user', '新注册用户'],
  ['segment', '指定分群'],
]
const empty = () => ({
  title: '',
  content: '',
  content_format: 'plain',
  kind: 'system',
  priority: 3,
  audience: 'all',
  audience_value: '',
  placements: ['top', 'home', 'message'],
  link: '/messages',
  button_label: '查看详情',
  starts_at: '',
  ends_at: '',
  pinned: false,
  force: false,
})
const form = reactive(empty())
const published = computed(() => rows.value.filter((x) => x.status === 'published'))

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
function startCreate() {
  Object.assign(form, empty())
  editing.value = null
  showForm.value = true
}
function startEdit(row) {
  Object.assign(form, empty())
  Object.assign(form, {
    title: row.title,
    content: row.content,
    content_format: row.content_format || 'plain',
    kind: row.kind,
    priority: row.priority,
    audience: row.audience,
    audience_value: (row.audience_value || []).join(','),
    placements: row.placements?.length ? row.placements : ['message'],
    link: row.link,
    button_label: row.button_label,
    starts_at: toLocal(row.starts_at),
    ends_at: toLocal(row.ends_at),
    pinned: row.pinned,
    force: row.force,
  })
  editing.value = row.id
  showForm.value = true
}
function body() {
  return {
    title: form.title.trim(),
    content: form.content.trim(),
    content_format: form.content_format,
    kind: form.kind,
    priority: Number(form.priority || 0),
    audience: form.audience,
    audience_value: form.audience_value
      .split(',')
      .map((x) => x.trim())
      .filter(Boolean)
      .map((x) => (form.audience === 'user' ? Number(x) : x)),
    placements: form.placements,
    link: form.link.trim(),
    button_label: form.button_label.trim(),
    starts_at: iso(form.starts_at),
    ends_at: iso(form.ends_at),
    pinned: form.pinned,
    force: form.force,
  }
}
async function load() {
  loading.value = true
  try {
    rows.value = await adminNoticeApi.list()
  } catch (e) {
    toast(e.message)
  } finally {
    loading.value = false
  }
}
async function save() {
  saving.value = true
  try {
    if (editing.value) await adminNoticeApi.patch(editing.value, body())
    else await adminNoticeApi.create(body())
    toast('公告已保存为草稿')
    showForm.value = false
    await load()
  } catch (e) {
    toast(e.message)
  } finally {
    saving.value = false
  }
}
async function publish(row) {
  try {
    const data = await adminNoticeApi.publish(row.id)
    toast(`已发布，写入站内消息 ${data.notified_users} 人`)
    await load()
  } catch (e) {
    toast(e.message)
  }
}
async function revoke(row) {
  try {
    await adminNoticeApi.revoke(row.id)
    toast('公告已撤回')
    await load()
  } catch (e) {
    toast(e.message)
  }
}
async function uploadBodyImage(file) {
  const row = await attachmentApi.uploadImage(file, 'ops')
  return attachmentApi.viewUrl(row.key)
}
async function openStats(row) {
  try {
    stats.value = await adminNoticeApi.stats(row.id)
    statsFor.value = row
  } catch (e) {
    toast(e.message)
  }
}
onMounted(load)
</script>

<template>
  <div class="ub-studio ub-page ub-admin">
    <div class="nav">
      <button class="back ub-icon-btn" @click="router.push('/admin')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">定向公告</div>
      <button class="back ub-icon-btn" :disabled="loading" @click="load"><RefreshCw :size="18" /></button>
    </div>
    <div class="page">
      <div class="intro">
        <div>
          <h2>公告与消息发布</h2>
          <p>
            发布后按全体、会员、新用户或指定用户写入站内消息；送达与阅读数据来自真实消息记录，不做虚拟统计。
          </p>
        </div>
        <button class="primary ub-btn ub-btn--primary" @click="startCreate"><Plus :size="16" /> 新建公告</button>
      </div>

      <div v-if="loading" class="ub-empty">读取中…</div>
      <div v-else-if="!rows.length" class="ub-empty">
        <Megaphone :size="30" />
        <p>还没有公告</p>
      </div>
      <div v-else class="list">
        <article v-for="row in rows" :key="row.id" class="ub-card">
          <div class="head">
            <strong>{{ row.title }}</strong>
            <span :class="['ub-tag', row.status]">{{ row.status }}</span>
          </div>
          <p class="content">{{ row.content_text || row.content }}</p>
          <div class="meta">
            <span>{{ row.kind }}</span>
            <span>{{ row.audience }}</span>
            <span v-if="row.audience_value?.length"
              >{{ row.audience === 'segment' ? '分群' : '用户' }}
              {{ row.audience_value.join(',') }}</span
            >
            <span>{{ row.placements.join(' / ') }}</span>
            <span v-if="row.pinned">置顶</span>
          </div>
          <div class="actions">
            <button v-if="row.status !== 'published'" class="ghost ub-btn ub-btn--ghost" @click="startEdit(row)">
              编辑
            </button>
            <button v-if="row.status !== 'published'" class="primary ub-btn ub-btn--primary" @click="publish(row)">
              发布
            </button>
            <button v-if="row.status === 'published'" class="ghost ub-btn ub-btn--ghost" @click="revoke(row)">
              撤回
            </button>
            <button class="ghost ub-btn ub-btn--ghost" @click="openStats(row)"><BarChart3 :size="14" /> 数据</button>
          </div>
        </article>
      </div>

      <div v-if="stats" class="ub-card stats">
        <div class="head">
          <strong>{{ statsFor?.title }} · 送达数据</strong>
          <button class="back ub-icon-btn" @click="stats = null"><X :size="18" /></button>
        </div>
        <div class="stat-grid">
          <div>
            <b>{{ stats.target_users }}</b><span>目标用户</span>
          </div>
          <div>
            <b>{{ stats.delivered_users }}</b><span>写入站内消息</span>
          </div>
          <div>
            <b>{{ stats.read_users }}</b><span>真实已读</span>
          </div>
          <div>
            <b>{{ stats.read_rate }}%</b><span>阅读率</span>
          </div>
        </div>
        <p class="fine">这里区分发送记录与真实已读；未接短信/外部推送，不声称外部送达成功。</p>
      </div>

      <div v-if="showForm" class="ub-card form">
        <div class="head">
          <h3>{{ editing ? '编辑公告' : '新建公告' }}</h3>
          <button class="back ub-icon-btn" @click="showForm = false"><X :size="18" /></button>
        </div>
        <div class="grid">
          <label class="wide">标题<input v-model="form.title" maxlength="100" /></label>
          <label
            >正文格式<select v-model="form.content_format">
              <option value="plain">纯文本</option>
              <option value="markdown">Markdown</option>
              <option value="html">可视化富文本</option>
            </select></label
          >
          <div v-if="form.content_format === 'html'" class="wide">
            <span class="field-label ub-label">正文（可视化编辑）</span>
            <RichTextEditor
              v-model="form.content"
              :image-uploader="uploadBodyImage"
              placeholder="写公告正文，可加粗、列表、引用和插图…"
            />
          </div>
          <label v-else class="wide"
            >正文<textarea v-model="form.content" rows="4" maxlength="20000" />
          </label>
          <label
            >类型<select v-model="form.kind">
              <option v-for="k in kinds" :key="k[0]" :value="k[0]">{{ k[1] }}</option>
            </select></label
          >
          <label
            >优先级<input v-model.number="form.priority" type="number" min="0" max="1000"
          /></label>
          <label
            >目标人群<select v-model="form.audience">
              <option v-for="a in audiences" :key="a[0]" :value="a[0]">{{ a[1] }}</option>
            </select></label
          >
          <label
            >{{ form.audience === 'segment' ? '分群标识' : '指定用户 ID'
            }}<input
              v-model="form.audience_value"
              :placeholder="
                form.audience === 'segment' ? '逗号分隔，如 support_users' : '逗号分隔'
              "
          /></label>
          <label>开始时间<input v-model="form.starts_at" type="datetime-local" /></label>
          <label>结束时间<input v-model="form.ends_at" type="datetime-local" /></label>
          <label>跳转链接<input v-model="form.link" placeholder="/messages" /></label>
          <label>按钮文案<input v-model="form.button_label" maxlength="40" /></label>
          <div class="wide checks">
            <label v-for="p in ['top', 'home', 'message', 'popup']" :key="p"
              ><input v-model="form.placements" type="checkbox" :value="p" />{{ p }}</label
            >
          </div>
          <label class="checks"><input v-model="form.pinned" type="checkbox" /> 置顶</label>
          <label class="checks"><input v-model="form.force" type="checkbox" /> 强提醒</label>
        </div>
        <div class="actions end">
          <button class="ghost ub-btn ub-btn--ghost" @click="showForm = false">取消</button>
          <button class="primary ub-btn ub-btn--primary" :disabled="saving" @click="save">
            {{ saving ? '保存中…' : '保存草稿' }}
          </button>
        </div>
      </div>
      <p class="fine">
        发布后的公告会同步进入消息中心；撤回只停止后续展示，不删除已送达的历史消息。
      </p>
    </div>
  </div>
</template>

<style scoped>
.page {
  max-width: 1000px;
  margin: 0 auto;
  padding: 16px 18px 80px;
}
.nav {
  position: sticky;
  top: 0;
  z-index: 5;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  background: var(--ub-canvas);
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
  font-weight: var(--ub-weight-heading);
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
  max-width: 650px;
  color: var(--ub-sub);
  font-size: 13px;
  line-height: 1.55;
}
.ub-card {
  border: 1px solid var(--ub-border);
  border-radius: 16px;
  background: var(--ub-surface);
  padding: 16px;
  margin-bottom: 12px;
}
.list {
  display: grid;
  gap: 12px;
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
  background: var(--ub-field-soft);
  font-size: 12px;
}
.ub-tag.published {
  background: var(--ub-success-soft);
  color: var(--ub-success);
}
.ub-tag.revoked {
  background: var(--ub-field-soft);
  color: var(--ub-sub);
}
.content {
  margin: 10px 0;
  color: var(--ub-sub);
  font-size: 13px;
  line-height: 1.6;
}
.meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 14px;
  color: var(--ub-sub);
  font-size: 12px;
  margin-bottom: 10px;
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
  background: var(--ub-success);
  color: #fff;
}
.ghost {
  background: transparent;
  border-color: var(--ub-border);
  color: inherit;
}
.ub-empty {
  padding: 40px;
  text-align: center;
  color: var(--ub-sub);
}
.stats {
  margin-top: 24px;
}
.stat-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
  gap: 12px;
  margin-top: 12px;
}
.stat-grid div {
  background: var(--ub-field-soft);
  border-radius: 12px;
  padding: 12px;
}
.stat-grid b {
  display: block;
  font-size: 20px;
}
.stat-grid span {
  color: var(--ub-sub);
  font-size: 12px;
}
.form {
  margin-top: 24px;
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
.grid select,
.grid textarea {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid var(--ub-border);
  border-radius: 8px;
  padding: 8px 9px;
  font: inherit;
  color: inherit;
  background: var(--ub-surface);
}
.grid .wide {
  grid-column: 1 / -1;
}
.field-label {
  display: block;
  margin-bottom: 5px;
  font-size: 13px;
  color: var(--ub-sub);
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
.actions.end {
  justify-content: flex-end;
  margin-top: 14px;
}
.fine,
.fineprint {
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
.ub-studio{min-width:0;}.ub-studio .ub-card{border:1px solid var(--ub-border);border-radius:15px;}.ub-studio :is(button,input,select,textarea,a):focus-visible{outline:2px solid var(--ub-blue);outline-offset:3px;}.ub-studio :is(.primary,.ghost,.danger,.ub-btn--primary,.ub-btn--secondary){min-height:38px;transition:background-color .18s,border-color .18s;}.ub-studio :is(.actions,.end,.row-actions){gap:8px;flex-wrap:wrap;}.ub-studio :is(.form,.form-grid,.grid,.grid2)>*{min-width:0;}@media(max-width:520px){.ub-studio :is(input:not([type=checkbox]):not([type=radio]):not([type=color]):not([type=range]),select,textarea){font-size:16px;max-width:100%;}.ub-studio .ub-card{padding-inline:12px;}}@media(prefers-reduced-motion:reduce){.ub-studio :where(*,*::before,*::after){animation:none!important;transition:none!important;}}
.ub-studio .head{gap:8px;flex-wrap:wrap;}.ub-studio .content{line-height:1.75;overflow-wrap:anywhere;}.ub-studio .meta{flex-wrap:wrap;gap:8px;}.ub-studio .stat-grid{gap:8px;font-variant-numeric:tabular-nums;}.ub-studio .form{min-width:0;}.ub-studio .checks{gap:8px;}
</style>
