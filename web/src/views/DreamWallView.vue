<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { useSchoolsStore } from '../stores/schools'
import SchoolBullets from '../components/SchoolBullets.vue'
import BlobImage from '../components/BlobImage.vue'
import { useRouter, useRoute } from 'vue-router'
import { ArrowLeft, MapPin, Quote, ChevronRight, Upload, Plus, X, Check } from 'lucide-vue-next'
import { SCHOOL_MAP } from '../data/schools'
import { useAuthStore } from '../stores/auth'
import { useAppStore } from '../stores/app'
import { useProfileStore } from '../stores/profile'
import { schoolApi, attachmentApi } from '../api'
import { useToast } from '../composables/useToast'
import { diffDayKeys, dayKey } from '../utils/date'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const app = useAppStore()
const profile = useProfileStore()
const { toast } = useToast()
// 搜索：按校名 / 简称 / 城市过滤
const schoolQuery = ref('')
const filteredSchools = computed(() => {
  const q = schoolQuery.value.trim().toLowerCase()
  if (!q) return schools.value
  return schools.value.filter((s) => [s.name, s.short, s.city].join(' ').toLowerCase().includes(q))
})
async function setAsDream(key) {
  try {
    await profile.save({ target_school: key })
    toast('已设为我的梦校')
  } catch (e) { toast(e.message || '设置失败，请重试') }
}
// 梦校墙是放自己梦校的地方：轮播只转当前梦校的图；倒计时和首页同一天数。
const dreamKey = computed(() => auth.user?.target_school || '')
const examDate = computed(() => auth.user?.exam_date || app.examDate || '2027-12-25')
const days = computed(() => diffDayKeys(dayKey(new Date()), examDate.value))
const schools = ref([])
const catalog = useSchoolsStore()
const active = ref(null)
const albumIndex = ref(0)
// P2：墙上直接上传自己的梦校图（只用本地图片与用户上传，不爬取官网图片）。
// 3 步：点上传 → 选图 → 保存后显示在墙上。上传即保存，不用再去管理页点保存。
const uploading = ref(false)
const dreamUploadInput = ref(null)
const dreamSchoolRow = computed(() => schools.value.find((row) => row.key === dreamKey.value) || null)
async function uploadDreamImages(event) {
  const files = Array.from(event?.target?.files || [])
  if (event?.target) event.target.value = ''
  if (!files.length || uploading.value) return
  if (!dreamKey.value || !dreamSchoolRow.value) {
    toast('先选定梦校，再上传它的校园图')
    return
  }
  const row = catalog.rows.find((r) => r.key === dreamKey.value)
  if (!row) {
    toast('先在“管理我的梦校”里添加这所学校')
    return
  }
  uploading.value = true
  try {
    const newKeys = []
    for (const file of files) {
      const result = await attachmentApi.uploadImage(file, 'school')
      if (result?.key) newKeys.push(result.key)
    }
    if (!newKeys.length) throw new Error('图片上传失败，请重试')
    await schoolApi.update(dreamKey.value, {
      name: row.name, short: row.short, logo_key: row.logo_key,
      album_keys: [...(row.album_keys || []), ...newKeys],
      info: row.info, sort_order: Number(row.sort_order || 0),
    })
    await catalog.load(true)
    toast(`已上传 ${newKeys.length} 张，已显示在梦校墙上`)
  } catch (e) {
    toast(e.message || '上传失败，请重试')
  } finally {
    uploading.value = false
  }
}
const image = computed(() => active.value?.album?.[albumIndex.value % active.value.album.length] || active.value?.view)
let interval
let alive = true
let lastManual = 0
function pickSchool(school) { active.value = school; albumIndex.value = 0; lastManual = Date.now() }
function pickAlbum(index) { albumIndex.value = index; lastManual = Date.now() }
function merge(rows) {
  if (!Array.isArray(rows)) return
  schools.value = rows.map((row) => {
    const local = SCHOOL_MAP[row.key] || { color: '#526484', logo: '', view: '', motto: '', city: '' }
    // 城市不一致根因：服务端 info 里缺失或为空的字段不能覆盖本地静态数据。
    // 后台院校的 info.city 为空时，这里仍用 schools.js 里的城市（如复旦→上海），
    // 管理页则把空城市回填为本地值（见 SchoolAdminView），两边不再各说各话。
    const info = {}
    for (const [k, v] of Object.entries(row.info || {})) {
      if (v !== '' && v !== null && v !== undefined) info[k] = v
    }
    return { ...local, ...info, key: row.key, name: row.name, short: row.short,
      logo: row.logo_key || local.logo, view: row.album_keys?.[0] || local.view,
      album: row.album_keys?.length ? row.album_keys : [local.view] }
  })
}
watch(() => catalog.rows, (rows) => {
  merge(rows)
  if (active.value) active.value = schools.value.find(row => row.key === active.value.key) || null
})
onMounted(async () => {
  window.addEventListener('keydown', onKeydown)
  interval = setInterval(() => {
    // 自动轮播只属于当前梦校：点开别的学校只手动切图，不自动转。
    if (!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches && active.value && active.value.key === dreamKey.value && (active.value.album?.length || 0) > 1 && document.visibilityState === 'visible' && Date.now() - lastManual >= 10000) albumIndex.value += 1
  }, 5000)
  await catalog.load()
  if (!alive) return
  merge(catalog.rows)
  const requested=schools.value.find(row=>row.key===route.query.school)
  if(requested)pickSchool(requested)
})
onBeforeUnmount(() => { alive = false; clearInterval(interval); window.removeEventListener('keydown', onKeydown) })
function onKeydown(e) { if (e.key === 'Escape') active.value = null }
</script>

