<script setup>
import { ref, computed, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { schoolApi, attachmentApi } from '../../../api'
import { useSchoolsStore } from '../stores/schools'
import { useToast } from '../../../shared/composables/useToast'
import { askConfirm } from '../../../shared/composables/useConfirm'
import { useProfileStore } from '../../account/stores/profile'
import { useAuthStore } from '../../account/stores/auth'
import { useAppStore } from '../../../app/stores/app'
import BlobImage from '../../../shared/ui/BlobImage.vue'
import { db, uid, localAccountScope } from '../../../platform/db'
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
  <div class="page school-page ub-studio">
    <header class="school-head">
      <button class="back-btn" aria-label="返回上一页" @click="router.back()">
        <ArrowLeft :size="18" />
      </button>
      <div class="school-title">
        <h1>目标院校</h1>
        <p>{{ currentTarget ? '当前目标 · ' + catalog.nameFor(currentTarget) : '选择院校，开启目标开关后保存' }}</p>
      </div>
      <button class="btn btn-primary new-btn" :disabled="busy" @click="startNew">
        <Plus :size="16" />新增院校
      </button>
    </header>

    <section class="school-rail-wrap" aria-label="选择院校">
      <div class="rail-head">
        <span>我的院校</span><small>{{ rows.length }} 所 · 选中后编辑</small>
      </div>
      <select class="school-picker" aria-label="选择院校" :value="selected" :disabled="busy" @change="choose($event.target.value)">
        <option v-if="!selected" value="" disabled>选择已有院校</option>
        <option v-for="row in rows" :key="row.key" :value="row.key">{{ row.name }}</option>
      </select>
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
              <p>按招生目录核对院校名称。</p>
            </div>
            <span class="group-index">01</span>
          </div>
            <div class="switch-row">
              <span class="switch-copy"
                ><strong>设为目标院校</strong
                ><small>保存后用于分科周计划、首页和梦校墙</small></span
              >
              <button
                type="button"
                class="switch"
                role="switch" aria-label="设为目标院校"
                :aria-checked="setAsDream"
                :class="{ on: setAsDream }"
                :disabled="busy"
                @click="setAsDream = !setAsDream"
              >
                <i></i>
              </button>
            </div>
          <div class="field-grid">
            <label class="field span2"
              ><span>院校名称 <i>*</i></span
              ><input
                v-model="form.name"
                class="input"
                maxlength="80"
                placeholder="例如：复旦大学"
                @input="onNameInput"
            /></label>
            <label class="field"
              ><span>简称</span
              ><input v-model="form.short" class="input" maxlength="40" placeholder="例如：复旦"
            /></label>
            <label class="field"
              ><span>城市</span
              ><input
                v-model="form.info.city"
                class="input"
                maxlength="40"
                placeholder="例如：上海"
            /></label>
            <label class="field span2"
              ><span>校训</span
              ><input
                v-model="form.info.motto"
                class="input"
                maxlength="120"
                placeholder="例如：博学而笃志，切问而近思"
            /></label>
            <label class="field span2"
              ><span>简介 <small>选填，展示在梦校墙</small></span
              ><textarea
                v-model="form.info.description"
                class="input"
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
              ><small>校徽、校园图与主题色</small></span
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
              <div class="field">
                <span>排序 <small>越小越靠前</small></span>
                <div class="stepper">
                  <button type="button" aria-label="排序减 1" @click="stepSort(-1)">−</button
                  ><span class="tnum">{{ form.sort_order }}</span
                  ><button type="button" aria-label="排序加 1" @click="stepSort(1)">＋</button>
                </div>
              </div>
              <label class="field"
                ><span>院校标识 <small>自动生成，不可修改</small></span
                ><input :value="selected || '保存时自动生成'" class="input" readonly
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
              class="btn btn-ghost"
              :disabled="busy"
              @click="selected ? choose(selected) : startNew()"
            >
              重置
            </button>
            <button type="button" class="btn btn-primary" :disabled="!canSave" @click="save">
              {{ busy ? '保存中…' : '保存院校' }}
            </button>
          </div>
        </div>

        <section v-if="selected" class="danger-zone">
          <div>
            <strong>删除这所院校</strong><small>只删除你自己的副本，不影响其他成员。</small>
          </div>
          <button type="button" class="btn danger-btn" :disabled="busy" @click="removeSchool">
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

<style scoped src="../styles/school-admin-view.css"></style>
