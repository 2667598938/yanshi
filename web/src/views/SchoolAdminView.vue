<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { schoolApi, attachmentApi } from '../api'
import { useSchoolsStore } from '../stores/schools'
import { useAuthStore } from '../stores/auth'
import { useToast } from '../composables/useToast'
import { askConfirm } from '../composables/useConfirm'
import { useProfileStore } from '../stores/profile'
import BlobImage from '../components/BlobImage.vue'
import { SCHOOL_MAP } from '../data/schools'
import { db, uid, localAccountScope } from '../db'
const router = useRouter()
const { toast } = useToast()
const profile = useProfileStore()
const auth = useAuthStore()
const catalog = useSchoolsStore()
const rows = computed(() => catalog.rows)
const selected = ref(''), busy = ref(false), loading = ref(true), uploading = ref(false)
const logoInput = ref(null), albumInput = ref(null)
const setAsDream = ref(false)
const form = ref({ key: '', name: '', short: '', logo_key: '', album_keys: [], info: {} })

// 城市不一致的另一半根因：后台 info.city 为空时，表单直接显示空，
// 而梦校墙用 schools.js 的静态城市兜底，于是两边各说各话。
// 这里用本地静态数据（schools.js）回填缺失/为空的城市、校训、主题色；
// 保存时城市为空也回落到本地值，不把空字符串写回后台覆盖已知城市。
function fillInfoFromLocal(key, info) {
  const local = SCHOOL_MAP[key] || {}
  const clean = {}
  for (const [k, v] of Object.entries(info || {})) {
    if (v !== '' && v !== null && v !== undefined) clean[k] = v
  }
  return {
    city: clean.city || local.city || '',
    motto: clean.motto || local.motto || '',
    color: clean.color || local.color || '#526484',
    description: clean.description || '',
  }
}
function choose(key) {
  selected.value = key
  const row = rows.value.find(row => row.key === key)
  form.value = row ? JSON.parse(JSON.stringify(row)) : { key: '', name: '', short: '', logo_key: '', album_keys: [], info: {} }
  form.value.logo_key = form.value.logo_key || ''
  form.value.album_keys = form.value.album_keys || []
  form.value.info = fillInfoFromLocal(key, form.value.info)
  // 打开管理页默认勾选“同时设为我的梦校”当且仅当正在编辑当前梦校。
  setAsDream.value = !!key && key === auth.user?.target_school
}
// 新增院校查重：同名或同简称已有院校时提醒，避免重复建校（只提醒，不拦截）。
const duplicateWarning = computed(() => {
  if (selected.value) return ''
  const name = form.value.name.trim()
  const short = form.value.short.trim()
  if (!name && !short) return ''
  const hit = rows.value.find((r) =>
    (name && r.name === name) || (short && r.short === short))
  return hit ? `已有院校「${hit.name}」，请确认不是重复建校。` : ''
})
function makeCover(i) {
  if (i <= 0 || i >= form.value.album_keys.length) return
  const [key] = form.value.album_keys.splice(i, 1)
  form.value.album_keys.unshift(key)
}
onMounted(async () => {
  await catalog.load(true)
  // 默认选中当前梦校，不再默认第一所（清华）。
  const dream = auth.user?.target_school
  choose(rows.value.some((r) => r.key === dream) ? dream : rows.value[0]?.key || '')
  loading.value = false
})
async function upload(event, logo = false) {
  const files = Array.from(event.target.files || []); event.target.value = ''
  if (!files.length || uploading.value) return
  if (!selected.value && !form.value.name.trim()) { toast('先填写院校名，再上传图片'); return }
  uploading.value = true
  try {
    for (const file of (logo ? files.slice(0, 1) : files)) {
      const result = await attachmentApi.uploadImage(file, 'school')
      if (logo) form.value.logo_key = result.key
      else form.value.album_keys.push(result.key)
    }
    // 上传后即保存：不再“暂存 + 再点保存”两步丢图。
    const row = await save(true)
    if (row) toast(logo ? '校徽已上传并保存' : `已上传 ${files.length} 张校园图并保存`)
  } catch (e) { toast(e.message) }
  finally { uploading.value = false }
}
async function save(quiet = false) {
  const scope = localAccountScope()
  if (!form.value.name.trim()) { toast('请填写院校名'); return null }
  const local = SCHOOL_MAP[selected.value || form.value.key] || {}
  const info = { ...form.value.info }
  if (!String(info.city || '').trim() && local.city) info.city = local.city
  // choose() 会按当前梦校重算勾选框，先把用户的勾选记下来。
  const wantDream = setAsDream.value
  busy.value = true
  try {
    const body = { name: form.value.name.trim(), short: form.value.short, logo_key: form.value.logo_key,
      album_keys: form.value.album_keys, info, sort_order: Number(form.value.sort_order || 0) }
    const row = selected.value ? await schoolApi.update(selected.value, body)
      : await schoolApi.create({ ...body, key: form.value.key.trim() || uid('school-') })
    await catalog.updateCatalog([...rows.value.filter(r => r.key !== row.key), row], scope)
    choose(row.key)
    if (wantDream) {
      try { await profile.save({ target_school: row.key }); if (!quiet) toast('已保存并设为我的梦校') }
      catch (e) { toast(e.message) }
    } else if (!quiet) {
      toast('已保存，返回首页即可看到新校徽与校园图轮播')
    }
    return row
  } catch (e) { toast(e.message); return null }
  finally { busy.value = false }
}
async function removeSchool(){
 if(!selected.value||!(await askConfirm('删除这所学校？它的校园图与梦校记录会一起删除，无法恢复。', { danger: true, confirmLabel: '确认删除' })))return
 const scope=localAccountScope(), key=selected.value
 busy.value=true
 try{await schoolApi.remove(key);await catalog.updateCatalog(rows.value.filter(row=>row.key!==key),scope);choose(rows.value[0]?.key||'');toast('已删除')}catch(e){toast(e.message)}
 finally{busy.value=false}
}
async function research(){
 if(!form.value.name.trim())return toast('请先填写学校名称')
 await db.kv.put({key:'ai:draft',value:{content:`请辅助整理${form.value.name}的学校简介和可供核实的官方公开信息。只提供文本建议，不自动修改院校；无法联网核实时请明确说明。`,images:[]}})
 router.push('/ai')
}
</script>
<template>
  <div class="page">
    <button class="btn btn-outline" @click="router.back()">返回</button><h2>我的梦校与校园相册</h2>
    <p v-if="loading" class="loading-hint">正在加载院校列表…</p>
    <template v-else>
    <select class="input" :value="selected" :disabled="busy" aria-label="选择要编辑的院校" @change="choose($event.target.value)">
      <option v-for="row in rows" :key="row.key" :value="row.key">{{ row.name }}</option><option value="">新增院校</option>
    </select>
    <p v-if="duplicateWarning" class="dup-warning">{{ duplicateWarning }}</p>
    <div class="card mt16">
      <!-- 技术 slug 已隐藏：后端仍用它做主键，前端不再让用户看到或填写 -->
      <section class="form-section">
        <h3 class="section-title">基本信息</h3>
        <label>院校名 <span class="required" aria-label="必填">*</span><input v-model="form.name" class="input" maxlength="80" placeholder="如：复旦大学" /></label>
        <label>简称<input v-model="form.short" class="input" maxlength="40" placeholder="如：复旦" /></label>
        <label>城市 <span class="required" aria-label="必填">*</span><input v-model="form.info.city" class="input" maxlength="40" placeholder="如：上海" /></label>
        <label>校训<input v-model="form.info.motto" class="input" maxlength="120" placeholder="如：博学而笃志，切问而近思" /></label>
        <label>简介<textarea v-model="form.info.description" class="input" maxlength="2000" placeholder="一句话介绍这所学校"></textarea></label>
        <button class="btn btn-outline" @click="research">AI辅助整理信息（手动核实录入）</button>
        <p class="upload-hint">将学校名称带入 AI 对话，请使用自己的 Key。此入口提供文字建议，不自动联网核实或回填；录入前请核对学校官网。</p>
      </section>
      <section class="form-section">
        <h3 class="section-title">图片</h3>
        <p class="upload-hint">图片上传后立即保存，不用再点保存；第一张校园图会成为梦校主图。</p>
        <div class="upload-block">
          <div class="upload-label">校徽图片</div>
          <input ref="logoInput" type="file" accept="image/jpeg,image/png,image/webp" hidden :disabled="busy || uploading" @change="upload($event, true)" />
          <div class="upload-row">
            <button class="btn btn-outline btn-sm" :disabled="busy || uploading" @click="logoInput?.click()">{{ uploading ? '上传中…' : (form.logo_key ? '更换校徽图片' : '选择校徽图片') }}</button>
            <button v-if="form.logo_key" class="btn btn-ghost btn-sm" :disabled="busy || uploading" @click="form.logo_key = ''">使用默认校徽</button>
          </div>
          <div v-if="form.logo_key" class="badge-preview">
            <BlobImage class="seal-preview" :src="form.logo_key" alt="当前校徽" />
            <span>当前校徽，保存后会在首页、一起学和梦校墙同步显示。</span>
          </div>
          <p v-else class="upload-hint">未上传时使用内置校徽或校名首字。</p>
        </div>
        <div class="upload-block">
          <div class="upload-label">校园图（可多选）</div>
          <input ref="albumInput" type="file" accept="image/jpeg,image/png,image/webp" multiple hidden :disabled="busy || uploading" @change="upload($event)" />
          <div class="upload-row">
            <button class="btn btn-outline btn-sm" :disabled="busy || uploading" @click="albumInput?.click()">{{ uploading ? '上传中…' : '选择校园图' }}</button>
            <span class="upload-hint">一次可选多张；第一张作为梦校主图，其余会在首页自动轮播。校徽请用上方入口，不要重复选进校园图。</span>
          </div>
          <div v-if="form.album_keys.length" class="album">
            <div v-for="(key, i) in form.album_keys" :key="key + i" class="album-item">
              <BlobImage class="preview" :src="key" alt="校园图" />
              <span v-if="i === 0" class="cover-tag">主图</span>
              <div class="album-actions">
                <button v-if="i > 0" class="btn btn-ghost btn-sm" :disabled="busy || uploading" @click="makeCover(i)">设为主图</button>
                <button class="btn btn-ghost btn-sm" :disabled="busy || uploading" @click="form.album_keys.splice(i, 1)">移除</button>
              </div>
            </div>
          </div>
          <p v-else class="upload-hint">还没有校园图；上传后可在首页看到校园图轮播。</p>
        </div>
      </section>
      <section class="form-section">
        <h3 class="section-title">排序与主题</h3>
        <label>排序（小值靠前）<input v-model.number="form.sort_order" type="number" class="input" /></label>
        <label>主题色<input v-model="form.info.color" type="color" /></label>
      </section>
      <label class="dream-check"><input v-model="setAsDream" type="checkbox" /> 同时设为我的梦校</label>
      <button class="btn btn-primary btn-block mt16" :disabled="busy || loading" @click="save()">{{ busy ? '保存中…' : '保存院校' }}</button>
      <!-- 危险区：删除与保存区隔离，移到页底 -->
      <section v-if="selected" class="danger-zone">
        <h3 class="danger-title">危险操作</h3>
        <p class="upload-hint">删除后这所学校的校园图与梦校记录无法恢复，其他成员的梦校不受影响。</p>
        <button class="btn btn-danger" :disabled="busy" @click="removeSchool">删除本校</button>
      </section>
    </div>
    </template>
  </div>
