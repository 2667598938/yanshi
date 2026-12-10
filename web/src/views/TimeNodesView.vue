<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, CalendarClock, Pencil, Plus, Trash2, X, LayoutTemplate } from 'lucide-vue-next'
import { useTimeNodesStore } from '../stores/timeNodes'
import { useProfileStore } from '../stores/profile'
import { useAuthStore } from '../stores/auth'
import { http } from '../api/http'
import { useToast } from '../composables/useToast'
import { askConfirm } from '../composables/useConfirm'
import { mdWeekLabel } from '../utils/date'

const router = useRouter()
const nodes = useTimeNodesStore()
const profile = useProfileStore()
const auth = useAuthStore()
const { toast } = useToast()
const editing = ref(null)
const form = ref(null)
const saving = ref(false)
const dateLabel = computed(() => {
  if (!form.value?.target_date) return ''
  try {
    return mdWeekLabel(form.value.target_date)
  } catch {
    return ''
  }
})
const motto = ref(auth.user?.custom_motto || '')
const templates = ref([])
const templatesFailed = ref(false)
const applyingKey = ref(null)

onMounted(() => {
  nodes.load(true)
  loadTemplates()
})

async function loadTemplates() {
  try {
    templates.value = await http.get('/v3/schedule-templates')
  } catch {
    templatesFailed.value = true
  }
}

async function applyTemplate(tpl) {
  if (applyingKey.value) return
  applyingKey.value = tpl.key
  try {
    const res = await http.post(`/v3/schedule-templates/${tpl.key}/apply`, {})
    toast(
      `已按考研日期生成 ${res.created} 个节点${res.skipped ? `，跳过 ${res.skipped} 个已建节点` : ''}`,
    )
    await nodes.load(true)
  } catch (e) {
    toast(e.message || '应用模板失败')
  } finally {
    applyingKey.value = null
  }
}

function edit(row) {
  editing.value = row?.id || null
  form.value = row
    ? { ...row.value }
    : { node_name: '', target_date: '', show_on_home: true, custom_msg: '' }
}

