<script setup>
import { computed, nextTick, ref, watch, onMounted, onBeforeUnmount } from 'vue'
import BlobImage from './BlobImage.vue'
import { useSchoolsStore } from '../stores/schools'
import { MapPin } from 'lucide-vue-next'
import { SCHOOL_MAP } from '../data/schools'
import { useAuthStore } from '../stores/auth'
import { useProfileStore } from '../stores/profile'
import { useToast } from '../composables/useToast'
import { useRouter } from 'vue-router'
import SchoolBullets from './SchoolBullets.vue'

const schools = ref([])
const catalog = useSchoolsStore()
const auth = useAuthStore()
const router = useRouter()
const profile = useProfileStore()
const { toast } = useToast()
const choosing = ref(false)
const switching = ref(false)
const schoolPicker = ref(null)
const candidateSchool = ref('')
// 只认用户自己选定的梦校：target_school 为空 = 还没选，不默认展示别人的学校。
const dreamKey = computed(() => auth.user?.target_school || '')
function mergeSchools(rows) {
  if (!Array.isArray(rows)) return
  schools.value = rows.map((row) => {
    const local = SCHOOL_MAP[row.key] || { color: '#526484', logo: '', view: '', motto: '', city: '' }
    return { ...local, ...row.info, key: row.key, name: row.name, short: row.short,
      logo: row.logo_key || local.logo, view: row.album_keys?.[0] || local.view,
      album: row.album_keys?.length ? row.album_keys : [local.view] }
  })
}
watch(() => catalog.rows, mergeSchools, { immediate: true })
const school = computed(() => {
  if (!dreamKey.value) return null
  return schools.value.find((row) => row.key === dreamKey.value)
    || (SCHOOL_MAP[dreamKey.value] ? { ...SCHOOL_MAP[dreamKey.value], key: dreamKey.value } : null)
})
// 首页第一屏最醒目的是自己的梦校风景：只轮播当前梦校的相册，有几张轮几张，
// 只有一张就静态展示；不再切到别的学校。倒计时在下方 exam-strip 同屏显示。
const albumIndex = ref(0)
let albumTimer
let albumManualAt = 0
const albumPaused = ref(false)
const albumImages = computed(() => {
  if (!school.value) return []
  const list = (school.value.album || []).filter((key) => key && key !== school.value.logo)
  return list.length ? [...new Set(list)] : (school.value.view && school.value.view !== school.value.logo ? [school.value.view] : [])
})
const campusImage = computed(() => albumImages.value[albumIndex.value] || school.value?.view || '')
function pickAlbum(i) {
  albumIndex.value = i
  albumManualAt = Date.now()
}
onMounted(async () => {
  albumTimer = setInterval(() => {
    if (albumPaused.value || albumImages.value.length < 2) return
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches || document.visibilityState !== 'visible') return
    if (Date.now() - albumManualAt < 12000) return
    albumIndex.value = (albumIndex.value + 1) % albumImages.value.length
  }, 5000)
  await catalog.load()
})
onBeforeUnmount(() => { clearInterval(albumTimer) })
watch(() => school.value?.key, () => { albumIndex.value = 0 })
watch(() => albumImages.value.length, (n) => { if (albumIndex.value >= n) albumIndex.value = 0 })
function goDreamWall(key) {
  router.push(key ? { path: '/dream-wall', query: { school: key } } : '/dream-wall')
}

async function openSchoolPicker() {
  if (!schools.value.length) return goDreamWall()
  candidateSchool.value = dreamKey.value
  choosing.value = true
  await nextTick()
  schoolPicker.value?.focus()
}

async function selectDreamSchool() {
  const key = candidateSchool.value
  if (!key || key === dreamKey.value || switching.value) return
  switching.value = true
  try {
    await profile.save({ target_school: key })
    choosing.value = false
    toast('梦校已切换')
  } catch (error) {
    toast(error.message || '切换失败，请重试')
  } finally {
    switching.value = false
  }
}
</script>