</template>
<style scoped>
label { display: block; margin: 12px 0; font-size: 14px; }
label .input { margin-top: 6px; }
.required { color: #dc2626; font-weight: 700; }
.loading-hint { font-size: 14px; color: var(--sub); margin: 16px 0; }
.dup-warning { margin: 10px 0 0; padding: 10px 12px; border-radius: 12px; background: #fff7ed; color: #9a3412; font-size: 14px; line-height: 1.6; }
.form-section { padding: 4px 0 16px; border-bottom: 1px solid var(--line); margin-bottom: 16px; }
.form-section:last-of-type { border-bottom: none; margin-bottom: 0; }
.section-title { font-size: 15px; font-weight: 800; margin: 8px 0 4px; }
.dream-check { display: flex; align-items: center; gap: 8px; font-size: 14px; font-weight: 600; margin: 16px 0 0; cursor: pointer; }
.dream-check input { width: 18px; height: 18px; accent-color: var(--primary); }
.danger-zone { margin-top: 20px; padding: 14px; border: 1.5px solid #fecaca; border-radius: 14px; background: #fff7f7; }
.danger-title { font-size: 14px; font-weight: 800; color: #b91c1c; margin: 0 0 4px; }
.upload-block { margin: 16px 0; padding-top: 12px; border-top: 1px dashed var(--line); }
.upload-label { font-size: 14px; font-weight: 600; }
.upload-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.upload-hint { font-size: 12px; color: var(--faint); line-height: 1.6; margin: 6px 0 0; }
.badge-preview { display: flex; align-items: center; gap: 10px; margin-top: 10px; font-size: 12px; color: var(--sub); line-height: 1.6; }
.seal-preview { width: 64px; height: 64px; border-radius: 50%; object-fit: cover; background: #fff; border: 1px solid var(--line); flex-shrink: 0; }
.album { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 10px; }
.album-item { position: relative; display: flex; flex-direction: column; gap: 4px; width: 96px; }
.album-item .preview { width: 96px; height: 72px; object-fit: cover; border-radius: 10px; border: 1px solid var(--line); }
.cover-tag { position: absolute; top: 4px; left: 4px; padding: 2px 6px; border-radius: 999px; background: rgba(79, 70, 229, 0.9); color: #fff; font-size: 12px; font-weight: 700; }
.album-actions { display: flex; gap: 2px; flex-wrap: wrap; }
.album-actions .btn { padding: 2px 4px; font-size: 12px; min-height: 0; }
</style>
