<script setup>
import { computed, ref, watch, onMounted, onBeforeUnmount } from 'vue'
import BlobImage from './BlobImage.vue'
import { useSchoolsStore } from '../stores/schools'
import { MapPin } from 'lucide-vue-next'
import { SCHOOL_MAP } from '../data/schools'
import { useAuthStore } from '../stores/auth'
import { useAppStore } from '../stores/app'
import { useProfileStore } from '../stores/profile'
import { useToast } from '../composables/useToast'
import { useRouter } from 'vue-router'

const schools = ref([])
const catalog = useSchoolsStore()
const auth = useAuthStore()
const app = useAppStore()
const profile = useProfileStore()
const { toast } = useToast()
const router = useRouter()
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
// 首页第一屏最醒目的是倒计时，梦校卡是次要卡：图上不压任何文字，
// 校名 / 城市 / 校训 / 操作都放在图下方的实底卡片区；只轮播当前梦校的相册，
// 有几张轮几张，只有一张就静态展示；不再切到别的学校。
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
// 设为梦校：把当前这所学校写进个人 target_school（服务端落库，与设置页同一字段）。
const savingDream = ref(false)
async function setAsDream() {
  if (!school.value || savingDream.value) return
  savingDream.value = true
  try {
    await profile.save({ target_school: school.value.key })
    toast('已设为你的梦校')
  } catch (e) {
    toast(e.message || '设置失败，请重试')
  } finally {
    savingDream.value = false
  }
}
// 收起 / 展开梦校的开关长在这张卡自己身上，不再放在中央列顶部。
function collapseHero() {
  app.setHeroCollapsed(true)
}
</script>

<template>
  <section class="hero" aria-label="我的梦校" @mouseenter="albumPaused = true" @mouseleave="albumPaused = false">
    <template v-if="school">
      <div class="hero-media">
        <BlobImage :key="school.key + campusImage" class="hero-bg" :src="campusImage" :alt="school.name" />
      </div>
      <div class="hero-body">
        <div class="hero-head">
          <BlobImage class="seal" :src="school.logo" :alt="school.name + '校徽'" />
          <div class="school-meta">
            <button class="school-name" type="button" @click="goDreamWall(school.key)">{{ school.name }}</button>
            <div v-if="school.motto" class="school-motto">{{ school.motto }}</div>
            <div v-if="school.city" class="school-city">
              <MapPin :size="11" :stroke-width="2.4" />
              <span>{{ school.city }}</span>
            </div>
          </div>
        </div>
        <div class="hero-actions">
          <button class="btn btn-primary btn-sm hero-primary-btn" type="button" :disabled="savingDream" @click="setAsDream">设为梦校</button>
          <button class="btn btn-outline btn-sm" type="button" @click="goDreamWall(school.key)">查看相册</button>
          <button class="btn btn-ghost btn-sm hero-collapse-btn" type="button" @click="collapseHero">收起梦校</button>
        </div>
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
        <button class="btn btn-primary pick-dream-btn" @click="goDreamWall()">选你的梦校</button>
        <button class="btn btn-ghost btn-sm hero-collapse-btn" type="button" @click="collapseHero">收起梦校</button>
      </div>
    </template>
  </section>
</template>

<style scoped>
.hero {
  position: relative;
  margin: 12px 16px 0;
  overflow: hidden;
  color: var(--ink);
  background: var(--card);
  border: 1px solid rgba(255, 255, 255, 0.85);
  border-radius: 20px;
  box-shadow: var(--shadow-soft);
}
.hero-media {
  position: relative;
  aspect-ratio: 16 / 9;
  max-height: 200px;
  overflow: hidden;
  background: linear-gradient(160deg, #312e81, #1e1b4b);
}
.hero-bg {
  display: block;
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
.hero-body {
  padding: 14px 16px 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.hero-head {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}
.seal {
  flex-shrink: 0;
  width: 44px;
  height: 44px;
  border-radius: 50%;
  object-fit: cover;
  background: #fff;
  border: 1px solid var(--line);
  box-shadow: 0 2px 8px rgba(17, 24, 39, 0.08);
}
.school-meta {
  flex: 1;
  min-width: 0;
}
.school-name {
  padding: 0;
  border: none;
  background: transparent;
  cursor: pointer;
  text-align: left;
  line-height: 24px;
  font-size: 17px;
  font-weight: 800;
  color: var(--ink);
}
.school-motto {
  font-size: 13px;
  line-height: 20px;
  color: var(--sub);
  margin-top: 2px;
}
.school-city {
  display: flex;
  align-items: center;
  gap: 3px;
  font-size: 12px;
  color: var(--faint);
  margin-top: 2px;
}
.hero-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.hero-actions .btn-sm {
  min-height: 36px;
  padding: 6px 14px;
}
.hero-collapse-btn {
  margin-left: auto;
}
.hero-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  gap: 10px;
  padding: 28px 16px;
}
.hero-empty-title {
  font-size: 17px;
  font-weight: 800;
}
.hero-empty p {
  margin: 0;
  font-size: 14px;
  color: var(--sub);
}
.hero-empty .hero-collapse-btn {
  margin-left: 0;
}
.album-dots {
  display: flex;
  align-items: center;
  gap: 6px;
  padding-top: 2px;
}
.album-count {
  margin-right: 2px;
  font-size: 12px;
  color: var(--sub);
  letter-spacing: 0.3px;
}
.album-dot {
  width: 8px;
  height: 8px;
  min-height: 0;
  padding: 0;
  border: none;
  border-radius: 999px;
  background: rgba(79, 70, 229, 0.28);
  cursor: pointer;
  transition: width 0.24s ease, background-color 0.24s ease;
}
.album-dot.on {
  width: 18px;
  background: var(--primary);
}
@media (max-width: 520px) {
  .hero-media {
    max-height: 168px;
  }
}
</style>