<template>
  <div class="hero" :style="{ '--sc': school?.color || '#312e81' }" @mouseenter="albumPaused = true" @mouseleave="albumPaused = false">
    <BlobImage v-if="school" :key="school.key + campusImage" class="hero-bg" :src="campusImage" :alt="school.name" />
    <div class="hero-veil"></div>

    <div class="hero-inner">
      <template v-if="school">
        <div class="hero-top">
          <BlobImage class="seal" :src="school.logo" :alt="school.name + '校徽'" />
          <div class="school-meta">
            <button class="school-name" style="background:transparent;border:none;color:inherit" @click="goDreamWall(school.key)">{{ school.name }} · 查看相册</button>
            <div class="school-motto">{{ school.motto }}</div>
            <div class="school-city">
              <MapPin :size="11" :stroke-width="2.4" />
              <span>{{ school.city }}</span>
            </div>
          </div>
          <span class="dream-tag">我的梦校</span>
        </div>

        <div class="hero-bullets"><SchoolBullets /></div>
        <div class="hero-bottom">
          <div v-if="albumImages.length > 1" class="album-dots">
            <span class="album-count">校园图 {{ albumIndex + 1 }} / {{ albumImages.length }}</span>
            <button
              v-for="(img, i) in albumImages"
              :key="img"
              type="button"
              class="album-dot"
              :class="{ on: i === albumIndex }"
              :aria-label="`查看第 ${i + 1} 张校园图`"
              @click.stop="pickAlbum(i)"
            ></button>
          </div>
        </div>
      </template>
      <template v-else>
        <div class="hero-empty">
          <div class="hero-empty-title">还没有选定梦校</div>
          <p>先选一个目标学校，首页和梦校墙都会围着它转。</p>
          <button v-if="!choosing" class="btn btn-primary pick-dream-btn" @click="openSchoolPicker">选你的梦校</button>
        </div>
      </template>
      <div class="hero-dream-actions">
        <button v-if="school && !choosing" type="button" @click="openSchoolPicker">切换梦校</button>
        <form v-if="choosing" class="hero-dream-picker" @submit.prevent="selectDreamSchool" @keydown.esc="!switching && (choosing = false)">
          <select ref="schoolPicker" v-model="candidateSchool" aria-label="选择梦校" :disabled="switching">
            <option value="" disabled>选择梦校</option>
            <option v-for="option in schools" :key="option.key" :value="option.key">{{ option.name }}</option>
          </select>
          <button type="submit" :disabled="switching || !candidateSchool || candidateSchool === dreamKey">设为梦校</button>
          <button type="button" :disabled="switching" @click="choosing = false">取消</button>
        </form>
        <button type="button" @click="router.push({ path: '/schools/manage', query: { new: '1' } })">新增梦校</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.hero {
  position: relative;
  min-height: 288px;
  color: #fff;
  overflow: hidden;
  /* 与蓝紫主题同源的深靛色，避免藏青割裂 */
  background: linear-gradient(160deg, #312e81, #1e1b4b);
  border-radius: 0 0 24px 24px;
}
.hero-dream-actions { position: relative; display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
.hero-dream-picker { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; max-width: 100%; }
.hero-dream-actions button, .hero-dream-actions select {
  min-height: 36px;
  max-width: 100%;
  padding: 6px 12px;
  border: 1px solid rgba(255, 255, 255, .48);
  border-radius: 999px;
  background: rgba(30, 27, 75, .76);
  color: #fff;
  font: inherit;
  font-size: 13px;
}
.hero-dream-actions button:hover { background: #312e81; }
.hero-bg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  animation: bg-in 0.45s ease;
}
@keyframes bg-in {
  from {
    opacity: 0.3;
    transform: scale(1.04);
  }
  to {
    opacity: 1;
    transform: scale(1);
  }
}
.hero-veil {
  position: absolute;
  inset: 0;
  /* 靛紫蒙层：把校园照片统一进主色系 */
  background: linear-gradient(
    180deg,
    rgba(49, 46, 129, 0.55) 0%,
    rgba(49, 46, 129, 0.3) 34%,
    rgba(30, 27, 75, 0.66) 78%,
    rgba(17, 20, 50, 0.94) 100%
  );
}
.hero-inner {
  position: relative;
  z-index: 2;
  padding: 16px;
  min-height: 288px;
  display: flex;
  flex-direction: column;
}

.hero-top {
  display: flex;
  align-items: center;
  gap: 8px;
}
.seal {
  flex-shrink: 0;
  width: 50px;
  height: 50px;
  border-radius: 50%;
  object-fit: cover;
  background: #fff;
  border: 2px solid rgba(255, 255, 255, 0.75);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.25);
}
.school-meta {
  flex: 1;
  min-width: 0;
}
.school-name {
  padding: 0;
  text-align: left;
  line-height: 24px;
  font-size: 16px;
  font-weight: 800;
  letter-spacing: 0;
}
.school-motto {
  font-size: 14px;
  color: rgba(255, 255, 255, 0.86);
  margin-top: 1px;
}
.school-city {
  display: flex;
  align-items: center;
  gap: 3px;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.72);
  margin-top: 2px;
}
.dream-tag {
  flex-shrink: 0;
  white-space: nowrap;
  min-height: 44px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1px solid rgba(255, 255, 255, 0.55);
  background: var(--sc);
  color: #fff;
  border-radius: 999px;
  padding: 8px 12px;
  font-size: 12px;
  font-weight: 600;
}
.hero-empty {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  gap: 8px;
  padding: 16px 0;
}
.hero-empty-title {
  font-size: 18px;
  font-weight: 800;
}
.hero-empty p {
  margin: 0;
  font-size: 14px;
  color: rgba(255, 255, 255, 0.8);
}
.hero-bullets { margin-top: auto; min-width: 0; }
.album-dots {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 6px;
  padding: 4px 2px 0;
}
.album-count {
  margin-right: 2px;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.7);
  letter-spacing: 0.3px;
}
.album-dot {
  width: 6px;
  height: 6px;
  padding: 0;
  border: none;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.42);
  cursor: pointer;
  transition: width 0.24s ease, background-color 0.24s ease;
}
.album-dot.on {
  width: 18px;
  background: #fff;
}

@media (max-height: 560px) and (min-width: 600px) {
  .hero, .hero-inner { min-height: 210px; }
  .hero-inner { padding: 12px 16px; }
  .hero-top .seal { width: 42px; height: 42px; }
  .album-dots { padding-bottom: 2px; }
}
</style>
