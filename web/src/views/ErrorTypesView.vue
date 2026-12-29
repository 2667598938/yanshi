<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, Plus, Pencil, Trash2, Check, X } from 'lucide-vue-next'
import { MISTAKE_REASONS as presets } from '../data/subjects'
import { useMistakeReasons } from '../composables/useMistakeReasons'
import { useToast } from '../composables/useToast'
import { askConfirm } from '../composables/useConfirm'

const router = useRouter()
const { toast } = useToast()

const newName = ref('')
const editing = ref(null)
const editName = ref('')
let confirmation
const { custom, notice, loading, saving, writable, ready, online, refresh, mutate } =
  useMistakeReasons(() => {
    confirmation?.abort()
    confirmation = null
    newName.value = editName.value = ''
    editing.value = null
  })

async function add() {
  if (!writable.value) return
  const name = newName.value.trim()
  if (!name) return toast('请输入类型名称')
  if (await mutate('create', null, name)) {
    newName.value = ''
    toast('已添加')
  }
}

function startEdit(row) {
  if (!writable.value) return
  editing.value = row
  editName.value = row.name
}

async function saveEdit() {
  if (!writable.value) return
  const name = editName.value.trim()
  if (!name) return toast('名称不能为空')
  if (await mutate('rename', editing.value, name)) {
    editing.value = null
    toast('已重命名')
  }
}

async function remove(row) {
  if (!writable.value || confirmation) return
  const control = new AbortController()
  confirmation = control
  const agreed = await askConfirm(`删除错误类型「${row.name}」？历史错题仍保留原名称。`, {
    signal: control.signal,
  })
  if (confirmation !== control) return
  confirmation = null
  if (agreed && (await mutate('remove', row))) toast('已删除')
}
</script>

<template>
  <div>
    <div class="nav">
      <button class="back" aria-label="返回" @click="router.back()">
        <ArrowLeft :size="20" />
      </button>
      <div class="nav-title">错误类型管理</div>
    </div>

    <div class="page">
      <div class="card">
        <div class="card-title">新增自定义类型</div>
        <div class="add-row">
          <input
            v-model="newName"
            :disabled="saving"
            aria-label="新增错误类型"
            class="input"
            maxlength="20"
            placeholder="如：单位换算"
            @keyup.enter="add"
          />
          <button class="btn btn-primary btn-sm" :disabled="!writable" @click="add">
            <Plus :size="15" />添加
          </button>
        </div>
        <div class="hint">最多 30 个，名称不能与已有类型重复。改名或删除不改变历史错题。</div>
      </div>

      <div v-if="notice" class="card notice" role="status">
        {{ notice }}
        <button
          v-if="online && !ready && !loading && !saving"
          class="btn btn-outline btn-sm"
          @click="refresh"
        >
          重试
        </button>
      </div>
      <div class="section-title">系统预置</div>
      <div class="card">
        <div class="chips">
          <span v-for="p in presets" :key="p.id" class="chip-static">{{ p.name }}</span>
        </div>
      </div>

      <div class="section-title">我的自定义</div>
      <div v-if="loading && !custom.length" class="empty">读取中…</div>
      <div v-else-if="!custom.length" class="empty">还没有自定义类型</div>
      <div v-else class="card list">
        <div v-for="row in custom" :key="row.id" class="row">
          <template v-if="editing?.id === row.id">
            <span
              v-if="editing.name !== row.name || editing.version !== row.version"
              class="hint"
              role="status"
            >
              当前名称为「{{ row.name }}」，请取消后重新编辑。
            </span>
            <input
              v-model="editName"
              :disabled="saving"
              aria-label="修改错误类型"
              class="input inline-input"
              maxlength="20"
              @keyup.enter="saveEdit()"
            />
            <button class="mini ok" :disabled="!writable" aria-label="保存名称" @click="saveEdit()">
              <Check :size="15" />
            </button>
            <button class="mini" :disabled="saving" aria-label="取消修改" @click="editing = null">
              <X :size="15" />
            </button>
          </template>
          <template v-else>
            <span class="row-name">{{ row.name }}</span>
            <button
              class="mini"
              :disabled="!writable"
              :aria-label="'重命名' + row.name"
              @click="startEdit(row)"
            >
              <Pencil :size="15" />
            </button>
            <button
              class="mini danger"
              :disabled="!writable"
              :aria-label="'删除' + row.name"
              @click="remove(row)"
            >
              <Trash2 :size="15" />
            </button>
          </template>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.back {
  border: none;
  background: #fff;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--sub);
  cursor: pointer;
  box-shadow: var(--shadow-soft);
}
.card-title {
  font-size: 14px;
  font-weight: 700;
  margin-bottom: 10px;
}
.add-row {
  display: flex;
  gap: 8px;
}
.add-row .input {
  flex: 1;
}
.hint {
  font-size: 12px;
  color: var(--faint);
  margin-top: 9px;
  line-height: 1.6;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.chip-static {
  background: #eef3f9;
  color: var(--sub);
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
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 11px 0;
  border-bottom: 1px solid var(--line);
}
.row:last-child {
  border-bottom: none;
}
.notice {
  font-size: 14px;
  line-height: 1.6;
  color: var(--sub);
}
.add-row .input,
.inline-input,
.row-name {
  min-width: 0;
  overflow-wrap: anywhere;
}
button:disabled {
  cursor: default;
  opacity: 0.45;
}
.row-name {
  flex: 1;
  font-size: 14px;
  font-weight: 600;
}
.inline-input {
  flex: 1;
  min-width: 0;
  padding: 8px 10px;
  font-size: 14px;
}
.row .hint {
  flex-basis: 100%;
  overflow-wrap: anywhere;
  color: var(--sub);
}
.mini {
  width: 34px;
  height: 34px;
  border-radius: 9px;
  border: 1px solid var(--line);
  background: #fff;
  color: var(--sub);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
.mini.ok {
  color: var(--green);
}
.mini.danger {
  color: var(--red);
}
</style>
