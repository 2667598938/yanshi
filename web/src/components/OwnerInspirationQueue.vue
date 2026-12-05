<script setup>
import { ref, computed, reactive, onMounted, onBeforeUnmount } from 'vue'
import { ownerOperations } from '../api/owner'
import OwnerContentImage from './OwnerContentImage.vue'
const props = defineProps({ token: { type: String, required: true }, drafts: { type: Object, default: () => ({}) } })
const emit = defineEmits(['processed', 'session-invalid'])
const drafts = computed(() => reactive(props.drafts))
const data = ref(null), status = ref('pending'), loading = ref(false), busy = ref(false), error = ref(''), message = ref('')
const images = ref({}), confirmations = ref({})
const labels = { pending: '待审核', approved: '已通过', rejected: '已驳回', withdrawn: '作者已撤回', taken_down: '已下架', all: '全部状态' }
const controller = new AbortController()
let alive = true
const key = item => item.id + ':' + item.revision
function draft(item) { return drafts.value['inspiration:' + item.id] ||= { action: 'approve', note: '' } }
function failure(e) { if (alive) { error.value = e.message; if (e.status === 401) emit('session-invalid') } }
async function load(more = false) {
  if (loading.value || busy.value) return
  loading.value = true; error.value = ''
  const cursor = more ? data.value?.next_before_id : null
  try {
    const result = await ownerOperations('/inspirations?' + new URLSearchParams({ status: status.value, ...(cursor ? { before_id: cursor } : {}) }), { token: props.token, signal: controller.signal })
    if (!alive) return
    data.value = { ...result, items: more ? [...(data.value?.items || []), ...result.items] : result.items }
    confirmations.value = {}
  } catch (e) { failure(e) }
  finally { if (alive) loading.value = false }
}
async function changeStatus() { data.value = null; confirmations.value = {}; await load() }
async function process(item, action) {
  if (busy.value || loading.value) return
  error.value = ''; message.value = ''
  const input = draft(item)
  if (action === 'takedown' && !confirmations.value[key(item)]) { error.value = '请明确确认将此投稿移出公开展示和弹幕池'; return }
  if (action === 'review' && input.action === 'approve' && item.has_image && !images.value[key(item)]) { error.value = '请先确认投稿配图加载完成'; return }
  busy.value = true
  try {
    const result = await ownerOperations('/inspirations/' + item.id + '/' + action, {
      token: props.token, signal: controller.signal,
      body: { expected_revision: item.revision, note: input.note, ...(action === 'review' ? { action: input.action } : {}) },
    })
    if (!alive) return
    message.value = (action === 'review' ? '投稿审核' : '投稿下架') + '已处理，回执：' + result.receipt_id
    delete drafts.value['inspiration:' + item.id]; delete confirmations.value[key(item)]
    emit('processed')
  } catch (e) { failure(e) }
  finally { if (alive) busy.value = false }
  if (alive && !error.value) await load()
}
onMounted(() => load())
onBeforeUnmount(() => { alive = false; controller.abort() })
</script>

<template>
  <section class="owner-inspiration-queue" aria-label="Owner 励志投稿治理">
    <h2>励志投稿审核与下架</h2>
    <p>通过后进入现有公开展示和梦想墙弹幕池；下架不会删除原稿，会向作者说明原因。</p>
    <label for="owner-inspiration-status">投稿状态</label>
    <select id="owner-inspiration-status" v-model="status" :disabled="loading || busy" @change="changeStatus"><option v-for="(label,value) in labels" :key="value" :value="value">{{ label }}</option></select>
    <button class="btn btn-outline" :disabled="loading || busy" @click="load()">刷新励志投稿</button>
    <p v-if="loading" role="status">正在读取投稿…</p><p v-if="error" role="alert">{{ error }}</p><p v-if="message" role="status">{{ message }}</p>
    <p v-if="!data && !loading">投稿队列尚未读取成功。</p><p v-else-if="data && !data.items.length">该状态暂无投稿。</p>
    <article v-for="item in data?.items || []" :key="item.id">
      <h3>投稿 #{{ item.id }} · {{ item.nickname }}</h3><p class="submitted-content">{{ item.content }}</p><p>{{ item.status_label }}</p>
      <OwnerContentImage v-if="item.has_image" :id="item.id" :token="token" :revision="item.revision" @loaded="images[key(item)] = true" @failed="images[key(item)] = false" @session-invalid="emit('session-invalid')" />
      <p v-if="item.review_note">已有处理说明：{{ item.review_note }}</p>
      <form v-if="item.can_review" @submit.prevent="process(item, 'review')">
        <label :for="'inspiration-action-'+item.id">审核结果</label><select :id="'inspiration-action-'+item.id" v-model="draft(item).action" :disabled="busy || loading"><option value="approve" :disabled="item.can_publish === false">通过</option><option value="reject">驳回</option></select>
        <p v-if="item.can_publish === false">投稿账号当前不可发布，可填写原因驳回。</p>
        <label :for="'inspiration-note-'+item.id">处理说明（驳回至少五个字，作者可见）</label><textarea :id="'inspiration-note-'+item.id" v-model="draft(item).note" maxlength="300" :disabled="busy || loading" />
        <p v-if="item.has_image && !images[key(item)]">请先加载配图再通过；图片无法加载时可填写说明驳回。</p>
        <button class="btn btn-primary" :disabled="busy || loading || draft(item).action === 'approve' && (item.can_publish === false || item.has_image && !images[key(item)])">提交投稿审核</button>
      </form>
      <form v-if="item.can_takedown" @submit.prevent="process(item, 'takedown')">
        <label :for="'inspiration-takedown-'+item.id">下架原因（至少五个字，作者可见）</label><textarea :id="'inspiration-takedown-'+item.id" v-model="draft(item).note" maxlength="300" :disabled="busy || loading" />
        <label><input v-model="confirmations[key(item)]" type="checkbox" :disabled="busy || loading" />我确认将此投稿移出公开展示和弹幕池</label>
        <button class="btn btn-outline" :disabled="busy || loading">确认下架投稿</button>
      </form>
    </article>
    <button v-if="data?.next_before_id" class="btn btn-outline" :disabled="busy || loading" @click="load(true)">读取更多投稿</button>
  </section>
</template>

<style scoped>
.owner-inspiration-queue{margin:24px 0;padding:20px 0;border-block:1px solid #ccc;overflow-wrap:anywhere}article{padding:16px 0;border-bottom:1px solid #ddd}form{display:grid;gap:10px}textarea,select{min-width:0;max-width:100%;box-sizing:border-box;font:inherit;padding:10px;border:1px solid #bbb;border-radius:8px}textarea{min-height:80px}button{margin:8px 8px 8px 0}.submitted-content{white-space:pre-wrap}[role=alert]{color:#a12030}[role=status]{color:#256044}
</style>