<template>
  <div>
    <div class="nav">
      <button class="back" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div class="nav-title">梦校墙</div>
    </div>

    <div class="page">
      <div class="wall-hero">
        <div class="wh-text">
          <div class="wh-title">把想去的地方，贴在每天看得见的地方</div>
          <div class="wh-sub">我的自由梦校墙 · 随时新增、删除与排序</div>
        </div>
        <div class="wh-countdown">考研初试{{days<0?'已过去':'还有'}} <strong>{{Math.abs(days)}}</strong> 天 · {{examDate}}</div>
      </div>

      <SchoolBullets />
      <div class="wall-actions">
        <button class="btn btn-primary" @click="router.push('/schools/manage')">管理我的梦校</button>
        <div v-if="dreamKey" class="dream-upload">
          <input ref="dreamUploadInput" class="dream-upload-input" type="file" accept="image/jpeg,image/png,image/webp" multiple hidden :disabled="uploading" @change="uploadDreamImages" />
          <button class="btn btn-outline" :disabled="uploading" @click="dreamUploadInput?.click()">
            <Upload :size="16" />{{ uploading ? '上传中…' : '上传我的梦校图' }}
          </button>
        </div>
      </div>
      <p v-if="dreamKey" class="upload-hint">选图即保存，第一张会成为梦校主图；只传自己的照片，不爬取官网图片。</p>
      <p v-if="!dreamKey && schools.length" class="no-dream-hint">还没有选定梦校：先选定梦校，再上传它的校园图，轮播会围着它转。</p>
      <p v-if="!schools.length">还没有梦校，点击上方按钮添加。</p>
      <input v-model="schoolQuery" class="input school-search" placeholder="搜索学校或城市，如：复旦、上海" aria-label="搜索学校" />
      <div class="school-grid">
        <button
          v-for="s in filteredSchools"
          :key="s.key"
          class="school-card"
          :style="{ '--sc': s.color }"
          @click="pickSchool(s)"
        >
          <BlobImage class="sc-view" :src="s.view" :alt="s.name" />
          <span v-if="s.key === dreamKey" class="dream-badge">我的梦校</span>
          <span v-else class="state-pill">未选定</span>
          <div class="sc-body">
            <BlobImage class="sc-logo" :src="s.logo" :alt="s.name" />
            <div class="sc-main">
              <div class="sc-name">{{ s.name }}</div>
              <div class="sc-city"><MapPin :size="11" />{{ s.city }}</div>
            </div>
            <ChevronRight :size="18" class="sc-arrow" />
          </div>
        </button>
        <!-- 不足一行时用“添加梦校”卡补位，不留空位 -->
        <button v-if="!schoolQuery.trim()" class="school-card add-school-card" @click="router.push('/schools/manage')">
          <span class="add-school-plus"><Plus :size="26" /></span>
          <span class="add-school-text">添加梦校</span>
        </button>
      </div>
      <p v-if="schoolQuery.trim() && !filteredSchools.length" class="no-result">没有找到“{{ schoolQuery.trim() }}”，换个校名或城市试试。</p>
    </div>

    <div v-if="active" class="mask" @click.self="active = null">
      <div class="sheet" :style="{ '--sc': active.color }">
        <button class="sheet-close" aria-label="关闭学校详情" @click="active = null"><X :size="18" /></button>
        <BlobImage :key="image" class="big-view" :src="image" :alt="active.name" />
        <div class="big-body">
          <BlobImage class="big-logo" :src="active.logo" :alt="active.name" />
          <div>
            <div class="big-name">{{ active.name }}</div>
            <div class="big-city"><MapPin :size="12" />{{ active.city }}</div>
          </div>
        </div>
        <div v-if="active.album?.length > 1" class="motto">
          <button v-for="(key, i) in active.album" :key="key" class="btn btn-outline btn-sm" @click="pickAlbum(i)">{{ i + 1 }}</button>
        </div>
        <p v-if="active.description || active.info?.description">{{ active.description || active.info?.description }}</p>
        <div class="motto"><Quote :size="15" />{{ active.motto }}</div>
        <p v-if="active.key === dreamKey" class="dream-now"><Check :size="15" />这是你当前的梦校</p>
        <button v-else class="btn btn-primary btn-block" @click="setAsDream(active.key)">设为我的梦校</button>
        <button class="btn btn-ghost btn-block mt8" @click="active = null">收好，继续学</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.back { border: none; background: #fff; width: 36px; height: 36px; border-radius: 10px; display: flex; align-items: center; justify-content: center; color: var(--sub); cursor: pointer; box-shadow: var(--shadow-soft); }
/* 顶部横幅收紧：标题在左、倒计时成右侧小 pill，横幅右侧不再留空 */
.wall-hero { display: flex; align-items: center; justify-content: space-between; gap: 8px 16px; flex-wrap: wrap; border-radius: 16px; padding: 14px 16px; background: linear-gradient(140deg, #0f1f3a, #31547f); color: #eef4ff; margin-bottom: 12px; }
.wh-text { flex: 1; min-width: 200px; }
.wh-title { font-size: 15px; font-weight: 700; line-height: 1.6; }
.wh-sub { font-size: 12px; color: rgba(238,244,255,.62); margin-top: 4px; }
.wh-countdown { margin-top: 0; font-size: 13px; color: #ffe9c4; white-space: nowrap; background: rgba(255,255,255,.12); padding: 6px 12px; border-radius: 999px; }
.wh-countdown strong { font-size: 18px; }
.wall-actions { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 8px; }
.wall-actions .btn { display: inline-flex; align-items: center; gap: 6px; }
.school-search { margin: 4px 0 12px; }
.no-result { font-size: 14px; color: var(--sub); text-align: center; margin: 12px 0; }
.no-dream-hint { font-size: 13px; color: var(--sub); margin: 0 0 12px; }
.dream-upload { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.dream-upload .btn { display: inline-flex; align-items: center; gap: 6px; }
.upload-hint { font-size: 12px; color: var(--faint); line-height: 1.6; margin: 0 0 12px; }
.dream-badge { position: absolute; top: 8px; right: 8px; z-index: 1; background: var(--accent, #f0a830); color: #3a2700; font-size: 11px; font-weight: 700; border-radius: 999px; padding: 3px 8px; }
/* 未选定状态同样标出，与“我的梦校”角标对齐，深色字保证对比度 */
.state-pill { position: absolute; top: 8px; right: 8px; z-index: 1; background: rgba(255,255,255,.92); color: #475569; font-size: 11px; font-weight: 700; border-radius: 999px; padding: 3px 8px; }
.school-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
@media (min-width: 600px) { .school-grid { grid-template-columns: repeat(3, 1fr); } }
@media (min-width: 960px) { .school-grid { grid-template-columns: repeat(4, 1fr); } }
.school-card { position: relative; border: none; padding: 0; border-radius: 14px; overflow: hidden; background: #fff; box-shadow: var(--shadow-soft); cursor: pointer; text-align: left; }
.sc-view { width: 100%; height: 120px; object-fit: cover; display: block; }
@media (min-width: 960px) { .sc-view { height: 140px; } }
.add-school-card { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; min-height: 176px; border: 1.5px dashed #c7c2f5; background: #f8f7ff; color: var(--primary); box-shadow: none; }
.add-school-plus { width: 48px; height: 48px; border-radius: 50%; background: #fff; display: flex; align-items: center; justify-content: center; box-shadow: var(--shadow-soft); }
.add-school-text { font-size: 14px; font-weight: 700; }
.sc-body { display: flex; align-items: center; gap: 10px; padding: 12px; background: #fff; }
.sc-logo { width: 32px; height: 32px; border-radius: 50%; object-fit: cover; border: 1.5px solid var(--sc); }
.sc-main { flex: 1; min-width: 0; }
.sc-name { font-size: 14px; font-weight: 700; color: var(--ink); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.sc-city { display: flex; align-items: center; gap: 2px; font-size: 12px; color: var(--faint); margin-top: 2px; }
.sc-arrow { color: #94a3b8; flex-shrink: 0; }
.mask { position: fixed; inset: 0; background: rgba(15,23,42,.5); display: flex; align-items: flex-end; justify-content: center; z-index: 150; }
.sheet { position: relative; width: 100%; max-width: 520px; background: #fff; border-radius: 22px 22px 0 0; overflow: hidden; padding-bottom: calc(18px + env(safe-area-inset-bottom)); }
.sheet-close { position: absolute; top: 12px; right: 12px; z-index: 2; width: 34px; height: 34px; border-radius: 50%; border: none; background: rgba(255,255,255,.92); color: #1e293b; display: flex; align-items: center; justify-content: center; cursor: pointer; box-shadow: 0 2px 8px rgba(15,23,42,.25); }
.dream-now { display: flex; align-items: center; gap: 6px; margin: 14px 18px; font-size: 14px; font-weight: 700; color: #15803d; }
.big-view { width: 100%; height: 190px; object-fit: cover; display: block; }
.big-body { display: flex; align-items: center; gap: 11px; padding: 16px 18px 0; }
.big-logo { width: 46px; height: 46px; border-radius: 50%; object-fit: cover; border: 2px solid var(--sc); }
.big-name { font-size: 16px; font-weight: 800; }
.big-city { display: flex; align-items: center; gap: 3px; font-size: 12px; color: var(--faint); margin-top: 2px; }
.motto { display: flex; align-items: flex-start; gap: 6px; margin: 14px 18px; font-size: 14px; line-height: 1.7; color: var(--sc); font-weight: 600; }
.sheet .btn { width: calc(100% - 36px); margin: 0 18px; }
</style>