async function save() {
  if (!form.value.node_name.trim() || !/^\d{4}-\d{2}-\d{2}$/.test(form.value.target_date)) {
    return toast('请填写名称和有效日期')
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
  <div class="ub-page ub-page--narrow ub-arrive tn-shell">
    <div class="ub-page-head tn-nav">
      <button class="ub-icon-btn" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div>
        <div class="ub-title">我的时间节点</div>
        <div class="ub-subtitle">仅本人可见，不参与小组共享</div>
      </div>
      <button class="ub-btn ub-btn--primary ub-btn--sm tn-add" @click="edit(null)">
        <Plus :size="15" />新增节点
      </button>
    </div>

    <div class="tn-page">
      <div class="tn-layout">
        <section class="ub-card tn-list-card">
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
                <div class="tn-row-date ub-num">{{ row.value.target_date }}</div>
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
            <button class="ub-btn ub-btn--secondary ub-btn--sm" @click="edit(null)">
              <Plus :size="14" />添加第一个节点
            </button>
          </div>
        </section>

        <aside class="ub-card tn-motto">
          <div class="tn-card-title">我的专属长寄语</div>
          <div class="tn-card-sub">留空则显示随机文案或节点寄语。</div>
          <textarea
            v-model="motto"
            class="ub-textarea tn-motto-input"
            maxlength="500"
            rows="4"
            placeholder="写一句给自己看的话…"
          ></textarea>
          <div class="tn-count-line">{{ motto.length }}/500</div>
          <button class="ub-btn ub-btn--primary ub-btn--block ub-btn--sm" @click="saveMotto">保存寄语</button>
        </aside>
      </div>

      <section class="ub-card tn-templates">
        <div class="tn-card-head">
          <div>
            <div class="tn-card-title">官方节点模板</div>
            <div class="tn-card-sub">
              按考研日期换算生成真实时间节点；重复应用会跳过已建节点，不会重复生成。
            </div>
          </div>
        </div>
        <div v-if="templates.length" class="tn-tpl-grid">
          <div v-for="tpl in templates" :key="tpl.key" class="tn-tpl">
            <span class="tn-tpl-ic"><LayoutTemplate :size="17" /></span>
            <div class="tn-tpl-main">
              <strong>{{ tpl.name }} · {{ tpl.items?.length || 0 }} 个节点</strong>
              <p>{{ tpl.description }}</p>
              <ul v-if="tpl.items?.length">
                <li v-for="item in tpl.items" :key="item.title">{{ item.title }}</li>
              </ul>
            </div>
            <button
              class="ub-btn ub-btn--primary ub-btn--sm tn-tpl-apply"
              :disabled="applyingKey === tpl.key"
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
            class="ub-input"
            maxlength="80"
            placeholder="如：考研初试、报名截止"
          />
        </label>
        <label class="tn-field">
          <span>日期</span>
          <input v-model="form.target_date" type="date" class="ub-input" />
          <span v-if="dateLabel" class="date-hint">{{ dateLabel }}</span>
        </label>
        <div class="tn-switch-row">
          <span class="tn-switch-copy"
            ><strong>在首页展示</strong><small>开启后，首页会按日期展示这个节点</small></span
          >
          <button
            type="button"
            class="switch"
            role="switch"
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
            class="ub-textarea"
            maxlength="500"
            rows="3"
            placeholder="如：这一程，走到这里就好。"
          ></textarea>
          <div class="tn-count-line">{{ (form.custom_msg || '').length }}/500</div>
        </label>
        <div class="tn-sheet-actions">
          <button class="ub-btn ub-btn--primary" :disabled="saving" @click="save">
            {{ saving ? '保存中…' : '保存节点' }}
          </button>
          <button class="ub-btn ub-btn--ghost" @click="form = null">取消</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tn-shell {
  min-width: 0;
}
.ub-icon-btn {
  border: none;
  background: var(--ub-surface);
  width: 36px;
  height: 36px;
  border-radius: 10px;
  display: grid;
  place-items: center;
  color: var(--ub-sub);
  cursor: pointer;
  box-shadow: var(--ub-shadow-card);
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
  color: var(--ub-faint);
  margin-top: 3px;
}
.tn-count {
  flex-shrink: 0;
  font-size: 12px;
  color: var(--ub-blue);
  background: var(--ub-surface-soft);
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
  border-bottom: 1px solid var(--ub-border);
}
.tn-row:last-child {
  border-bottom: none;
  padding-bottom: 2px;
}
.tn-row-ic {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: var(--ub-surface-soft);
  color: var(--ub-blue);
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
  color: var(--ub-sub);
  background: var(--ub-surface-soft);
}
.tn-row-title em.on {
  color: var(--ub-blue);
  background: var(--ub-surface-soft);
}
.tn-row-date {
  margin-top: 3px;
  font-size: 12px;
  color: var(--ub-faint);
  font-variant-numeric: tabular-nums;
}
.tn-row-msg {
  margin: 5px 0 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--ub-sub);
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
  color: var(--ub-blue);
  font-size: 12px;
  padding: 5px 4px;
  display: inline-flex;
  align-items: center;
  gap: 2px;
  cursor: pointer;
}
.tn-act.danger {
  color: var(--ub-danger);
}
.tn-empty {
  text-align: center;
  padding: 28px 12px 16px;
  color: var(--ub-faint);
}
.tn-empty p {
  max-width: 320px;
  margin: 10px auto 12px;
  font-size: 13px;
  line-height: 1.7;
  color: var(--ub-sub);
}
.tn-motto {
  position: sticky;
  top: calc(var(--notice-h, 0px) + 20px);
}
.tn-motto-input {
  margin-top: 10px;
  resize: vertical;
}
.tn-motto .ub-btn {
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
  border: 1px solid var(--ub-border);
  border-radius: 14px;
  padding: 14px;
}
.tn-tpl-ic {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: var(--ub-surface-soft);
  color: var(--ub-blue);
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
  color: var(--ub-sub);
}
.tn-tpl-main ul {
  margin: 8px 0 0;
  padding-left: 16px;
  font-size: 12px;
  line-height: 1.8;
  color: var(--ub-sub);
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
  background: var(--ub-surface);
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
  color: var(--ub-faint);
}
.tn-close {
  width: 32px;
  height: 32px;
  border: 1px solid var(--ub-border);
  border-radius: 50%;
  background: var(--ub-surface);
  color: var(--ub-sub);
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
  color: var(--ub-sub);
}
.date-hint {
  display: block;
  font-size: 13px;
  color: var(--ub-blue);
  margin-top: 6px;
}
.tn-count-line {
  text-align: right;
  font-size: 12px;
  color: var(--ub-faint);
  margin-top: 4px;
}
.tn-switch-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-top: 14px;
  padding: 12px 0;
  border-top: 1px solid var(--ub-border);
  border-bottom: 1px solid var(--ub-border);
}
.tn-switch-copy {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.tn-switch-copy strong {
  font-size: 14px;
  color: var(--ub-ink);
}
.tn-switch-copy small {
  font-size: 12px;
  color: var(--ub-faint);
}
.switch {
  position: relative;
  flex-shrink: 0;
  width: 48px;
  height: 28px;
  padding: 0;
  border: 0;
  border-radius: 999px;
  background: var(--ub-faint);
  cursor: pointer;
}
.switch i {
  position: absolute;
  top: 3px;
  left: 3px;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: var(--ub-surface);
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.2);
  transition: left 0.18s ease;
}
.switch.on {
  background: linear-gradient(135deg, var(--ub-blue), var(--ub-blue));
}
.switch.on i {
  left: 23px;
}
.tn-sheet-actions {
  display: flex;
  gap: 10px;
  margin-top: 18px;
}
.tn-sheet-actions .ub-btn {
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
/* ===== Unbound 全站补齐（A 组学习类）：与批准页同一套令牌/共享类 =====
   页面骨架、标题层级、焦点、触控、弹层与减少动态在此收口；
   颜色一律 var(--ub-*)，深色随令牌切换，不写页面级深色色值。 */
.ub-page {
  min-height: calc(100dvh - var(--tabbar-h, 0px));
}
.ub-page-head {
  justify-content: flex-start;
  align-items: flex-start;
}
.ub-page-head > div {
  flex: 1;
  min-width: 0;
}
.ub-title {
  font-size: clamp(24px, 3vw, 32px);
}
.ub-page-head .ub-icon-btn {
  width: var(--ub-touch-min);
  height: var(--ub-touch-min);
  flex: none;
}
.ub-subtitle {
  margin-top: var(--ub-space-1);
  font-size: var(--ub-text-sm);
  line-height: var(--ub-leading-snug);
}
.ub-label {
  display: block;
  margin: var(--ub-space-4) 0 var(--ub-space-2);
}
.ub-field > .ub-label,
.ub-field > span {
  margin: 0;
}
:where(button, a, input, select, textarea, summary, [tabindex]):focus-visible {
  outline: 2px solid var(--ub-focus);
  outline-offset: 3px;
}
input[type='checkbox'],
input[type='radio'],
input[type='range'] {
  accent-color: var(--ub-blue);
}
.sheet {
  background: var(--ub-surface);
  color: var(--ub-ink);
  border: 1px solid var(--ub-border);
  box-shadow: var(--ub-shadow-raised);
}
.sheet-title {
  font-size: var(--ub-text-xl);
  font-weight: var(--ub-weight-heading);
  letter-spacing: var(--ub-tracking-tight);
  color: var(--ub-ink);
}
.mask {
  background: rgba(15, 23, 42, 0.42);
}
@media (prefers-reduced-motion: reduce) {
  :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}

.tn-act,
.tn-close {
  min-height: var(--ub-touch-min);
}
</style>
