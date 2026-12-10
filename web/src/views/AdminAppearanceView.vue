<script setup>
import './admin-unbound.css'
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowLeft,
  Check,
  Eye,
  History,
  Image,
  Palette,
  RefreshCw,
  RotateCcw,
  Save,
  Send,
  Sparkles,
} from 'lucide-vue-next'
import { adminAppearanceApi } from '../api'
import { DEFAULT_APPEARANCE, useAppearanceStore } from '../stores/appearance'
import { useToast } from '../composables/useToast'

const router = useRouter()
const { toast } = useToast()
const appearance = useAppearanceStore()
const loading = ref(true)
const saving = ref(false)
const publishing = ref(false)
const versions = ref([])
const currentVersion = ref(0)
const draftId = ref(null)
const form = reactive({ ...DEFAULT_APPEARANCE, name: '' })

const current = computed(() => versions.value.find((row) => row.is_current) || null)
const statusLabel = { draft: '草稿', published: '已发布', archived: '历史' }
const previewStyle = computed(() => ({
  '--preview-primary': form.primary_color,
  '--preview-accent': form.accent_color,
  '--preview-bg': form.background_color,
  '--preview-wash': form.wash_color,
}))

function fill(config) {
  Object.assign(form, DEFAULT_APPEARANCE, config || {})
}
function loadCurrent() {
  draftId.value = null
  form.name = ''
  fill(current.value?.config || DEFAULT_APPEARANCE)
}
function newDraft() {
  loadCurrent()
  form.name = `装修 v${currentVersion.value + 1}`
  draftId.value = null
}
async function load() {
  loading.value = true
  try {
    const data = await adminAppearanceApi.list()
    versions.value = data.versions || []
    currentVersion.value = data.current_version || 0
    if (draftId.value) {
      const editing = versions.value.find((row) => row.id === draftId.value)
      if (editing) fill(editing.config)
    } else {
      loadCurrent()
    }
  } catch (e) {
    toast(e.message)
  } finally {
    loading.value = false
  }
}
function openDraft(row) {
  draftId.value = row.id
  form.name = row.name
  fill(row.config)
}
function payload() {
  return {
    name: form.name.trim() || `装修 v${currentVersion.value + 1}`,
    config: Object.fromEntries(Object.keys(DEFAULT_APPEARANCE).map((key) => [key, form[key]])),
  }
}
async function saveDraft({ quiet = false } = {}) {
  saving.value = true
  try {
    let saved
    if (draftId.value) saved = await adminAppearanceApi.patch(draftId.value, payload())
    else saved = await adminAppearanceApi.create(payload())
    draftId.value = saved.id
    form.name = saved.name
    fill(saved.config)
    if (!quiet) toast('装修草稿已保存')
    await load()
    return saved
  } catch (e) {
    toast(e.message)
    return null
  } finally {
    saving.value = false
  }
}
async function publish() {
  publishing.value = true
  try {
    const saved = await saveDraft({ quiet: true })
    if (!saved) return
    const row = await adminAppearanceApi.publish(saved.id)
    toast(`装修已发布为 v${row.version}`)
    draftId.value = null
    await load()
    await appearance.load()
  } catch (e) {
    toast(e.message)
  } finally {
    publishing.value = false
  }
}
async function rollback(row) {
  try {
    const result = await adminAppearanceApi.rollback(row.id)
    toast(`已回滚为 v${result.version}，内容来自 v${row.version}`)
    draftId.value = null
    await load()
    await appearance.load()
  } catch (e) {
    toast(e.message)
  }
}
onMounted(load)
</script>

