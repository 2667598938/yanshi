<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, Check } from 'lucide-vue-next'
import { resourceApi } from '../api'
import { useAuthStore } from '../stores/auth'
import { useToast } from '../composables/useToast'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const { toast } = useToast()

const CATEGORIES = ['英语', '数学', '政治', '专业课', '其他']
const editingId = computed(() => route.params.id ? Number(route.params.id) : null)
const loading = ref(false)
const saving = ref(false)
const revision=ref(null)
const form = ref({
  title: '', url: '', code: '', category: '英语', intro: '',personal_note:'',
  is_premium: false,
})

async function load() {
  if (!editingId.value) return
  loading.value = true
  try {
    const row = await resourceApi.get(editingId.value)
    revision.value=row.revision
    form.value = {
      title: row.title, url: row.url, code: row.code || '',
      category: row.category || '其他', intro: row.intro || '',personal_note:row.personal_note||'',
      is_premium: !!row.is_premium || !!row.premium_requested,
    }
  } catch (e) {
    toast(e.message)
    router.replace('/resources')
  } finally {
    loading.value = false
  }
}

async function save() {
  const f = form.value
  if (f.title.trim().length < 2) return toast('标题至少 2 个字')
  if (!/^https?:\/\//.test(f.url.trim())) return toast('链接需以 http:// 或 https:// 开头')
  saving.value = true
  try {
    const payload = {
      title: f.title.trim(), url: f.url.trim(), code: f.code.trim(),
      category: f.category, intro: f.intro.trim(),personal_note:f.personal_note.trim(),
      is_premium: !!f.is_premium,
      ...(editingId.value&&revision.value?{expected_revision:revision.value}:{}),
    }
    if (editingId.value) {
      const updated = await resourceApi.update(editingId.value, payload)
      toast(updated.review_status === 'pending' ? '已保存，当前版本待审核' : '已保存')
      router.replace(`/resources/${editingId.value}`)
    } else {
      const row = await resourceApi.create(payload)
      toast('已提交审核，通过后公开')
      router.replace(`/resources/${row.id}`)
    }
  } catch (e) {
    toast(e.message)
  } finally {
    saving.value = false
  }
}

onMounted(() => {
  if (!auth.isVip && !editingId.value) {
    toast('仅 VIP 可发布资料')
    router.replace('/vip')
    return
  }
  load()
})
</script>

<template>
  <div>
    <div class="nav">
      <button class="back" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div class="nav-title">{{ editingId ? '编辑资料' : '发布资料' }}</div>
    </div>

    <div class="page">
      <div v-if="loading" class="empty">读取中…</div>
      <div v-else class="card"><p>资料需审核通过后公开。修改已有公开资料时，旧版保留到新版通过。</p>
        <div class="form-group-title">仅本人可见</div>
        <label class="field"><span>个人备注（仅本人可见）</span><textarea v-model="form.personal_note" class="input" maxlength="1000"></textarea></label>
        <div class="form-group-title">公开内容</div>
        <label class="field">
          <span>标题 <i class="req" aria-hidden="true">*</i></span>
          <input v-model="form.title" class="input" maxlength="80" placeholder="如：英语真题精析 2010-2026" />
        </label>
        <label class="field">
          <span>外部网盘链接 <i class="req" aria-hidden="true">*</i></span>
          <input v-model="form.url" class="input" maxlength="600" placeholder="https://pan.quark.cn/s/..." />
          <span class="field-hint">站内不存储文件，只保存这个外部链接；发布后他人点击将在新窗口打开。</span>
        </label>
        <label class="field">
          <span>提取码（可空）</span>
          <input v-model="form.code" class="input" maxlength="20" placeholder="如 x7k2" />
        </label>
        <label class="field">
          <span>分类</span>
          <div class="cat-row">
            <button
              v-for="c in CATEGORIES"
              :key="c"
              class="cat-chip"
              :class="{ on: form.category === c }"
              @click="form.category = c"
            >{{ c }}</button>
          </div>
        </label>
        <label class="field">
          <span>简介（可空）</span>
          <textarea v-model="form.intro" class="ta" rows="3" maxlength="300" placeholder="简单说明资料内容与适用阶段"></textarea>
        </label>
        <label class="field check-field">
          <span><input v-model="form.is_premium" type="checkbox" /> 申请标记为精品</span>
          <span class="field-hint">精品资料需经审核批准后才生效；批准后非 VIP 仅看得到脱敏链接与付费提示，不做新支付。</span>
        </label>
        <button class="btn btn-primary btn-block mt16" :disabled="saving" @click="save">
          <Check :size="17" />{{ saving ? '保存中…' : editingId ? '保存修改' : '发布' }}
        </button>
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
.field { display: flex; flex-direction: column; gap: 6px; margin-bottom: 13px; }
.field > span { font-size: 14px; color: var(--sub); }
.req { color: var(--red); font-style: normal; font-weight: 700; }
.form-group-title { font-size: 13px; font-weight: 700; color: var(--faint); margin: 16px 0 10px; padding-top: 14px; border-top: 1px solid var(--line); }
.form-group-title:first-of-type { margin-top: 4px; padding-top: 0; border-top: none; }
.field-hint { font-size: 12px !important; color: var(--faint) !important; line-height: 1.6; }
.cat-row { display: flex; flex-wrap: wrap; gap: 7px; }
.cat-chip {
  border: 1.5px solid var(--line);
  background: #fff;
  color: var(--sub);
  border-radius: 999px;
  padding: 7px 13px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
}
.cat-chip.on { border-color: transparent; background: var(--primary); color: #fff; }
.ta {
  width: 100%;
  box-sizing: border-box;
  border: 1.5px solid var(--line);
  border-radius: 12px;
  padding: 11px 13px;
  font-size: 14px;
  font-family: inherit;
  color: var(--ink);
  background: #fff;
  resize: vertical;
  outline: none;
}
.ta:focus { border-color: var(--primary); }
</style>
