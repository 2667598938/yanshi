<script setup>
import { ref, computed, nextTick, onBeforeUnmount, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, CalendarClock, Pencil, Plus, Trash2, X, LayoutTemplate } from 'lucide-vue-next'
import { useTimeNodesStore } from '../stores/timeNodes'
import { useProfileStore } from '../../account/stores/profile'
import { useAuthStore } from '../../account/stores/auth'
import { localAccountScope } from '../../../platform/db'
import { http } from '../../../platform/http/client'
import { useToast } from '../../../shared/composables/useToast'
import { askConfirm } from '../../../shared/composables/useConfirm'
import { mdWeekLabel } from '../../../shared/utils/date'

const router = useRouter()
const nodes = useTimeNodesStore()
const profile = useProfileStore()
const auth = useAuthStore()
const { toast } = useToast()
const editing = ref(null)
const form = ref(null)
const saving = ref(false)
const dateInput = ref(null)
const dateError = ref(false)
const dateLabel = computed(() => {
  if (!form.value?.target_date) return ''
  try {
    return mdWeekLabel(form.value.target_date)
  } catch {
    return ''
  }
})
const motto = ref(auth.user?.custom_motto || '')
const nodeStates = {
  new: '待添加',
  saved: '已保存',
  different: '保留原安排',
  deleted: '已删除，不会恢复',
}
const templates = ref([])
const templatesFailed = ref(false)
const applyingKey = ref(null)
const scope = localAccountScope()
let mounted = true
const current = () => mounted && scope.isCurrent()
onBeforeUnmount(() => {
  mounted = false
})

onMounted(() => {
  nodes.load(true)
  loadTemplates()
})

async function loadTemplates() {
  if (!current()) return
  templates.value = []
  templatesFailed.value = false
  try {
    const result = await http.get('/v3/schedule-templates')
    if (current()) templates.value = result
  } catch {
    if (current()) templatesFailed.value = true
  }
}

// 仅保存与本人预览摘要绑定的随机操作号，重试须由本人再次点击。
const unconfirmed = new Map()
function operationFor(key) {
  let id = unconfirmed.get(key)
  try {
    id ||= sessionStorage.getItem(key)
  } catch {
    // 浏览器禁止存储时，当前页面内仍可按原编号重试。
  }
  if (!/^[a-zA-Z0-9_-]{12,64}$/.test(id || '')) {
    if (globalThis.crypto?.randomUUID) id = crypto.randomUUID()
    else if (globalThis.crypto?.getRandomValues) {
      const bytes = crypto.getRandomValues(new Uint8Array(16))
      id = Array.from(bytes, (value) => value.toString(16).padStart(2, '0')).join('')
    } else return null
  }
  unconfirmed.set(key, id)
  try {
    sessionStorage.setItem(key, id)
  } catch {
    // 仅使用内存。
  }
  return id
}
function forgetOperation(key) {
  if (!key) return
  unconfirmed.delete(key)
  try {
    sessionStorage.removeItem(key)
  } catch {
    // 存储不可用。
  }
}

async function applyTemplate(tpl) {
  if (!current() || applyingKey.value || tpl.preview === null) return
  applyingKey.value = tpl.key
  const key = tpl.preview && 'yanshi:template:' + tpl.preview.snapshot
  try {
    const choice = tpl.version ? { version: tpl.version } : {}
    if (tpl.preview) {
      choice.snapshot = tpl.preview.snapshot
      choice.operation_id = operationFor(key)
      if (!choice.operation_id)
        return toast('当前浏览器无法生成操作编号，请换用支持安全随机数的浏览器')
    }
    const res = await http.post(`/v3/schedule-templates/${tpl.key}/apply`, choice)
    if (!current()) return
    forgetOperation(key)
    toast(
      res.replayed
        ? `原申请已确认，首次生成 ${res.created} 个节点，当前安排以列表为准`
        : `已按考研日期生成 ${res.created} 个节点${res.skipped ? `，跳过 ${res.skipped} 个已建节点` : ''}`,
    )
    await Promise.all([nodes.load(true), loadTemplates()])
  } catch (e) {
    if (!current()) return
    if (e.status === 409) {
      forgetOperation(key)
      await loadTemplates()
    }
    if (current())
      toast(e.status ? e.message || '应用模板失败' : '结果未确认，请联网后重新点击原模板核对')
  } finally {
    applyingKey.value = null
  }
}

