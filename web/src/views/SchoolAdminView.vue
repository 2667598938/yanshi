<script setup>
import './admin-unbound.css'
import { ref, computed, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { schoolApi, attachmentApi } from '../api'
import { useSchoolsStore } from '../stores/schools'
import { useToast } from '../composables/useToast'
import { askConfirm } from '../composables/useConfirm'
import { useProfileStore } from '../stores/profile'
import { useAuthStore } from '../stores/auth'
import { useAppStore } from '../stores/app'
import BlobImage from '../components/BlobImage.vue'
import { db, uid, localAccountScope } from '../db'
import { SCHOOL_MAP } from '../data/schools'
import {
  ArrowLeft,
  Plus,
  Upload,
  Trash2,
  Sparkles,
  MapPin,
  Check,
  ImagePlus,
  X,
  Palette,
  School,
  ChevronDown,
} from 'lucide-vue-next'

const router = useRouter()
const route = useRoute()
const { toast } = useToast()
const profile = useProfileStore()
const auth = useAuthStore()
const app = useAppStore()
const catalog = useSchoolsStore()
const rows = computed(() => catalog.rows)
const selected = ref('')
const busy = ref(true)
const logoInput = ref(null)
const albumInput = ref(null)
const railEl = ref(null)
const setAsDream = ref(false)
const advancedOpen = ref(false)
const homeOpen = ref(typeof window === 'undefined' || window.innerWidth >= 960)
const baseline = ref('')
const dreamBaseline = ref(false)
let alive = true
const themePresets = [
  '#0e419c',
  '#7c3aed',
  '#a3262e',
  '#16407f',
  '#0058a8',
  '#0f766e',
  '#b45309',
  '#475569',
]

const blankForm = () => ({
  key: '',
  name: '',
  short: '',
  logo_key: '',
  album_keys: [],
  info: { city: '', motto: '', color: '#0e419c', description: '' },
  sort_order: rows.value.length + 1,
})
const form = ref(blankForm())
const builtin = computed(() => SCHOOL_MAP[form.value.key] || {})
const previewLogo = computed(() => form.value.logo_key || builtin.value.logo || '')
const previewImage = computed(() => form.value.album_keys?.[0] || builtin.value.view || '')
const previewInitial = computed(() =>
  (form.value.short || form.value.name || '梦').trim().slice(0, 1),
)
const themeColor = computed(() => form.value.info?.color || '#0e419c')
const currentTarget = computed(() => auth.user?.target_school || '')
const previewMeta = computed(
  () => [form.value.info?.city, form.value.short].filter(Boolean).join(' · ') || '城市待补充',
)
const previewBadge = computed(() =>
  currentTarget.value === form.value.key && setAsDream.value
    ? '我的梦校'
    : setAsDream.value
      ? '待保存'
      : '预览',
)
const canSave = computed(() => !!form.value.name?.trim() && !busy.value)
const isDirty = computed(
  () => JSON.stringify(form.value) !== baseline.value || setAsDream.value !== dreamBaseline.value,
)
function onNameInput() {
  if (!form.value.short && form.value.name) form.value.short = form.value.name
}
function stepSort(delta) {
  form.value.sort_order = Math.max(1, Math.min(99, (Number(form.value.sort_order) || 1) + delta))
}

function operationAccount() {
  const scope = localAccountScope()
  const owner = auth.user?.id
  return { scope, isCurrent: () => scope.isCurrent() && auth.user?.id === owner }
}

function defaultsFor(row) {
  const local = SCHOOL_MAP[row.key] || {}
  const saved = row.info || {}
  const filled = Object.fromEntries(
    Object.entries(saved).filter(
      ([, value]) => value !== '' && value !== null && value !== undefined,
    ),
  )
  return {
    city: local.city || '',
    motto: local.motto || '',
    color: local.color || '#526484',
    description: '',
    ...filled,
  }
}
function captureBaseline() {
  baseline.value = JSON.stringify(form.value)
  dreamBaseline.value = setAsDream.value
}
function revealActiveTab() {
  nextTick(() => {
    const tab = railEl.value?.querySelector('.school-tab.active')
    tab?.scrollIntoView({ block: 'nearest', inline: 'center', behavior: 'smooth' })
  })
}
function choose(key) {
  const row = rows.value.find((item) => item.key === key)
  selected.value = row?.key || ''
  if (!row) {
    form.value = blankForm()
    setAsDream.value = !currentTarget.value
    captureBaseline()
    revealActiveTab()
    return
  }
  form.value = {
    ...JSON.parse(JSON.stringify(row)),
    short: row.short || row.name,
    album_keys: [...(row.album_keys || [])],
    info: defaultsFor(row),
    sort_order: Number(row.sort_order || 0),
  }
  setAsDream.value = currentTarget.value === row.key
  captureBaseline()
  revealActiveTab()
}
function startNew() {
  selected.value = ''
  form.value = blankForm()
  setAsDream.value = !currentTarget.value
  advancedOpen.value = false
  homeOpen.value = window.innerWidth >= 960
  captureBaseline()
}
function makeCover(index) {
  if (index <= 0 || index >= form.value.album_keys.length) return
  const [key] = form.value.album_keys.splice(index, 1)
  form.value.album_keys.unshift(key)
}
function removeImage(index) {
  form.value.album_keys.splice(index, 1)
}
async function upload(event, logo = false) {
  const files = Array.from(event.target.files || [])
  event.target.value = ''
  if (!files.length || busy.value) return
  const { isCurrent } = operationAccount()
  const draft = form.value
  busy.value = true
  try {
    for (const file of logo ? files.slice(0, 1) : files) {
      const result = await attachmentApi.uploadImage(file, 'school')
      if (!alive || !isCurrent() || draft !== form.value) return
      if (logo) draft.logo_key = result.key
      else draft.album_keys.push(result.key)
    }
    toast(logo ? '校徽已上传，保存后生效' : `已上传 ${files.length} 张校园图，保存后生效`)
  } catch (error) {
    if (alive && isCurrent()) toast(error.message || '图片上传失败')
  } finally {
    busy.value = false
  }
}
async function save() {
  if (!form.value.name?.trim()) {
    toast('请填写院校名称')
    return
  }
  if (busy.value) return
  const { scope, isCurrent } = operationAccount()
  const key = selected.value
  const draft = form.value
  const wantedDream = setAsDream.value
  const wasDream = currentTarget.value === key
  busy.value = true
  try {
    const body = {
      name: draft.name.trim(),
      short: (draft.short || draft.name).trim(),
      logo_key: draft.logo_key || '',
      album_keys: [...draft.album_keys],
      info: { ...draft.info },
      sort_order: Number(draft.sort_order || 0),
    }
    const row = key
      ? await schoolApi.update(key, { ...body, expected_updated_at: draft.updated_at })
      : await schoolApi.create({ ...body, key: draft.key.trim() || uid('school-') })
    if (!isCurrent()) return
    const next = [...rows.value.filter((item) => item.key !== row.key), row].sort(
      (a, b) => Number(a.sort_order || 0) - Number(b.sort_order || 0),
    )
    await catalog.updateCatalog(next, scope)
    if (!isCurrent()) return
    if (wantedDream) {
      await profile.save({ target_school: row.key })
      if (!isCurrent()) return
      app.setDreamSchool(row.key)
    } else if (wasDream && currentTarget.value === row.key) {
      await profile.save({ target_school: '' })
      if (!isCurrent()) return
      app.setDreamSchool('')
    }
    if (alive) {
      choose(row.key)
      toast(wantedDream ? '已保存，并设为首页梦校' : '院校已保存')
    }
  } catch (error) {
    if (isCurrent() && error.status === 409 && error.code === 40902) await catalog.load(true)
    if (alive && isCurrent()) toast(error.message || '保存失败，请重试')
  } finally {
    busy.value = false
  }
}
async function removeSchool() {
  const key = selected.value
  if (!key || busy.value) return
  const { scope, isCurrent } = operationAccount()
  if (
    !(await askConfirm('删除这所院校？删除后，首页与梦校墙将不再展示它。', {
      danger: true,
      confirmLabel: '删除',
    }))
  )
    return
  if (!alive || !isCurrent() || selected.value !== key || busy.value) return
  busy.value = true
  try {
    const wasDream = currentTarget.value === key
    await schoolApi.remove(key)
    if (!isCurrent()) return
    await catalog.updateCatalog(
      rows.value.filter((row) => row.key !== key),
      scope,
    )
    if (!isCurrent()) return
    if (wasDream && currentTarget.value === key) {
      await profile.save({ target_school: '' })
      if (!isCurrent()) return
      app.setDreamSchool('')
    }
    if (alive) {
      choose(rows.value[0]?.key || '')
      toast('院校已删除')
    }
  } catch (error) {
    if (alive && isCurrent()) toast(error.message || '删除失败')
  } finally {
    busy.value = false
  }
}
async function research() {
  if (!form.value.name.trim()) return toast('请先填写学校名称')
  await db.kv.put({
    key: 'ai:draft',
    value: {
      content: `请辅助整理${form.value.name}的学校简介和可供核实的官方公开信息。只提供文本建议，不自动修改院校；无法联网核实时请明确说明。`,
      images: [],
    },
  })
  router.push('/ai')
}
onMounted(async () => {
  const { isCurrent } = operationAccount()
  await catalog.load(true)
  if (!alive || !isCurrent()) return
  const target = auth.user?.target_school
  if (route.query.new === '1') startNew()
  else choose(rows.value.find((row) => row.key === target)?.key || rows.value[0]?.key || '')
  busy.value = false
})
onBeforeUnmount(() => {
  alive = false
})
</script>

<template>
  <div class="page school-page ub-studio ub-page ub-admin">
    <header class="school-head">
      <button class="back-btn ub-icon-btn" aria-label="返回梦校墙" @click="router.back()">
        <ArrowLeft :size="18" />
      </button>
      <div class="school-title">
        <p class="ub-eyebrow">DREAM SCHOOL</p>
        <h1>我的梦校</h1>
        <p>管理首页主视觉、校园相册和梦校墙展示。保存后立即同步。</p>
      </div>
      <button class="ub-btn ub-btn--primary new-btn" :disabled="busy" @click="startNew">
        <Plus :size="16" />新增院校
      </button>
    </header>

    <section class="school-rail-wrap" aria-label="选择院校">
      <div class="rail-head">
        <span>我的院校</span><small>{{ rows.length }} 所 · 选中后编辑</small>
      </div>
      <div ref="railEl" class="school-rail">
        <button
          v-for="row in rows"
          :key="row.key"
          type="button"
          class="school-tab"
          :disabled="busy"
          :class="{ active: selected === row.key, target: currentTarget === row.key }"
          @click="choose(row.key)"
        >
          <span class="tab-logo">
            <BlobImage
              v-if="row.logo_key || SCHOOL_MAP[row.key]?.logo"
              :src="row.logo_key || SCHOOL_MAP[row.key]?.logo"
              :alt="row.name"
            />
            <span v-else>{{ (row.short || row.name).slice(0, 1) }}</span>
          </span>
          <span class="tab-copy"
            ><strong>{{ row.name }}</strong
            ><small
              >{{ row.short || row.name
              }}<template v-if="row.info?.city"> · {{ row.info.city }}</template></small
            ></span
          >
          <span v-if="currentTarget === row.key" class="tab-star" aria-label="当前梦校"
            ><Check :size="12"
          /></span>
        </button>
      </div>
    </section>

    <div class="school-layout">
      <main class="form-column" :class="{ 'has-save': !selected || isDirty }">
        <section class="form-card">
          <div class="group-head">
            <div>
              <h2>基本信息</h2>
              <p>先让学生认得出这所学校。</p>
            </div>
            <span class="group-index">01</span>
          </div>
          <div class="field-grid">
            <label class="field span2 ub-field"
              ><span>院校名称 <i>*</i></span
              ><input
                v-model="form.name"
                class="ub-input"
                maxlength="80"
                placeholder="例如：复旦大学"
                @input="onNameInput"
            /></label>
            <label class="field ub-field"
              ><span>简称</span
              ><input v-model="form.short" class="ub-input" maxlength="40" placeholder="例如：复旦"
            /></label>
            <label class="field ub-field"
              ><span>城市</span
              ><input
                v-model="form.info.city"
                class="ub-input"
                maxlength="40"
                placeholder="例如：上海"
            /></label>
            <label class="field span2 ub-field"
              ><span>校训</span
              ><input
                v-model="form.info.motto"
                class="ub-input"
                maxlength="120"
                placeholder="例如：博学而笃志，切问而近思"
            /></label>
            <label class="field span2 ub-field"
              ><span>简介 <small>选填，展示在梦校墙</small></span
              ><textarea
                v-model="form.info.description"
                class="ub-input"
                rows="3"
                maxlength="2000"
                placeholder="写一句你为什么想去这里，或一段学校介绍。"
              ></textarea>
            </label>
          </div>
          <button type="button" class="text-action" @click="research">
            <Sparkles :size="14" />AI 帮我整理简介（手动核实后录入）
          </button>
        </section>

        <section class="form-card home-card">
          <button
            type="button"
            class="home-toggle"
            :aria-expanded="homeOpen"
            @click="homeOpen = !homeOpen"
          >
            <span
              ><span class="group-index small">02</span><strong>首页展示</strong
              ><small>校徽、校园图、主题色与首页梦校</small></span
            >
            <ChevronDown :size="17" :class="{ rotate: homeOpen }" />
          </button>
          <div v-if="homeOpen" class="home-body">
            <div class="upload-grid">
              <div class="upload-block logo-block">
                <div class="upload-label">校徽</div>
                <input
                  ref="logoInput"
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  hidden
                  :disabled="busy"
                  @change="upload($event, true)"
                />
                <button
                  type="button"
                  class="logo-drop"
                  :disabled="busy"
                  @click="logoInput?.click()"
                >
                  <BlobImage v-if="previewLogo" :src="previewLogo" alt="校徽预览" />
                  <span v-else class="logo-empty">{{ previewInitial }}</span>
                  <i><Upload :size="13" /></i>
                </button>
                <div class="upload-meta">
                  <strong>{{ form.logo_key ? '已上传校徽' : '使用默认或校名首字' }}</strong><small
                    >点击更换，保存后生效</small
                  >
                  <button
                    v-if="form.logo_key"
                    type="button"
                    class="link-btn"
                    @click="form.logo_key = ''"
                  >
                    恢复默认
                  </button>
                </div>
              </div>
              <div class="upload-block album-block">
                <div class="upload-label">校园图 <small>第一张作为首页主图</small></div>
                <input
                  ref="albumInput"
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  multiple
                  hidden
                  :disabled="busy"
                  @change="upload($event)"
                />
                <div class="album-row">
                  <div
                    v-for="(key, index) in form.album_keys"
                    :key="key + index"
                    class="album-thumb"
                  >
                    <BlobImage :src="key" alt="校园图" />
                    <span v-if="index === 0" class="cover-flag">主图</span>
                    <div class="thumb-actions">
                      <button
                        v-if="index > 0"
                        type="button"
                        :disabled="busy"
                        aria-label="设为主图"
                        @click="makeCover(index)"
                      >
                        <Check :size="12" />
                      </button>
                      <button
                        type="button"
                        :disabled="busy"
                        aria-label="移除图片"
                        @click="removeImage(index)"
                      >
                        <X :size="12" />
                      </button>
                    </div>
                  </div>
                  <button
                    type="button"
                    class="album-add"
                    :disabled="busy"
                    @click="albumInput?.click()"
                  >
                    <ImagePlus :size="20" /><span>添加图片</span>
                  </button>
                </div>
                <p class="upload-hint">支持 JPG / PNG / WebP，可一次选多张；第一张轮播主图。</p>
              </div>
            </div>

            <div class="theme-row">
              <div class="theme-label">
                <Palette :size="15" /><span>主题色</span><small>用于梦校标签与首页蒙层</small>
              </div>
              <div class="swatches">
                <button
                  v-for="color in themePresets"
                  :key="color"
                  type="button"
                  class="swatch"
                  :class="{ on: themeColor === color }"
                  :style="{ background: color }"
                  :aria-label="`主题色 ${color}`"
                  @click="form.info.color = color"
                >
                  <Check v-if="themeColor === color" :size="12" />
                </button>
                <label class="swatch custom" aria-label="自定义主题色"
                  ><input v-model="form.info.color" type="color" /><Plus :size="13"
                /></label>
              </div>
            </div>

            <label class="switch-row">
              <span class="switch-copy"
                ><strong>设为首页梦校</strong
                ><small>保存后，今日页 hero 与梦校墙会围绕它展示</small></span
              >
              <button
                type="button"
                class="switch"
                role="switch"
                :aria-checked="setAsDream"
                :class="{ on: setAsDream }"
                @click="setAsDream = !setAsDream"
              >
                <i></i>
              </button>
            </label>
          </div>
        </section>

        <section class="form-card advanced-card">
          <button
            type="button"
            class="advanced-toggle"
            :aria-expanded="advancedOpen"
            @click="advancedOpen = !advancedOpen"
          >
            <span
              ><span class="group-index small">03</span><strong>高级设置</strong
              ><small>排序与院校标识</small></span
            >
            <ChevronDown :size="17" :class="{ rotate: advancedOpen }" />
          </button>
          <div v-if="advancedOpen" class="advanced-body">
            <div class="field-grid">
              <div class="field ub-field">
                <span>排序 <small>越小越靠前</small></span>
                <div class="stepper">
                  <button type="button" aria-label="排序减 1" @click="stepSort(-1)">−</button
                  ><span class="tnum">{{ form.sort_order }}</span
                  ><button type="button" aria-label="排序加 1" @click="stepSort(1)">＋</button>
                </div>
              </div>
              <label class="field ub-field"
                ><span>院校标识 <small>自动生成，不可修改</small></span
                ><input :value="selected || '保存时自动生成'" class="ub-input" readonly
              /></label>
            </div>
          </div>
        </section>

        <div v-if="!selected || isDirty" class="save-bar">
          <div class="save-hint">
            <span>{{
              !selected ? '新院校尚未保存' : isDirty ? '有未保存的修改' : '所有修改已保存'
            }}</span><small>{{
              selected ? '保存后会同步到首页与梦校墙' : '填写名称后即可保存'
            }}</small>
          </div>
          <div class="save-actions">
            <button
              type="button"
              class="ub-btn ub-btn--ghost"
              :disabled="busy"
              @click="selected ? choose(selected) : startNew()"
            >
              重置
            </button>
            <button type="button" class="ub-btn ub-btn--primary" :disabled="!canSave" @click="save">
              {{ busy ? '保存中…' : '保存院校' }}
            </button>
          </div>
        </div>

        <section v-if="selected" class="danger-zone">
          <div>
            <strong>删除这所院校</strong><small>只删除你自己的副本，不影响其他成员。</small>
          </div>
          <button type="button" class="ub-btn danger-btn" :disabled="busy" @click="removeSchool">
            <Trash2 :size="14" />删除
          </button>
        </section>
      </main>

      <aside class="preview-column">
        <div class="preview-sticky">
          <div class="preview-head"><span>首页预览</span><small>实时更新</small></div>
          <div class="hero-preview" :style="{ '--sc': themeColor }">
            <BlobImage
              v-if="previewImage"
              class="preview-bg"
              :src="previewImage"
              alt="校园图预览"
            />
            <div v-else class="preview-bg preview-empty-bg"></div>
            <div class="preview-veil"></div>
            <div class="preview-content">
              <div class="preview-seal">
                <BlobImage v-if="previewLogo" :src="previewLogo" alt="校徽" />
                <span v-else>{{ previewInitial }}</span>
              </div>
              <div class="preview-name">
                <strong>{{ form.name || '院校名称' }}</strong><small
                  ><MapPin :size="10" /> {{ previewMeta }}</small
                >
              </div>
              <span class="preview-tag" :class="{ pending: previewBadge === '待保存' }">{{
                previewBadge
              }}</span>
            </div>
            <div class="preview-bottom">
              <p>{{ form.info.motto || '把校训写在这里' }}</p>
              <h3>{{ form.short || form.name || '梦校' }}，等我。</h3>
            </div>
          </div>
          <div class="preview-note">
            <School :size="14" /><span>首页会使用这张校园图作为背景；有多张时自动轮播。</span>
          </div>
        </div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.school-page {
  max-width: 1180px;
  margin: 0 auto;
  padding-bottom: 24px;
}
.school-head {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  margin: 2px 0 18px;
}
.back-btn {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 40px;
  height: 40px;
  margin-top: 2px;
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: 13px;
  background: var(--ub-surface);
  color: var(--ub-sub);
  cursor: pointer;
  box-shadow: var(--ub-shadow-card);
}
.school-title {
  min-width: 0;
  flex: 1;
}
.ub-eyebrow {
  margin: 0 0 4px;
  color: var(--ub-faint);
  font-size: 10px;
  font-weight: var(--ub-weight-heading);
  letter-spacing: 0.14em;
}
.school-title h1 {
  margin: 0;
  font-size: 26px;
  line-height: 32px;
  letter-spacing: -0.3px;
}
.school-title p {
  margin: 5px 0 0;
  color: var(--ub-sub);
  font-size: 13px;
}
.new-btn {
  flex-shrink: 0;
  height: 40px;
  padding: 0 15px;
  border-radius: 12px;
}
.school-rail-wrap {
  margin-bottom: 18px;
}
.rail-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 2px 7px;
}
.rail-head span {
  font-size: 13px;
  font-weight: var(--ub-weight-heading);
  color: var(--ub-sub);
}
.rail-head small {
  font-size: 11px;
  color: var(--ub-faint);
}
.school-rail {
  display: flex;
  gap: 9px;
  overflow-x: auto;
  padding: 1px 2px 5px;
  scrollbar-width: none;
  scroll-snap-type: x proximity;
}
.school-rail::-webkit-scrollbar {
  display: none;
}
@media (min-width: 1100px) {
  .school-rail {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(148px, 1fr));
    overflow: visible;
  }
  .school-tab {
    flex: initial;
    min-width: 0;
  }
}
.school-tab {
  position: relative;
  display: flex;
  align-items: center;
  gap: 9px;
  flex: 0 0 178px;
  padding: 9px 11px;
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.62);
  color: var(--ub-ink);
  text-align: left;
  cursor: pointer;
  box-shadow: var(--ub-shadow-card);
  scroll-snap-align: start;
  transition:
    border-color 0.2s,
    background 0.2s,
    box-shadow 0.2s;
}
.school-tab:hover {
  background: rgba(255, 255, 255, 0.85);
}
.school-tab.active {
  border-color: color-mix(in srgb, var(--ub-blue) 38%, transparent);
  background: rgba(238, 240, 255, 0.9);
  box-shadow: 0 8px 18px color-mix(in srgb, var(--ub-blue) 12%, transparent);
}
.tab-logo {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: var(--ub-surface);
  overflow: hidden;
  color: var(--ub-blue);
  font-size: 15px;
  font-weight: var(--ub-weight-heading);
  border: 1px solid color-mix(in srgb, var(--ub-blue) 12%, transparent);
}
.tab-logo img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
  padding: 3px;
}
.tab-copy {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 1px;
}
.tab-copy strong {
  font-size: 12px;
  line-height: 17px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.tab-copy small {
  font-size: 10px;
  line-height: 15px;
  color: var(--ub-faint);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.tab-star {
  position: absolute;
  right: 7px;
  top: 7px;
  display: grid;
  place-items: center;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: var(--ub-blue);
  color: #fff;
}
.school-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 340px;
  gap: 18px;
  align-items: start;
}
.form-column {
  min-width: 0;
  display: grid;
  gap: 14px;
}
.form-card {
  padding: 19px 20px;
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: 20px;
  background: rgba(255, 255, 255, 0.7);
  box-shadow:
    0 8px 24px color-mix(in srgb, var(--ub-blue) 6%, transparent),
    inset 0 1px 0 rgba(255, 255, 255, 0.9);
}
.group-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 15px;
}
.group-head h2 {
  margin: 0;
  font-size: 17px;
  line-height: 24px;
}
.group-head p {
  margin: 3px 0 0;
  color: var(--ub-faint);
  font-size: 11px;
}
.group-index {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  border-radius: 9px;
  background: color-mix(in srgb, var(--ub-blue) 8%, transparent);
  color: var(--ub-blue);
  font-size: 11px;
  font-weight: var(--ub-weight-heading);
  flex-shrink: 0;
}
.field-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px 14px;
}
.field {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
}
.field.span2 {
  grid-column: 1 / -1;
}
.field > span {
  color: var(--ub-sub);
  font-size: 12px;
  font-weight: 600;
}
.field > span i {
  color: var(--ub-danger);
  font-style: normal;
}
.field > span small {
  font-weight: 400;
  color: var(--ub-faint);
  margin-left: 4px;
}
.field .ub-input {
  margin: 0;
  min-height: 40px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.84);
}
.stepper {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1.5px solid var(--ub-border);
  border-radius: 12px;
  padding: 4px;
  background: var(--ub-surface);
  align-self: flex-start;
}
.stepper button {
  width: 34px;
  height: 34px;
  border: none;
  border-radius: 9px;
  background: var(--ub-blue-soft);
  color: var(--ub-blue);
  font-size: 17px;
  font-weight: var(--ub-weight-heading);
  cursor: pointer;
}
.stepper span {
  min-width: 48px;
  text-align: center;
  font-size: 15px;
  font-weight: var(--ub-weight-heading);
}
textarea.ub-input {
  min-height: 82px;
  resize: vertical;
  padding-top: 9px;
}
.text-action {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin-top: 12px;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--ub-blue);
  font-size: 11px;
  cursor: pointer;
}
.text-action svg {
  opacity: 0.8;
}
.upload-grid {
  display: grid;
  grid-template-columns: 150px minmax(0, 1fr);
  gap: 18px;
  align-items: start;
}
.upload-block {
  min-width: 0;
}
.upload-label {
  display: flex;
  align-items: baseline;
  gap: 6px;
  margin-bottom: 7px;
  color: var(--ub-sub);
  font-size: 12px;
  font-weight: var(--ub-weight-heading);
}
.upload-label small {
  font-weight: 400;
  color: var(--ub-faint);
  font-size: 10px;
}
.logo-drop {
  position: relative;
  display: grid;
  place-items: center;
  width: 92px;
  height: 92px;
  padding: 0;
  border: 1px dashed color-mix(in srgb, var(--ub-blue) 24%, transparent);
  border-radius: 16px;
  background: rgba(238, 240, 255, 0.45);
  overflow: hidden;
  cursor: pointer;
  color: var(--ub-blue);
}
.logo-drop img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.logo-empty {
  font-size: 28px;
  font-weight: var(--ub-weight-heading);
}
.logo-drop i {
  position: absolute;
  right: 4px;
  bottom: 4px;
  display: grid;
  place-items: center;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: var(--ub-surface);
  color: var(--ub-blue);
  box-shadow: 0 2px 6px color-mix(in srgb, var(--ub-blue) 16%, transparent);
}
.upload-meta {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-top: 7px;
  max-width: 150px;
}
.upload-meta strong {
  font-size: 10px;
  color: var(--ub-sub);
}
.upload-meta small {
  font-size: 10px;
  color: var(--ub-faint);
  line-height: 1.4;
}
.link-btn {
  align-self: flex-start;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--ub-blue);
  font-size: 10px;
  cursor: pointer;
}
.album-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.album-thumb {
  position: relative;
  width: 94px;
  height: 70px;
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid color-mix(in srgb, var(--ub-blue) 12%, transparent);
  background: var(--ub-blue-soft);
}
.album-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.cover-flag {
  position: absolute;
  left: 4px;
  top: 4px;
  padding: 1px 5px;
  border-radius: 5px;
  background: color-mix(in srgb, var(--ub-blue) 90%, transparent);
  color: #fff;
  font-size: 9px;
  font-weight: var(--ub-weight-heading);
}
.thumb-actions {
  position: absolute;
  right: 3px;
  bottom: 3px;
  display: flex;
  gap: 3px;
}
.thumb-actions button {
  display: grid;
  place-items: center;
  width: 19px;
  height: 19px;
  padding: 0;
  border: 1px solid rgba(255, 255, 255, 0.7);
  border-radius: 50%;
  background: rgba(17, 24, 39, 0.55);
  color: #fff;
  cursor: pointer;
}
.thumb-actions button:disabled {
  opacity: 0.5;
}
.album-add {
  display: grid;
  place-items: center;
  align-content: center;
  gap: 4px;
  width: 94px;
  height: 70px;
  border: 1px dashed color-mix(in srgb, var(--ub-blue) 24%, transparent);
  border-radius: 10px;
  background: rgba(238, 240, 255, 0.35);
  color: var(--ub-blue);
  font-size: 10px;
  cursor: pointer;
}
.album-add:disabled {
  opacity: 0.5;
}
.upload-hint {
  margin: 7px 0 0;
  color: var(--ub-faint);
  font-size: 10px;
  line-height: 1.5;
}
.theme-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin-top: 16px;
  padding-top: 14px;
  border-top: 1px dashed var(--ub-border);
}
.theme-label {
  display: flex;
  align-items: center;
  gap: 5px;
  color: var(--ub-sub);
  font-size: 12px;
  font-weight: 600;
  min-width: 0;
}
.theme-label svg {
  color: var(--ub-blue);
}
.theme-label small {
  color: var(--ub-faint);
  font-size: 10px;
  font-weight: 400;
  white-space: nowrap;
}
.swatches {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  justify-content: flex-end;
}
.swatch {
  position: relative;
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  padding: 0;
  border: 2px solid transparent;
  border-radius: 50%;
  color: #fff;
  cursor: pointer;
  box-shadow: 0 2px 5px rgba(17, 24, 39, 0.12);
}
.swatch.on {
  border-color: var(--ub-surface);
  box-shadow:
    0 0 0 2px var(--ub-blue),
    0 2px 5px rgba(17, 24, 39, 0.16);
}
.swatch.custom {
  overflow: hidden;
  background: var(--ub-blue-soft);
  color: var(--ub-blue);
  border: 1px dashed color-mix(in srgb, var(--ub-blue) 32%, transparent);
}
.swatch.custom input {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: 0;
  cursor: pointer;
}
.switch-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-top: 16px;
  padding-top: 15px;
  border-top: 1px dashed var(--ub-border);
}
.switch-copy {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.switch-copy strong {
  font-size: 13px;
  color: var(--ub-ink);
}
.switch-copy small {
  font-size: 11px;
  color: var(--ub-faint);
}
.switch {
  position: relative;
  flex-shrink: 0;
  width: 40px;
  height: 23px;
  padding: 0;
  border: 0;
  border-radius: 999px;
  background: var(--ub-border);
  cursor: pointer;
  transition: background 0.2s;
}
.switch.on {
  background: var(--ub-blue);
}
.switch i {
  position: absolute;
  left: 3px;
  top: 3px;
  width: 17px;
  height: 17px;
  border-radius: 50%;
  background: var(--ub-surface);
  box-shadow: 0 1px 4px rgba(17, 24, 39, 0.2);
  transition: transform 0.2s;
}
.switch.on i {
  transform: translateX(17px);
}
.home-card,
.advanced-card {
  padding: 0;
  overflow: hidden;
}
.home-toggle,
.advanced-toggle {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  padding: 15px 19px;
  border: 0;
  background: transparent;
  cursor: pointer;
  text-align: left;
}
.home-toggle > span,
.advanced-toggle > span {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--ub-ink);
  font-size: 13px;
}
.home-toggle .group-index,
.advanced-toggle .group-index {
  width: 22px;
  height: 22px;
  font-size: 9px;
}
.home-toggle strong,
.advanced-toggle strong {
  font-weight: var(--ub-weight-heading);
}
.home-toggle small,
.advanced-toggle small {
  color: var(--ub-faint);
  font-weight: 400;
  font-size: 11px;
}
.home-toggle svg,
.advanced-toggle svg {
  color: var(--ub-faint);
  transition: transform 0.2s;
}
.home-toggle svg.rotate,
.advanced-toggle svg.rotate {
  transform: rotate(180deg);
}
.home-body {
  padding: 0 19px 17px;
}
.advanced-body {
  padding: 0 19px 17px;
}
.save-bar {
  position: sticky;
  bottom: 10px;
  z-index: 8;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 2px;
  padding: 10px 12px;
  border: 1px solid rgba(255, 255, 255, 0.95);
  border-radius: 16px;
  background: rgba(255, 255, 255, 0.9);
  box-shadow: 0 12px 30px color-mix(in srgb, var(--ub-blue) 14%, transparent);
}
.save-hint {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.save-hint span {
  font-size: 12px;
  font-weight: var(--ub-weight-heading);
  color: var(--ub-ink);
}
.save-hint small {
  font-size: 10px;
  color: var(--ub-faint);
}
.save-actions {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-shrink: 0;
}
.save-actions .ub-btn {
  height: 38px;
  padding: 0 14px;
  border-radius: 10px;
  font-size: 12px;
}
.danger-zone {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 2px;
  padding: 14px 16px;
  border: 1px solid color-mix(in srgb, var(--ub-danger) 14%, transparent);
  border-radius: 16px;
  background: rgba(255, 247, 247, 0.7);
}
.danger-zone strong {
  display: block;
  font-size: 12px;
  color: var(--ub-danger);
}
.danger-zone small {
  display: block;
  margin-top: 2px;
  color: #b18a91;
  font-size: 10px;
}
.danger-btn {
  height: 34px;
  padding: 0 11px;
  border-radius: 9px;
  background: color-mix(in srgb, var(--ub-danger) 8%, transparent);
  color: var(--ub-danger);
  font-size: 11px;
}
.danger-btn:hover {
  background: color-mix(in srgb, var(--ub-danger) 14%, transparent);
}
.preview-column {
  min-width: 0;
}
.preview-sticky {
  position: sticky;
  top: calc(var(--notice-h, 0px) + 20px);
}
.preview-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 0 2px 7px;
}
.preview-head span {
  font-size: 13px;
  font-weight: var(--ub-weight-heading);
}
.preview-head small {
  font-size: 10px;
  color: var(--ub-faint);
}
.hero-preview {
  position: relative;
  overflow: hidden;
  isolation: isolate;
  min-height: 286px;
  border-radius: 20px;
  background: linear-gradient(150deg, var(--sc), #1e1b4b);
  color: #fff;
  box-shadow: 0 18px 38px rgba(30, 27, 75, 0.2);
  border: 1px solid rgba(255, 255, 255, 0.32);
}
.preview-bg {
  position: absolute;
  inset: 0;
  z-index: -2;
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.preview-empty-bg {
  background:
    radial-gradient(120% 120% at 12% 8%, color-mix(in srgb, var(--ub-blue) 82%, transparent), transparent 55%),
    radial-gradient(90% 90% at 92% 94%, color-mix(in srgb, var(--ub-blue) 24%, transparent), transparent 56%),
    linear-gradient(150deg, var(--sc), #1e1b4b);
}
.preview-veil {
  position: absolute;
  inset: 0;
  z-index: -1;
  background: linear-gradient(180deg, rgba(30, 27, 75, 0.3), rgba(17, 24, 39, 0.72));
}
.preview-content {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 14px 14px 0;
}
.preview-seal {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 38px;
  height: 38px;
  border: 2px solid rgba(255, 255, 255, 0.7);
  border-radius: 50%;
  overflow: hidden;
  background: rgba(255, 255, 255, 0.9);
  color: var(--sc);
  font-size: 16px;
  font-weight: var(--ub-weight-heading);
}
.preview-seal img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.preview-name {
  min-width: 0;
  flex: 1;
}
.preview-name strong {
  display: block;
  font-size: 14px;
  line-height: 19px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.preview-name small {
  display: flex;
  align-items: center;
  gap: 2px;
  margin-top: 1px;
  color: rgba(255, 255, 255, 0.72);
  font-size: 9px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.preview-tag {
  flex-shrink: 0;
  padding: 4px 7px;
  border: 1px solid rgba(255, 255, 255, 0.3);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.18);
  font-size: 9px;
  white-space: nowrap;
}
.preview-bottom {
  padding: 60px 16px 16px;
}
.preview-bottom p {
  margin: 0 0 5px;
  color: rgba(255, 255, 255, 0.66);
  font-size: 10px;
  line-height: 1.5;
}
.preview-bottom h3 {
  margin: 0;
  font-size: 20px;
  line-height: 26px;
  letter-spacing: -0.2px;
}
.preview-note {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin-top: 9px;
  padding: 0 2px;
  color: var(--ub-faint);
  font-size: 10px;
  line-height: 1.6;
}
.preview-note svg {
  flex-shrink: 0;
  color: var(--ub-blue);
}
@media (max-width: 1099px) {
  .school-layout {
    grid-template-columns: minmax(0, 1fr);
  }
  .preview-column {
    order: -1;
  }
  .preview-sticky {
    position: static;
  }
  .hero-preview {
    min-height: 220px;
  }
  .preview-bottom {
    padding-top: 42px;
  }
  .upload-grid {
    grid-template-columns: 140px minmax(0, 1fr);
  }
}
@media (max-width: 600px) {
  .school-page {
    padding-left: 16px;
    padding-right: 16px;
    padding-bottom: calc(24px + env(safe-area-inset-bottom));
  }
  .school-head {
    gap: 10px;
    margin-bottom: 14px;
  }
  .back-btn {
    width: 36px;
    height: 36px;
  }
  .school-title h1 {
    font-size: 22px;
    line-height: 28px;
  }
  .school-title p {
    font-size: 11px;
    line-height: 1.5;
  }
  .new-btn {
    height: 36px;
    padding: 0 10px;
    font-size: 12px;
  }
  .new-btn svg {
    display: none;
  }
  .school-tab {
    flex-basis: 150px;
    padding: 8px 9px;
  }
  .school-rail-wrap {
    margin-bottom: 12px;
  }
  .form-card {
    padding: 15px;
    border-radius: 17px;
  }
  .group-head {
    margin-bottom: 12px;
  }
  .group-head h2 {
    font-size: 15px;
  }
  .group-head p {
    display: none;
  }
  .field-grid {
    grid-template-columns: minmax(0, 1fr);
    gap: 10px;
  }
  .field.span2 {
    grid-column: auto;
  }
  .upload-grid {
    grid-template-columns: 1fr;
    gap: 14px;
  }
  .logo-block {
    display: flex;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
  }
  .logo-block .upload-label {
    width: 100%;
    margin-bottom: 0;
  }
  .logo-block .upload-meta {
    margin-top: 0;
    max-width: calc(100% - 104px);
  }
  .album-row {
    gap: 6px;
  }
  .album-thumb,
  .album-add {
    width: calc((100% - 18px) / 4);
    height: 62px;
    min-width: 62px;
  }
  .preview-column {
    order: -1;
  }
  .preview-head {
    padding-top: 0;
  }
  .hero-preview {
    min-height: 190px;
    border-radius: 17px;
  }
  .preview-content {
    padding: 11px 11px 0;
  }
  .preview-seal {
    width: 32px;
    height: 32px;
    font-size: 13px;
  }
  .preview-name strong {
    font-size: 12px;
  }
  .preview-tag {
    font-size: 8px;
    padding: 3px 5px;
  }
  .preview-bottom {
    padding: 28px 12px 12px;
  }
  .preview-bottom h3 {
    font-size: 17px;
    line-height: 23px;
  }
  .preview-bottom p {
    font-size: 9px;
  }
  .theme-row {
    display: block;
  }
  .swatches {
    justify-content: flex-start;
    margin-top: 9px;
  }
  .switch-copy small {
    max-width: 230px;
    line-height: 1.4;
  }
  .save-bar {
    bottom: 8px;
    padding: 8px 9px;
    border-radius: 13px;
    gap: 8px;
  }
  .save-hint small {
    display: none;
  }
  .save-actions .ub-btn {
    height: 36px;
    padding: 0 12px;
  }
  .home-toggle,
  .advanced-toggle {
    padding: 13px 15px;
  }
  .home-body,
  .advanced-body {
    padding: 0 15px 14px;
  }
  .danger-zone {
    padding: 12px;
  }
  .danger-zone small {
    display: none;
  }
  .danger-btn {
    height: 32px;
  }
}
@media (max-width: 959px) {
  .save-bar {
    position: fixed;
    left: 16px;
    right: 16px;
    bottom: calc(8px + env(safe-area-inset-bottom));
    margin: 0;
    z-index: 30;
  }
  .form-column.has-save {
    padding-bottom: 92px;
  }
}
</style>

<style scoped>
.ub-studio{min-width:0;}.ub-studio .ub-card{border:1px solid var(--ub-border);border-radius:15px;}.ub-studio :is(button,input,select,textarea,a):focus-visible{outline:2px solid var(--ub-blue);outline-offset:3px;}.ub-studio :is(.primary,.ghost,.danger,.ub-btn--primary,.ub-btn--secondary){min-height:38px;transition:background-color .18s,border-color .18s;}.ub-studio :is(.actions,.end,.row-actions){gap:8px;flex-wrap:wrap;}.ub-studio :is(.form,.field-grid,.grid,.grid2)>*{min-width:0;}@media(max-width:520px){.ub-studio :is(input:not([type=checkbox]):not([type=radio]):not([type=color]):not([type=range]),select,textarea){font-size:16px;max-width:100%;}.ub-studio .ub-card{padding-inline:12px;}}@media(prefers-reduced-motion:reduce){.ub-studio :where(*,*::before,*::after){animation:none!important;transition:none!important;}}
.ub-studio .school-tab{border-radius:12px;transition:border-color .2s,background .2s;}.ub-studio .school-tab.selected{border-color:var(--ub-blue);}.ub-studio .school-layout{gap:14px;}.ub-studio .form-column{min-width:0;}.ub-studio .form-card{border:1px solid var(--ub-border);border-radius:15px;}.ub-studio .upload-block,.ub-studio .album-thumb{border-radius:12px;}.ub-studio .album-row,.ub-studio .thumb-actions{gap:8px;}.ub-studio .upload-hint{line-height:1.65;}
</style>
