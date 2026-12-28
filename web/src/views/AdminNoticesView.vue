<script setup>
import RecipientPicker from '../components/RecipientPicker.vue'
import { askConfirm } from '../composables/useConfirm'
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
import { onMounted, reactive, ref } from 'vue'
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
  ['segment', '指定用户组'],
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
  send_inbox: true,
  version: null,
  inbox_locked: false,
  starts_at: '',
  ends_at: '',
  pinned: false,
  force: false,
})
const form = reactive(empty())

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
    version: row.version,
    send_inbox: row.send_inbox !== false,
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
function duplicate(row) {
  startEdit(row)
  editing.value = null
  Object.assign(form, { version: null, starts_at: '', ends_at: '', send_inbox: false })
}
function body() {
  return {
    title: form.title.trim(),
    content: form.content.trim(),
    content_format: form.content_format,
    kind: form.kind,
    priority: Number(form.priority || 0),
    audience: form.audience,
    audience_value: (['user', 'segment'].includes(form.audience) ? form.audience_value : '')
      .split(',')
      .map((x) => x.trim())
      .filter(Boolean)
      .map((x) => (form.audience === 'user' ? Number(x) : x)),
    placements: form.placements,
    link: form.link.trim(),
    button_label: form.button_label.trim(),
    send_inbox: form.send_inbox,
    ...(form.version ? { expected_version: form.version } : {}),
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
  if (['user', 'segment'].includes(form.audience) && !form.audience_value.trim())
    return toast('请先选择收件人或用户组')
  if (!form.placements.length) return toast('请至少选择一个展示位置')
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
  if (!(await askConfirm(publicationPreview(row, audiences), { confirmLabel: '确认发布' }))) return
  try {
    const data = await adminNoticeApi.publish(row.id, row.version)
    toast(publicationResult(data))
    await load()
  } catch (e) {
    toast(e.message)
  }
}
async function revoke(row) {
  if (
    !(await askConfirm('撤回「' + row.title + '」后将停止展示，已经发出的站内信仍会保留。', {
      confirmLabel: '确认撤回',
    }))
  )
    return
  try {
    await adminNoticeApi.revoke(row.id, row.version)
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
  <div class="ub-studio">
    <div class="nav">
      <button class="back" @click="router.push('/admin')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">发公告</div>
      <button class="back" :disabled="loading" @click="load"><RefreshCw :size="18" /></button>
    </div>
    <div class="page">
      <div v-if="!showForm" class="intro">
        <div>
          <h2>公告与消息发布</h2>
          <p>先存草稿，检查内容和收件人后再点发布。</p>
        </div>
        <button class="primary" @click="startCreate"><Plus :size="16" /> 新建公告</button>
      </div>

      <div v-if="showForm" class="card form">
        <div class="head">
          <h3>{{ editing ? '编辑公告' : '新建公告' }}</h3>
          <button class="back" aria-label="关闭编辑" @click="showForm = false">
            <X :size="18" />
          </button>
        </div>
        <div class="grid">
          <label class="wide">标题<input v-model="form.title" maxlength="100" /></label>
          <label
            >正文格式<select v-model="form.content_format">
              <option value="plain">纯文本</option>
              <option value="markdown">带标记的文字（Markdown）</option>
              <option value="html">图文混排</option>
            </select></label
          >
          <div v-if="form.content_format === 'html'" class="wide">
            <span class="field-label">正文（可视化编辑）</span>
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
            >发给谁<select v-model="form.audience" @change="form.audience_value = ''">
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
          <label class="wide checks">
            <input v-model="form.send_inbox" type="checkbox" :disabled="form.inbox_locked" />
            {{ form.inbox_locked ? '已发布过站内信，不重复投递' : '开始时同时发站内信' }}
          </label>
          <details class="wide more">
            <summary>时间 · {{ timing(form) }}</summary>
            <div class="grid">
              <small class="wide">按你所在地区的时间填写，留空表示不限制。</small>
              <label>开始时间<input v-model="form.starts_at" type="datetime-local" /></label>
              <label>结束时间<input v-model="form.ends_at" type="datetime-local" /></label>
            </div>
          </details>
          <details class="wide more">
            <summary>
              展示位置 · {{ form.placements.map(positionLabel).join('、') || '还没选择' }}
            </summary>
            <div class="grid">
              <div class="wide checks">
                <label v-for="p in ['top', 'home', 'message', 'popup']" :key="p"
                  ><input v-model="form.placements" type="checkbox" :value="p" />{{
                    positionLabel(p)
                  }}</label
                >
              </div>
              <label class="checks"><input v-model="form.pinned" type="checkbox" /> 置顶</label>
              <label class="checks"><input v-model="form.force" type="checkbox" /> 强提醒</label>
              <label>跳转链接<input v-model="form.link" placeholder="/messages" /></label>
              <label>按钮文字<input v-model="form.button_label" maxlength="40" /></label>
              <label
                >类型<select v-model="form.kind">
                  <option v-for="k in kinds" :key="k[0]" :value="k[0]">{{ k[1] }}</option>
                </select></label
              >
              <label
                >显示顺序（数字大的在前）<input
                  v-model.number="form.priority"
                  type="number"
                  min="0"
                  max="1000"
              /></label>
            </div>
          </details>
        </div>
        <div class="actions end">
          <button class="ghost" @click="showForm = false">取消</button>
          <button class="primary" :disabled="saving" @click="save">
            {{ saving ? '保存中…' : '保存草稿' }}
          </button>
        </div>
      </div>
      <template v-if="!showForm"
        ><div v-if="loading" class="empty">读取中…</div>
        <div v-else-if="!rows.length" class="empty">
          <Megaphone :size="30" />
          <p>还没有公告</p>
        </div>
        <div v-else class="list">
          <article v-for="row in rows" :key="row.id" class="card">
            <div class="head">
              <strong>{{ row.title }}</strong>
              <span :class="['chip', row.status]">{{
                row.status === 'revoked' ? '已撤回' : statusLabel(row.status)
              }}</span>
            </div>
            <p class="content">{{ row.content_text || row.content }}</p>
            <div class="meta">
              <span>{{ inboxLabel(row) }}</span>
              <span v-if="row.starts_at">{{ toLocal(row.starts_at).replace('T', ' ') }} 起</span>
              <span v-if="row.ends_at">至 {{ toLocal(row.ends_at).replace('T', ' ') }}</span>
              <span>{{ optionLabel(kinds, row.kind) }}</span>
              <span>{{ optionLabel(audiences, row.audience) }}</span>
              <span v-if="row.audience_value?.length"
                >{{ row.audience === 'segment' ? '用户组' : '用户' }}
                {{ row.audience_value.join(',') }}</span
              >
              <span>{{ row.placements.map(positionLabel).join(' / ') }}</span>
              <span v-if="row.pinned">置顶</span>
            </div>
            <div class="actions">
              <button v-if="row.status !== 'published'" class="ghost" @click="startEdit(row)">
                编辑
              </button>
              <button class="ghost" @click="duplicate(row)">复制为草稿</button>
              <button v-if="row.status === 'draft'" class="primary" @click="publish(row)">
                发布
              </button>
              <button v-if="row.status === 'published'" class="ghost" @click="revoke(row)">
                撤回
              </button>
              <button class="ghost" @click="openStats(row)"><BarChart3 :size="14" /> 数据</button>
            </div>
          </article>
        </div>

        <div v-if="stats" class="card stats">
          <div class="head">
            <strong>{{ statsFor?.title }} · 送达数据</strong>
            <button class="back" @click="stats = null"><X :size="18" /></button>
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
          <p class="fine">发送记录只统计站内信，已读人数单独计算。</p>
        </div>

        <p class="fine">
          勾选站内信后，公告生效时投递到消息中心；撤回只停止后续展示，不删除已送达的历史消息。
        </p>
      </template>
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
  max-width: 650px;
  color: var(--muted, #6b7280);
  font-size: 13px;
  line-height: 1.55;
}
.card {
  border: 1px solid var(--line, #e6e8e2);
  border-radius: 16px;
  background: var(--card, #fff);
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
.chip.revoked {
  background: #f1f3ee;
  color: #6b7280;
}
.content {
  margin: 10px 0;
  color: var(--muted, #6b7280);
  font-size: 13px;
  line-height: 1.6;
}
.meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 14px;
  color: var(--muted, #6b7280);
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
  background: #2f6b4f;
  color: #fff;
}
.ghost {
  background: transparent;
  border-color: var(--line, #e6e8e2);
  color: inherit;
}
.empty {
  padding: 40px;
  text-align: center;
  color: var(--muted, #6b7280);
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
  background: #f6f8f2;
  border-radius: 12px;
  padding: 12px;
}
.stat-grid b {
  display: block;
  font-size: 20px;
}
.stat-grid span {
  color: var(--muted, #6b7280);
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
  color: var(--muted, #6b7280);
}
.grid input,
.grid select,
.grid textarea {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid var(--line, #e6e8e2);
  border-radius: 8px;
  padding: 8px 9px;
  font: inherit;
  color: inherit;
  background: var(--card, #fff);
}
.grid .wide {
  grid-column: 1 / -1;
}
.field-label {
  display: block;
  margin-bottom: 5px;
  font-size: 13px;
  color: var(--muted, #6b7280);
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
  color: var(--muted, #6b7280);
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
.ub-studio .head {
  gap: 8px;
  flex-wrap: wrap;
}
.ub-studio .content {
  line-height: 1.75;
  overflow-wrap: anywhere;
}
.ub-studio .meta {
  flex-wrap: wrap;
  gap: 8px;
}
.ub-studio .stat-grid {
  gap: 8px;
  font-variant-numeric: tabular-nums;
}
.ub-studio .form {
  min-width: 0;
}
.ub-studio .checks {
  gap: 8px;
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