<template>
  <div class="ub-studio ub-page ub-admin">
    <div class="nav">
      <button class="icon ub-icon-btn" @click="router.push('/admin')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">网站装修</div>
      <button class="icon ub-icon-btn" :disabled="loading" @click="load"><RefreshCw :size="18" /></button>
    </div>
    <div class="page">
      <div class="intro">
        <div>
          <h2>把站点改成你的样子</h2>
          <p>
            品牌名、导航、首页主视觉、配色和页脚统一由已发布版本决定；草稿可反复修改，发布后留历史，随时一键回滚。
          </p>
        </div>
        <button class="primary ub-btn ub-btn--primary" @click="newDraft"><Sparkles :size="15" /> 新建草稿</button>
      </div>

      <div v-if="loading" class="ub-empty">读取中…</div>
      <template v-else>
        <section class="current ub-card">
          <div>
            <span class="ub-eyebrow">当前线上版本</span>
            <h3>
              {{ current ? `v${current.version} · ${current.name}` : 'v0 · 内置默认装修' }}
              <span v-if="current" class="ub-tag published">已发布</span>
            </h3>
            <p v-if="current">发布于 {{ current.published_at?.replace('T', ' ').slice(0, 16) }}</p>
            <p v-else>还没有发布过装修版本，用户正在看到系统默认品牌。</p>
          </div>
          <button v-if="current" class="ghost ub-btn ub-btn--ghost" @click="newDraft">
            <History :size="14" /> 以此为底稿
          </button>
        </section>

        <div class="workspace">
          <section class="ub-card editor">
            <div class="section-head">
              <div>
                <span class="ub-eyebrow">装修编辑器</span>
                <h3>{{ draftId ? `编辑草稿 #${draftId}` : '未保存的新草稿' }}</h3>
              </div>
              <span v-if="draftId" class="ub-tag draft">草稿</span>
            </div>

            <div class="field-group">
              <h4><Palette :size="15" /> 品牌与配色</h4>
              <div class="grid">
                <label
                  >版本名称<input v-model="form.name" maxlength="60" placeholder="例如：冬日蓝"
                /></label>
                <label>品牌名称<input v-model="form.brand_name" maxlength="30" required /></label>
                <label class="wide">品牌标语<input v-model="form.tagline" maxlength="60" /></label>
                <label class="wide"
                  >导航副标题<input v-model="form.nav_subtitle" maxlength="40"
                /></label>
                <label class="color"
                  >主色<input v-model="form.primary_color" type="color" /><code>{{
                    form.primary_color
                  }}</code></label
                >
                <label class="color"
                  >强调色<input v-model="form.accent_color" type="color" /><code>{{
                    form.accent_color
                  }}</code></label
                >
                <label class="color"
                  >背景色<input v-model="form.background_color" type="color" /><code>{{
                    form.background_color
                  }}</code></label
                >
                <label class="color"
                  >氛围色<input v-model="form.wash_color" type="color" /><code>{{
                    form.wash_color
                  }}</code></label
                >
              </div>
            </div>

            <div class="field-group">
              <h4><Sparkles :size="15" /> 首页主视觉</h4>
              <label class="check"
                ><input v-model="form.show_home_hero" type="checkbox" />
                在登录后的首页展示主视觉横幅</label
              >
              <div class="grid">
                <label class="wide">主标题<input v-model="form.hero_title" maxlength="80" /></label>
                <label class="wide"
                  >副标题<textarea v-model="form.hero_subtitle" rows="2" maxlength="200"></textarea>
                </label>
                <label class="wide"
                  >主图地址<input
                    v-model="form.hero_image_url"
                    maxlength="500"
                    placeholder="https://… 或 /brand/hero.jpg，留空使用几何装饰"
                /></label>
                <label>按钮文案<input v-model="form.hero_cta_label" maxlength="20" /></label>
                <label
                  >按钮路径<input v-model="form.hero_cta_path" maxlength="120" placeholder="/focus"
                /></label>
              </div>
            </div>

            <div class="field-group">
              <h4><Image :size="15" /> 页脚</h4>
              <label>页脚文案<input v-model="form.footer_text" maxlength="200" /> </label>
            </div>

            <div class="actions end">
              <button class="ghost ub-btn ub-btn--ghost" :disabled="saving" @click="saveDraft()">
                <Save :size="14" /> {{ saving ? '保存中…' : '保存草稿' }}
              </button>
              <button class="primary ub-btn ub-btn--primary" :disabled="publishing" @click="publish">
                <Send :size="14" /> {{ publishing ? '发布中…' : '保存并发布' }}
              </button>
            </div>
          </section>

          <aside class="preview-wrap">
            <div class="preview-head"><Eye :size="14" /> 实时预览</div>
            <div class="preview" :style="previewStyle">
              <div class="preview-nav">
                <span class="preview-mark">{{ form.brand_name.slice(0, 1) || '研' }}</span>
                <strong>{{ form.brand_name || '未命名站点' }}</strong>
                <em>{{ form.nav_subtitle }}</em>
              </div>
              <div v-if="form.show_home_hero" class="preview-hero">
                <small>{{ form.tagline }}</small>
                <h3>{{ form.hero_title || '首页主标题' }}</h3>
                <p>{{ form.hero_subtitle }}</p>
                <span v-if="form.hero_cta_label" class="preview-cta">{{
                  form.hero_cta_label
                }}</span>
              </div>
              <p v-else class="preview-off">首页主视觉未开启，用户不会看到横幅。</p>
              <div class="preview-body"><span></span><span></span><span></span></div>
              <div class="preview-footer">{{ form.footer_text }}</div>
            </div>
            <p class="preview-tip">预览只在本页生效，发布后才会影响真实用户。</p>
          </aside>
        </div>

        <section class="history ub-card">
          <div class="section-head">
            <div>
              <span class="ub-eyebrow">版本记录</span>
              <h3>发布与回滚</h3>
            </div>
          </div>
          <div v-if="!versions.length" class="ub-empty small">还没有装修版本，先新建一份草稿。</div>
          <div v-else class="version-list">
            <div
              v-for="row in versions"
              :key="row.id"
              class="version-row"
              :class="{ current: row.is_current }"
            >
              <span class="v-no">v{{ row.version }}</span>
              <div class="v-main">
                <strong>{{ row.name }}</strong>
                <p>
                  {{ row.created_at?.replace('T', ' ').slice(0, 16) }}
                  <span v-if="row.is_current">· 当前线上</span>
                </p>
              </div>
              <span class="ub-tag" :class="row.status">{{ statusLabel[row.status] }}</span>
              <button v-if="row.status === 'draft'" class="ghost ub-btn ub-btn--ghost" @click="openDraft(row)">
                编辑
              </button>
              <button
                v-if="row.status !== 'draft' && !row.is_current"
                class="ghost ub-btn ub-btn--ghost"
                @click="rollback(row)"
              >
                <RotateCcw :size="13" /> 回滚到此版本
              </button>
              <span v-if="row.status === 'published'" class="live"><Check :size="13" /> 线上</span>
            </div>
          </div>
        </section>

        <p class="fine">
          每个版本保存完整配置，发布时旧版本自动归档。回滚不会覆盖历史，而是复制所选版本并生成新的线上版本，便于审计。
        </p>
      </template>
    </div>
  </div>
