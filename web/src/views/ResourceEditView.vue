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
const editingId = computed(() => (route.params.id ? Number(route.params.id) : null))
const loading = ref(false)
const saving = ref(false)
const revision = ref(null)
const form = ref({
  title: '',
  url: '',
  code: '',
  category: '英语',
  intro: '',
  personal_note: '',
  is_premium: false,
})

async function load() {
  if (!editingId.value) return
  loading.value = true
  try {
    const row = await resourceApi.get(editingId.value)
    revision.value = row.revision
    form.value = {
      title: row.title,
      url: row.url,
      code: row.code || '',
      category: row.category || '其他',
      intro: row.intro || '',
      personal_note: row.personal_note || '',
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
      title: f.title.trim(),
      url: f.url.trim(),
      code: f.code.trim(),
      category: f.category,
      intro: f.intro.trim(),
      personal_note: f.personal_note.trim(),
      is_premium: !!f.is_premium,
      ...(editingId.value && revision.value ? { expected_revision: revision.value } : {}),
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
  <div class="b-root">
    <div class="b-nav">
      <button class="ub-icon-btn" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div class="b-nav-title">{{ editingId ? '编辑资料' : '发布资料' }}</div>
    </div>

    <div class="ub-page ub-page--narrow b-page">
      <div v-if="loading" class="ub-empty">读取中…</div>
      <div v-else class="ub-card b-edit-card">
        <p class="edit-lead">资料需审核通过后公开。修改已有公开资料时，旧版保留到新版通过。</p>
        <label class="ub-field">
          <span>标题</span>
          <input
            v-model="form.title"
            class="ub-input"
            maxlength="80"
            placeholder="如：英语真题精析 2010-2026"
          />
        </label>
        <label class="ub-field">
          <span>外部网盘链接</span>
          <input
            v-model="form.url"
            class="ub-input"
            maxlength="600"
            placeholder="https://pan.quark.cn/s/..."
          />
          <span class="ub-field-hint"
            >站内不存储文件，只保存这个外部链接；发布后他人点击将在新窗口打开。</span
          >
        </label>
        <div class="form-row">
          <label class="ub-field">
            <span>提取码（可空）</span>
            <input v-model="form.code" class="ub-input" maxlength="20" placeholder="如 x7k2" />
          </label>
          <div class="ub-field">
            <span>分类</span>
            <div class="cat-row">
              <button
                v-for="c in CATEGORIES"
                :key="c"
                class="ub-pill"
                :class="{ 'is-active': form.category === c }"
                @click="form.category = c"
              >
                {{ c }}
              </button>
            </div>
          </div>
        </div>
        <label class="ub-field">
          <span>简介（可空）</span>
          <textarea
            v-model="form.intro"
            class="ub-textarea"
            rows="3"
            maxlength="300"
            placeholder="简单说明资料内容与适用阶段"
          ></textarea>
        </label>
        <label class="ub-field">
          <span>个人备注（仅本人可见）</span>
          <textarea
            v-model="form.personal_note"
            class="ub-textarea"
            rows="2"
            maxlength="1000"
            placeholder="记给自己看的版本、来源或补充说明"
          ></textarea>
        </label>
        <label class="ub-field check-field">
          <span><input v-model="form.is_premium" type="checkbox" /> 申请标记为精品</span>
          <span class="ub-field-hint"
            >精品资料需经审核批准后才生效；批准后非 VIP
            仅看得到脱敏链接与付费提示，不做新支付。</span
          >
        </label>
      </div>

      <div class="save-bar">
        <button class="ub-btn ub-btn--primary ub-btn--block" :disabled="saving" @click="save">
          <Check :size="17" />{{ saving ? '保存中…' : editingId ? '保存修改' : '发布' }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.b-page {
  padding-bottom: 96px;
}
.b-edit-card {
  max-width: 760px;
  margin: 0 auto;
}
.edit-lead {
  margin: 0 0 14px;
  font-size: 13px;
  line-height: 1.7;
  color: var(--ub-sub);
}
.form-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(220px, 0.8fr);
  gap: 14px;
}
.form-row .ub-field {
  margin-bottom: 13px;
}
.save-bar {
  position: sticky;
  bottom: 12px;
  z-index: 2;
  max-width: 760px;
  margin: 14px auto 0;
  padding-top: 6px;
  background: linear-gradient(180deg, transparent, var(--ub-canvas) 35%);
}
@media (min-width: 960px) {
  .b-nav {
    max-width: 760px;
    margin: 0 auto;
    padding-left: 0;
    padding-right: 0;
    padding-top: 28px;
  }
  .save-bar {
    background: transparent;
  }
}
@media (max-width: 600px) {
  .form-row {
    grid-template-columns: 1fr;
    gap: 0;
  }
  .b-page {
    padding-bottom: calc(128px + env(safe-area-inset-bottom));
  }
  .save-bar {
    position: fixed;
    left: 0;
    right: 0;
    bottom: 0;
    margin: 0;
    padding: 10px 16px calc(10px + env(safe-area-inset-bottom));
    background: linear-gradient(180deg, transparent, var(--ub-canvas) 34%);
  }
  .save-bar .ub-btn {
    max-width: 760px;
    margin: 0 auto;
    min-height: 46px;
    box-shadow: var(--ub-shadow-hover);
  }
}
.b-root .ub-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 13px;
}
.b-root .ub-field > span:first-child {
  font-size: var(--ub-text-sm);
  font-weight: var(--ub-weight-semibold);
  color: var(--ub-ink);
}
.check-field > span:first-child { display: flex; align-items: center; gap: var(--ub-space-2); min-height: var(--ub-touch-min); }
.b-cat-row {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
}

/* Unbound B组：页面骨架（规范 §7）——布局差异留本地，颜色/圆角/阴影只引令牌 */
.b-root{background:var(--ub-canvas);color:var(--ub-ink);font-family:var(--ub-font-sans);min-height:100%;}
.b-nav{display:flex;align-items:center;gap:var(--ub-space-3);max-width:1160px;margin-inline:auto;padding:var(--ub-space-5) var(--ub-page-pad) 0;box-sizing:border-box;}
.b-nav-title{flex:1;min-width:0;font-size:var(--ub-text-xl);font-weight:var(--ub-weight-heading);letter-spacing:var(--ub-tracking-tight);line-height:var(--ub-leading-tight);color:var(--ub-ink);overflow-wrap:anywhere;}
.b-nav-sub{font-size:var(--ub-text-sm);color:var(--ub-faint);margin-top:2px;}
.b-nav-actions{display:flex;gap:var(--ub-space-2);}
.b-page{padding-top:var(--ub-space-4);padding-bottom:calc(var(--tabbar-h,0px) + var(--ub-space-8));}
.b-mt8{margin-top:var(--ub-space-2);}
.b-mt16{margin-top:var(--ub-space-4);}
.b-section-title{margin:var(--ub-space-6) 0 var(--ub-space-3);}
.b-danger{color:var(--ub-danger);}
.b-mask{position:fixed;inset:0;z-index:120;display:flex;align-items:flex-end;justify-content:center;background:rgba(23,38,60,.44);padding:var(--ub-space-4);box-sizing:border-box;}
.b-sheet{box-sizing:border-box;width:100%;max-width:560px;max-height:calc(100dvh - 32px);overflow-y:auto;background:var(--ub-surface);color:var(--ub-ink);border:1px solid var(--ub-border);border-radius:var(--ub-radius-2xl);box-shadow:var(--ub-shadow-raised);padding:var(--ub-space-6);animation:ub-b-sheet-in var(--ub-duration-control) var(--ub-ease-control) both;}
.b-sheet-title{font-size:var(--ub-text-xl);font-weight:var(--ub-weight-heading);letter-spacing:var(--ub-tracking-tight);margin-bottom:var(--ub-space-4);}
.b-sheet-tip{color:var(--ub-sub);font-size:var(--ub-text-sm);line-height:var(--ub-leading-normal);}
.b-sheet-foot{display:flex;gap:var(--ub-space-3);justify-content:flex-end;flex-wrap:wrap;margin-top:var(--ub-space-5);}
@keyframes ub-b-sheet-in{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:none}}
.b-root :is(a,button,input,textarea,select,[tabindex]):focus-visible{outline:2px solid var(--ub-focus);outline-offset:3px;}
.b-root :is(button,a,[role='button']){-webkit-tap-highlight-color:transparent;}
.b-root input[type='checkbox'],.b-root input[type='radio']{width:20px;height:20px;accent-color:var(--ub-blue);flex-shrink:0;}
@media (max-width:720px){.b-nav{padding-inline:var(--ub-space-4);}.b-sheet{padding:var(--ub-space-5);border-radius:var(--ub-radius-xl);}}
@media (prefers-reduced-motion:reduce){.b-root :where(*,*::before,*::after){animation:none!important;transition:none!important;}}
</style>
