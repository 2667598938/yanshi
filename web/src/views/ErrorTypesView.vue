<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, Plus, Pencil, Trash2, Check, X } from 'lucide-vue-next'
import { errorTypeApi } from '../api'
import { useToast } from '../composables/useToast'
import { askConfirm } from '../composables/useConfirm'

const router = useRouter()
const { toast } = useToast()

const presets = ref([])
const custom = ref([])
const newName = ref('')
const editingId = ref(null)
const editName = ref('')
const loading = ref(true)
const saving = ref(false)

async function load() {
  try {
    const data = await errorTypeApi.list()
    presets.value = data.presets || []
    custom.value = data.custom || []
  } catch (e) {
    toast(e.message)
  } finally {
    loading.value = false
  }
}

async function add() {
  const name = newName.value.trim()
  if (!name) return toast('请输入类型名称')
  saving.value = true
  try {
    const row = await errorTypeApi.create(name)
    custom.value.push(row)
    newName.value = ''
    toast('已添加')
  } catch (e) {
    toast(e.message)
  } finally {
    saving.value = false
  }
}

function startEdit(row) {
  editingId.value = row.id
  editName.value = row.name
}

async function saveEdit(row) {
  const name = editName.value.trim()
  if (!name) return toast('名称不能为空')
  try {
    const next = await errorTypeApi.rename(row.id, name)
    Object.assign(row, next)
    editingId.value = null
    toast('已重命名')
  } catch (e) {
    toast(e.message)
  }
}

async function remove(row) {
  if (!(await askConfirm(`删除错误类型「${row.name}」？历史错题仍保留原名称。`))) return
  try {
    await errorTypeApi.remove(row.id)
    custom.value = custom.value.filter((x) => x.id !== row.id)
    toast('已删除')
  } catch (e) {
    toast(e.message)
  }
}

onMounted(load)
</script>

<template>
  <div class="ub-page ub-page--narrow ub-arrive error-types-page">
    <div class="ub-page-head">
      <button class="ub-icon-btn" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div class="ub-title">错误类型管理</div>
    </div>

    <div class="page-main">
      <div class="ub-card">
        <div class="ub-section-title">新增自定义类型</div>
        <div class="add-row">
          <input
            v-model="newName"
            class="ub-input"
            maxlength="20"
            placeholder="如：单位换算"
            @keyup.enter="add"
          />
          <button class="ub-btn ub-btn--primary ub-btn--sm" :disabled="saving" @click="add">
            <Plus :size="15" />添加
          </button>
        </div>
        <div class="hint ub-text-faint">最多 30 个，名称不可重复；删除类型不会影响已记录的错题。</div>
      </div>

      <div class="ub-section-title">系统预置</div>
      <div class="ub-card">
        <div class="chips">
          <span v-for="p in presets" :key="p.id" class="ub-tag">{{ p.name }}</span>
        </div>
      </div>

      <div class="ub-section-title">我的自定义</div>
      <div v-if="loading" class="ub-empty"><span class="ub-spinner" aria-hidden="true"></span>读取中…</div>
      <div v-else-if="!custom.length" class="ub-empty">还没有自定义类型</div>
      <div v-else class="ub-card list">
        <div v-for="row in custom" :key="row.id" class="row">
          <template v-if="editingId === row.id">
            <input
              v-model="editName"
              class="ub-input inline-input"
              maxlength="20"
              @keyup.enter="saveEdit(row)"
            />
            <button class="mini ok" @click="saveEdit(row)"><Check :size="15" /></button>
            <button class="mini" @click="editingId = null"><X :size="15" /></button>
          </template>
          <template v-else>
            <span class="row-name">{{ row.name }}</span>
            <button class="mini" @click="startEdit(row)"><Pencil :size="15" /></button>
            <button class="mini danger" @click="remove(row)"><Trash2 :size="15" /></button>
          </template>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.ub-icon-btn {
  border: none;
  background: var(--ub-surface);
  width: 36px;
  height: 36px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--ub-sub);
  cursor: pointer;
  box-shadow: var(--ub-shadow-card);
}
.ub-section-title {
  font-size: 14px;
  font-weight: 700;
  margin-bottom: 10px;
}
.add-row {
  display: flex;
  gap: 8px;
}
.add-row .ub-input {
  flex: 1;
}
.hint {
  font-size: 12px;
  color: var(--ub-faint);
  margin-top: 9px;
  line-height: 1.6;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.ub-tag {
  background: var(--ub-surface-soft);
  color: var(--ub-sub);
  border-radius: 999px;
  padding: 6px 13px;
  font-size: 14px;
  font-weight: 600;
}
.list {
  padding: 2px 16px;
}
.row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 11px 0;
  border-bottom: 1px solid var(--ub-border);
}
.row:last-child {
  border-bottom: none;
}
.row-name {
  flex: 1;
  font-size: 14px;
  font-weight: 600;
}
.inline-input {
  flex: 1;
  padding: 8px 10px;
  font-size: 14px;
}
.mini {
  width: 34px;
  height: 34px;
  border-radius: 9px;
  border: 1px solid var(--ub-border);
  background: var(--ub-surface);
  color: var(--ub-sub);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
.mini.ok {
  color: var(--ub-success);
}
.mini.danger {
  color: var(--ub-danger);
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

.error-types-page .ub-section-title {
  margin: var(--ub-space-6) 0 var(--ub-space-3);
}
.error-types-page .ub-card .ub-section-title {
  margin: 0 0 var(--ub-space-3);
}
.mini {
  width: var(--ub-touch-min);
  height: var(--ub-touch-min);
  border-radius: var(--ub-radius-md);
}
</style>