</template>

<style scoped>
.page {
  max-width: 1180px;
  margin: 0 auto;
  padding: 14px 18px 80px;
}
.nav {
  position: sticky;
  top: 0;
  z-index: 5;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  background: var(--ub-canvas);
  border-bottom: 1px solid var(--ub-border);
}
.nav-title {
  flex: 1;
  font-weight: var(--ub-weight-heading);
}
.icon,
.ghost,
.primary {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  border: 0;
  border-radius: 10px;
  cursor: pointer;
}
.icon {
  width: 38px;
  height: 38px;
  justify-content: center;
  background: transparent;
  color: var(--ub-ink);
}
.ghost {
  padding: 9px 13px;
  background: rgba(255, 255, 255, 0.72);
  border: 1px solid var(--ub-border);
  color: var(--ub-blue);
  font-weight: 600;
}
.primary {
  padding: 10px 16px;
  background: linear-gradient(115deg, var(--ub-blue-deep), var(--ub-blue-bright));
  color: #fff;
  font-weight: var(--ub-weight-heading);
}
button:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.intro {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px;
  padding: 20px 2px;
}
.intro h2 {
  margin: 0 0 6px;
}
.intro p {
  max-width: 760px;
  margin: 0;
  color: var(--ub-sub);
  line-height: 1.7;
}
.ub-card {
  padding: 20px;
  border: 1px solid var(--ub-border);
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.72);
  box-shadow: 0 18px 45px -36px rgba(30, 27, 75, 0.5);
}
.current {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 16px;
}
.current h3 {
  margin: 6px 0;
}
.current p {
  margin: 0;
  color: var(--ub-faint);
  font-size: 12px;
}
.ub-eyebrow {
  color: var(--ub-faint);
  font-size: 11px;
  font-weight: var(--ub-weight-heading);
  letter-spacing: 0.1em;
  text-transform: uppercase;
}
.workspace {
  display: grid;
  grid-template-columns: minmax(0, 1.55fr) minmax(300px, 0.8fr);
  gap: 16px;
  align-items: start;
}
.editor {
  min-width: 0;
}
.section-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.section-head h3 {
  margin: 4px 0 0;
}
.field-group {
  padding: 16px 0 4px;
  border-top: 1px solid var(--ub-border);
  margin-top: 16px;
}
.field-group h4 {
  display: flex;
  align-items: center;
  gap: 7px;
  margin: 0 0 12px;
  font-size: 14px;
}
.grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
.grid label {
  display: flex;
  flex-direction: column;
  gap: 6px;
  color: var(--ub-sub);
  font-size: 12px;
  font-weight: 600;
}
.grid .wide {
  grid-column: 1 / -1;
}
.grid input:not([type='color']),
.grid textarea,
.field-group > label input {
  width: 100%;
  box-sizing: border-box;
  padding: 10px 11px;
  border: 1px solid var(--ub-border);
  border-radius: 10px;
  background: var(--ub-surface);
  color: var(--ub-ink);
  font: inherit;
}
.grid textarea {
  resize: vertical;
}
.grid .color {
  display: grid;
  grid-template-columns: 1fr auto;
  align-items: center;
}
.color input {
  width: 100%;
  height: 38px;
  padding: 2px;
  border: 1px solid var(--ub-border);
  border-radius: 8px;
  background: var(--ub-surface);
}
.color code {
  grid-column: 1 / -1;
  color: var(--ub-faint);
  font-size: 11px;
}
.check {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0 0 12px;
  color: var(--ub-sub);
  font-size: 13px;
}
.field-group > label {
  display: flex;
  flex-direction: column;
  gap: 6px;
  color: var(--ub-sub);
  font-size: 12px;
  font-weight: 600;
}
.actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 18px;
  padding-top: 16px;
  border-top: 1px solid var(--ub-border);
}
.preview-wrap {
  position: sticky;
  top: 74px;
}
.preview-head {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 0 0 8px 2px;
  color: var(--ub-sub);
  font-size: 12px;
  font-weight: var(--ub-weight-heading);
}
.preview {
  overflow: hidden;
  border: 1px solid color-mix(in srgb, var(--preview-primary) 16%, transparent);
  border-radius: 20px;
  background: var(--preview-bg);
  box-shadow: 0 24px 55px -38px var(--preview-primary);
}
.preview-nav {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 14px;
  background: rgba(255, 255, 255, 0.72);
}
.preview-mark {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border-radius: 9px;
  background: linear-gradient(135deg, var(--preview-primary), var(--preview-accent));
  color: #fff;
  font-weight: var(--ub-weight-heading);
}
.preview-nav strong {
  font-size: 13px;
}
.preview-nav em {
  overflow: hidden;
  margin-left: auto;
  color: var(--ub-faint);
  font-size: 10px;
  font-style: normal;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.preview-hero {
  margin: 14px;
  padding: 22px 18px;
  border-radius: 16px;
  background:
    radial-gradient(circle at 100% 0%, var(--preview-wash), transparent 55%),
    linear-gradient(135deg, var(--ub-surface), var(--preview-bg));
}
.preview-hero small {
  color: var(--preview-primary);
  font-size: 10px;
  font-weight: var(--ub-weight-heading);
}
.preview-hero h3 {
  margin: 8px 0 6px;
  font-size: 22px;
  line-height: 1.25;
}
.preview-hero p {
  margin: 0;
  color: var(--ub-sub);
  font-size: 11px;
  line-height: 1.6;
}
.preview-cta {
  display: inline-block;
  margin-top: 12px;
  padding: 7px 11px;
  border-radius: 999px;
  background: linear-gradient(135deg, var(--preview-primary), var(--preview-accent));
  color: #fff;
  font-size: 10px;
  font-weight: var(--ub-weight-heading);
}
.preview-off {
  margin: 14px;
  padding: 14px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.7);
  color: var(--ub-faint);
  font-size: 11px;
}
.preview-body {
  display: grid;
  gap: 8px;
  padding: 4px 14px 14px;
}
.preview-body span {
  display: block;
  height: 28px;
  border-radius: 9px;
  background: rgba(255, 255, 255, 0.78);
}
.preview-body span:nth-child(2) {
  width: 78%;
}
.preview-body span:nth-child(3) {
  width: 56%;
}
.preview-footer {
  padding: 10px 14px;
  border-top: 1px solid rgba(17, 24, 39, 0.06);
  color: var(--ub-faint);
  font-size: 10px;
  text-align: center;
}
.preview-tip,
.fine {
  color: var(--ub-faint);
  font-size: 12px;
  line-height: 1.6;
}
.preview-tip {
  margin: 8px 2px 0;
}
.fine {
  margin: 16px 2px 0;
}
.history {
  margin-top: 16px;
}
.version-list {
  display: grid;
  gap: 2px;
  margin-top: 12px;
}
.version-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 8px;
  border-bottom: 1px solid var(--ub-border);
}
.version-row:last-child {
  border-bottom: 0;
}
.version-row.current {
  border-radius: 12px;
  background: color-mix(in srgb, var(--ub-blue) 5%, transparent);
}
.v-no {
  width: 42px;
  color: var(--ub-blue);
  font-weight: var(--ub-weight-heading);
  font-variant-numeric: tabular-nums;
}
.v-main {
  flex: 1;
  min-width: 0;
}
.v-main strong {
  font-size: 14px;
}
.v-main p {
  margin: 2px 0 0;
  color: var(--ub-faint);
  font-size: 11px;
}
.ub-tag {
  padding: 3px 8px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: var(--ub-weight-heading);
  white-space: nowrap;
}
.ub-tag.draft {
  background: var(--ub-warning-soft);
  color: var(--ub-warning);
}
.ub-tag.published {
  background: var(--ub-success-soft);
  color: var(--ub-success);
}
.ub-tag.archived {
  background: var(--ub-border);
  color: var(--ub-sub);
}
.live {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--ub-success);
  font-size: 11px;
  font-weight: var(--ub-weight-heading);
}
.ub-empty {
  padding: 50px 0;
  color: var(--ub-faint);
  text-align: center;
}
.ub-empty.small {
  padding: 20px 0;
}
@media (max-width: 900px) {
  .workspace {
    grid-template-columns: 1fr;
  }
  .preview-wrap {
    position: static;
  }
  .preview {
    max-width: 520px;
  }
}
@media (max-width: 620px) {
  .page {
    padding: 12px 12px 70px;
  }
  .intro,
  .current {
    flex-direction: column;
  }
  .grid {
    grid-template-columns: 1fr;
  }
  .version-row {
    flex-wrap: wrap;
  }
  .v-main {
    min-width: calc(100% - 70px);
  }
}
</style>