function edit(row) {
  dateError.value = false
  editing.value = row?.id || null
  form.value = row
    ? { ...row.value }
    : { node_name: '', target_date: '', show_on_home: true, custom_msg: '' }
}

async function save() {
  if (!form.value.node_name.trim()) {
    return toast('请填写名称和有效日期')
  }
  if (!/^\d{4}-\d{2}-\d{2}$/.test(form.value.target_date)) {
    const previousFocus = document.activeElement
    dateError.value = true
    await nextTick()
    if (document.activeElement === previousFocus) dateInput.value?.focus()
    return
  }
  if (saving.value) return
  saving.value = true
  try {
    await nodes.save(editing.value, { ...form.value, node_name: form.value.node_name.trim() })
    form.value = null
    toast('已保存，联网后同步至本人其他设备')
  } catch (e) {
    toast(e.message)
  } finally {
    saving.value = false
  }
}

async function remove(row) {
  if (!(await askConfirm('删除这个时间节点？'))) return
  try {
    await nodes.remove(row.id)
  } catch (e) {
    toast(e.message)
  }
}

async function saveMotto() {
  try {
    await profile.save({ custom_motto: motto.value })
    toast('个人寄语已保存')
  } catch (e) {
    toast(e.message)
  }
}
</script>

<template>
  <div class="tn-shell">
    <div class="nav tn-nav">
      <button aria-label="返回" class="back" @click="router.back()">
        <ArrowLeft :size="20" />
      </button>
      <div>
        <div class="nav-title">我的时间节点</div>
        <div class="nav-sub">仅本人可见，不参与小组共享</div>
      </div>
      <button class="btn btn-primary btn-sm tn-add" @click="edit(null)">
        <Plus :size="15" />新增节点
      </button>
    </div>

    <div class="page tn-page">
      <div class="tn-layout">
        <section class="card tn-list-card">
          <div class="tn-card-head">
            <div>
              <div class="tn-card-title">节点列表</div>
              <div class="tn-card-sub">预置日期是可修改、可删除的示例。</div>
            </div>
            <span class="tn-count">{{ nodes.list.length }} 个</span>
          </div>

          <div v-if="nodes.list.length" class="tn-list">
            <div v-for="row in nodes.list" :key="row.id" class="tn-row">
              <div class="tn-row-ic"><CalendarClock :size="17" /></div>
              <div class="tn-row-main">
                <div class="tn-row-title">
                  <span>{{ row.value.node_name }}</span>
                  <em :class="{ on: row.value.show_on_home }">{{
                    row.value.show_on_home ? '首页显示' : '仅此处'
                  }}</em>
                </div>
                <div class="tn-row-date tnum">{{ row.value.target_date }}</div>
                <div v-if="row.value.custom_msg" class="tn-row-msg">{{ row.value.custom_msg }}</div>
              </div>
              <div class="tn-row-actions">
                <button class="tn-act" @click="edit(row)"><Pencil :size="13" />编辑</button>
                <button class="tn-act danger" @click="remove(row)">
                  <Trash2 :size="13" />删除
                </button>
              </div>
            </div>
          </div>
          <div v-else class="tn-empty">
            <CalendarClock :size="28" />
            <p>还没有时间节点，添加考试、报名或阶段目标后，首页会按日期推进。</p>
            <button class="btn btn-outline btn-sm" @click="edit(null)">
              <Plus :size="14" />添加第一个节点
            </button>
          </div>
        </section>

        <aside class="card tn-motto">
          <div class="tn-card-title">我的专属长寄语</div>
          <div class="tn-card-sub">留空则显示随机文案或节点寄语。</div>
          <textarea
            v-model="motto"
            class="input tn-motto-input"
            maxlength="500"
            rows="4"
            placeholder="写一句给自己看的话…"
          ></textarea>
          <div class="tn-count-line">{{ motto.length }}/500</div>
          <button class="btn btn-primary btn-block btn-sm" @click="saveMotto">保存寄语</button>
        </aside>
      </div>

      <section class="card tn-templates">
        <div class="tn-card-head">
          <div>
            <div class="tn-card-title">官方节点模板</div>
            <div class="tn-card-sub">
              以下为本次从服务器读取的安排。重复应用只添加缺少的节点，保留已改动的安排。
            </div>
          </div>
        </div>
        <div v-if="templates.length" class="tn-tpl-grid">
          <div v-for="tpl in templates" :key="tpl.key" class="tn-tpl">
            <span class="tn-tpl-ic"><LayoutTemplate :size="17" /></span>
            <div class="tn-tpl-main">
              <strong
                >{{ tpl.name }} <span v-if="tpl.version">· 版本 {{ tpl.version }}</span> ·
                {{ tpl.items?.length || 0 }} 个节点</strong
              >
              <p>{{ tpl.description }}</p>
              <p v-if="tpl.preview">考试日期 {{ tpl.preview.exam_date }}</p>
              <p v-else-if="tpl.preview === null">请先在个人资料设置有效的考试日期。</p>
              <ul v-if="tpl.items?.length">
                <li v-for="(item, i) in tpl.items" :key="item.title">
                  <time v-if="tpl.preview">{{ tpl.preview.dates[i] }} · </time>{{ item.title }}
                  <span v-if="nodeStates[tpl.preview?.states?.[i]]"
                    >（{{ nodeStates[tpl.preview.states[i]] }}）</span
                  >
                </li>
              </ul>
            </div>
            <button
              class="btn btn-primary btn-sm tn-tpl-apply"
              :disabled="!!applyingKey || tpl.preview === null"
              @click="applyTemplate(tpl)"
            >
              {{ applyingKey === tpl.key ? '生成中…' : '应用模板' }}
            </button>
          </div>
        </div>
        <div v-else class="tn-empty">
          <LayoutTemplate :size="28" />
          <p>{{ templatesFailed ? '官方模板暂不可用，稍后再试。' : '正在加载官方模板…' }}</p>
        </div>
      </section>
    </div>

    <div v-if="form" class="mask tn-mask" @click.self="form = null">
      <div class="sheet tn-sheet">
        <div class="tn-sheet-head">
          <div>
            <div class="tn-sheet-title">{{ editing ? '编辑节点' : '新增节点' }}</div>
            <div class="tn-sheet-sub">日期到达后，首页会显示对应节点。</div>
          </div>
          <button class="tn-close" aria-label="关闭" @click="form = null"><X :size="18" /></button>
        </div>

        <label class="tn-field">
          <span>名称</span>
          <input
            v-model="form.node_name"
            class="input"
            maxlength="80"
            placeholder="如：考研初试、报名截止"
          />
        </label>
        <label class="tn-field">
          <span id="tn-date-label">日期</span>
          <input
            ref="dateInput"
            v-model="form.target_date"
            type="date"
            class="input"
            aria-labelledby="tn-date-label"
            :aria-invalid="dateError || undefined"
            :aria-describedby="dateError ? 'tn-date-error' : undefined"
            @input="dateError = false"
          />
          <span v-if="dateLabel" class="date-hint">{{ dateLabel }}</span>
        </label>
        <p v-if="dateError" id="tn-date-error">请选择有效日期</p>
        <div class="tn-switch-row">
          <span class="tn-switch-copy"
            ><strong id="tn-home-label">在首页展示</strong
            ><small id="tn-home-hint">开启后，首页会按日期展示这个节点</small></span
          >
          <button
            type="button"
            class="switch"
            role="switch"
            aria-labelledby="tn-home-label"
            aria-describedby="tn-home-hint"
            :aria-checked="form.show_on_home"
            :class="{ on: form.show_on_home }"
            @click="form.show_on_home = !form.show_on_home"
          >
            <i></i>
          </button>
        </div>
        <label class="tn-field">
          <span>节点寄语（可选）</span>
          <textarea
            v-model="form.custom_msg"
            class="input"
            maxlength="500"
            rows="3"
            placeholder="如：这一程，走到这里就好。"
          ></textarea>
          <div class="tn-count-line">{{ (form.custom_msg || '').length }}/500</div>
        </label>
        <div class="tn-sheet-actions">
          <button class="btn btn-primary" :disabled="saving" @click="save">
            {{ saving ? '保存中…' : '保存节点' }}
          </button>
          <button class="btn btn-ghost" @click="form = null">取消</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tn-shell {
  min-width: 0;
}
.back {
  border: none;
  background: #fff;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  display: grid;
  place-items: center;
  color: var(--sub);
  cursor: pointer;
  box-shadow: var(--shadow-soft);
  flex-shrink: 0;
}
.tn-add {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}
.tn-nav {
  flex-wrap: wrap;
}
.tn-page {
  max-width: 960px;
  margin: 0 auto;
}
.tn-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(280px, 0.65fr);
  gap: 18px;
  align-items: start;
}
.tn-card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 4px;
}
.tn-card-title {
  font-size: 15px;
  font-weight: 800;
}
.tn-card-sub {
  font-size: 12px;
  line-height: 1.6;
  color: var(--faint);
  margin-top: 3px;
}
.tn-count {
  flex-shrink: 0;
  font-size: 12px;
  color: var(--primary);
  background: #eef0fe;
  border-radius: 999px;
  padding: 3px 9px;
}
.tn-list {
  margin-top: 8px;
}
.tn-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 13px 0;
  border-bottom: 1px solid var(--line);
}
.tn-row:last-child {
  border-bottom: none;
  padding-bottom: 2px;
}
.tn-row-ic {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: #eef4fb;
  color: var(--primary);
  display: grid;
  place-items: center;
  flex-shrink: 0;
}
.tn-row-main {
  flex: 1;
  min-width: 0;
}
.tn-row-title {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
  font-size: 14px;
  font-weight: 700;
}
.tn-row-title em {
  font-style: normal;
  font-size: 11px;
  font-weight: 600;
  border-radius: 999px;
  padding: 2px 7px;
  color: var(--sub);
  background: #f1f4f8;
}
.tn-row-title em.on {
  color: var(--primary);
  background: #eef0fe;
}
.tn-row-date {
  margin-top: 3px;
  font-size: 12px;
  color: var(--faint);
  font-variant-numeric: tabular-nums;
}
.tn-row-msg {
  margin: 5px 0 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--sub);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.tn-row-actions {
  display: flex;
  gap: 2px;
  flex-shrink: 0;
}
.tn-act {
  border: none;
  background: transparent;
  color: var(--primary);
  font-size: 12px;
  padding: 5px 4px;
  display: inline-flex;
  align-items: center;
  gap: 2px;
  cursor: pointer;
}
.tn-act.danger {
  color: var(--tomato-deep);
}
.tn-empty {
  text-align: center;
  padding: 28px 12px 16px;
  color: var(--faint);
}
.tn-empty p {
  max-width: 320px;
  margin: 10px auto 12px;
  font-size: 13px;
  line-height: 1.7;
  color: var(--sub);
}
.tn-motto {
  position: sticky;
  top: calc(var(--notice-h, 0px) + 20px);
}
.tn-motto-input {
  margin-top: 10px;
  resize: vertical;
}
.tn-motto .btn {
  margin-top: 10px;
}
.tn-templates {
  margin-top: 18px;
}
.tn-tpl-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin-top: 12px;
}
.tn-tpl {
  display: flex;
  flex-direction: column;
  gap: 10px;
  border: 1px solid var(--line);
  border-radius: 14px;
  padding: 14px;
}
.tn-tpl-ic {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: #eef0fe;
  color: var(--primary);
  display: grid;
  place-items: center;
}
.tn-tpl-main {
  flex: 1;
  min-width: 0;
}
.tn-tpl-main strong {
  font-size: 14px;
}
.tn-tpl-main p {
  margin: 4px 0 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--sub);
}
.tn-tpl-main ul {
  margin: 8px 0 0;
  padding-left: 16px;
  font-size: 12px;
  line-height: 1.8;
  color: var(--sub);
}
.tn-tpl-apply {
  align-self: flex-start;
}
.tn-mask {
  position: fixed;
  inset: 0;
  z-index: 200;
  background: rgba(15, 23, 42, 0.45);
  display: flex;
  align-items: flex-end;
  justify-content: center;
}
.tn-sheet {
  width: 100%;
  max-width: 560px;
  background: #fff;
  border-radius: 22px 22px 0 0;
  padding: 20px 18px calc(22px + env(safe-area-inset-bottom));
  max-height: 88vh;
  overflow-y: auto;
}
.tn-sheet-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 8px;
}
.tn-sheet-title {
  font-size: 17px;
  font-weight: 800;
}
.tn-sheet-sub {
  margin-top: 4px;
  font-size: 12px;
  color: var(--faint);
}
.tn-close {
  width: 32px;
  height: 32px;
  border: 1px solid var(--line);
  border-radius: 50%;
  background: #fff;
  color: var(--sub);
  display: grid;
  place-items: center;
  cursor: pointer;
}
.tn-field {
  display: block;
  margin-top: 12px;
}
.tn-field > span {
  display: block;
  margin-bottom: 6px;
  font-size: 13px;
  color: var(--sub);
}
.date-hint {
  display: block;
  font-size: 13px;
  color: var(--primary);
  margin-top: 6px;
}
.tn-count-line {
  text-align: right;
  font-size: 12px;
  color: var(--faint);
  margin-top: 4px;
}
.tn-switch-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-top: 14px;
  padding: 12px 0;
  border-top: 1px solid var(--line);
  border-bottom: 1px solid var(--line);
}
.tn-switch-copy {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.tn-switch-copy strong {
  font-size: 14px;
  color: var(--ink);
}
.tn-switch-copy small {
  font-size: 12px;
  color: var(--faint);
}
.switch {
  position: relative;
  flex-shrink: 0;
  width: 48px;
  height: 28px;
  padding: 0;
  border: 0;
  border-radius: 999px;
  background: rgba(148, 163, 184, 0.4);
  cursor: pointer;
}
.switch i {
  position: absolute;
  top: 3px;
  left: 3px;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: #fff;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.2);
  transition: left 0.18s ease;
}
.switch.on {
  background: linear-gradient(135deg, #4f46e5, #8b5cf6);
}
.switch.on i {
  left: 23px;
}
.tn-sheet-actions {
  display: flex;
  gap: 10px;
  margin-top: 18px;
}
.tn-sheet-actions .btn {
  flex: 1;
}
@media (min-width: 960px) {
  .tn-nav,
  .tn-page {
    padding-left: 0;
    padding-right: 0;
  }
  .tn-nav {
    padding-top: 28px;
    max-width: 960px;
    margin: 0 auto;
  }
  .tn-mask {
    align-items: center;
    padding: 24px;
  }
  .tn-sheet {
    border-radius: 20px;
  }
}
@media (max-width: 760px) {
  .tn-layout {
    grid-template-columns: 1fr;
  }
  .tn-tpl-grid {
    grid-template-columns: 1fr;
  }
  .tn-motto {
    position: static;
  }
  .tn-sheet {
    max-width: 100%;
  }
}
</style>