<style scoped>
.ub-studio{min-width:0;}.ub-studio .ub-card{border:1px solid var(--ub-border);border-radius:15px;}.ub-studio :is(button,input,select,textarea,a):focus-visible{outline:2px solid var(--ub-blue);outline-offset:3px;}.ub-studio :is(.primary,.ghost,.danger,.ub-btn--primary,.ub-btn--secondary){min-height:38px;transition:background-color .18s,border-color .18s;}.ub-studio :is(.actions,.end,.row-actions){gap:8px;flex-wrap:wrap;}.ub-studio :is(.form,.field-group,.grid,.grid2)>*{min-width:0;}@media(max-width:520px){.ub-studio :is(input:not([type=checkbox]):not([type=radio]):not([type=color]):not([type=range]),select,textarea){font-size:16px;max-width:100%;}.ub-studio .ub-card{padding-inline:12px;}}@media(prefers-reduced-motion:reduce){.ub-studio :where(*,*::before,*::after){animation:none!important;transition:none!important;}}
.ub-studio .workspace{gap:16px;}.ub-studio .editor,.ub-studio .preview-wrap{min-width:0;}.ub-studio .preview-wrap{border:1px solid var(--ub-border);border-radius:16px;}.ub-studio .preview{border-radius:12px;overflow:hidden;}.ub-studio .preview-nav,.ub-studio .preview-hero,.ub-studio .preview-footer{transition:background-color .25s,color .25s,border-color .25s;}.ub-studio .version-row{gap:10px;padding-block:12px;}.ub-studio .v-main{min-width:0;overflow-wrap:anywhere;}.ub-studio .field-group{padding-block:8px;}.ub-studio .preview-tip{line-height:1.65;}
</style>
