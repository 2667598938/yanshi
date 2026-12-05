<script setup>
import { ref, toRef, onMounted, onBeforeUnmount } from 'vue'
import { ownerOperations } from '../api/owner'
const props = defineProps({ token: { type: String, required: true }, drafts: { type: Object, default: () => ({}) } })
const queue = ref(null), requests = ref(null), resources = ref(null), receipts = ref(null)
const errors = ref([]), busy = ref(false), loading = ref(false), message = ref('')
const drafts = toRef(props, 'drafts')
const controller = new AbortController()
let alive = true
const paths = ['/work-queue', '/requests', '/resources', '/receipts']
const states = [queue, requests, resources, receipts]
const labels = ['待办概况', '功能申请', '资料审核', '操作回执']
const actionLabels = { 'owner.announcement.create': '公告发布', 'owner.announcement.edit': '公告修改', 'owner.announcement.enable': '公告上架', 'owner.announcement.disable': '公告下架', 'admin.review_request': '功能审批', 'admin.resource_review': '资料审核', 'email.retry': '通知邮件重新排队', 'admin.review_inspiration': '励志投稿审核', 'admin.takedown_inspiration': '励志投稿下架', 'owner.member.ban': '学习账号封禁', 'owner.member.unban': '学习账号解封', 'owner.member.revoke_sessions': '学习会话撤销' }
async function load() {
  if (loading.value) return
  loading.value = true; errors.value = []
  const results = await Promise.allSettled(paths.map(path => ownerOperations(path, { token: props.token, signal: controller.signal })))
  if (!alive) return
  results.forEach((result, index) => {
    if (result.status === 'fulfilled') states[index].value = result.value
    else errors.value.push(labels[index] + '：' + result.reason.message)
  })
  loading.value = false
}
function draft(kind, id) {
  const key = kind + ':' + id
  return drafts.value[key] ||= { action: 'approve', note: '' }
}
async function review(kind, item) {
  if (busy.value || loading.value) return
  const input = draft(kind, item.id)
  busy.value = true; errors.value = []; message.value = ''
  try {
    const result = await ownerOperations('/' + kind + '/' + item.id + '/review', {
      token: props.token, signal: controller.signal,
      body: { action: input.action, note: input.note, ...(kind === 'resources' ? { expected_revision: item.revision } : {}) },
    })
    if (!alive) return
    message.value = (kind === 'resources' ? '资料审核' : '功能审批') + '已处理，回执：' + result.receipt_id
    delete drafts.value[kind + ':' + item.id]
    await load()
  } catch (e) { if (alive) errors.value = [e.message] }
  finally { if (alive) busy.value = false }
}
defineExpose({ refresh: load })
onMounted(load)
onBeforeUnmount(() => { alive = false; controller.abort() })
</script>

<template>
  <section class="owner-work-queue" aria-label="Owner 待办与处理">
    <h2>运营待办</h2>
    <button class="btn btn-outline" :disabled="loading || busy" @click="load">刷新待办</button>
    <p v-if="loading" role="status">正在读取待办…</p>
    <p v-for="error in errors" :key="error" role="alert">{{ error }}</p>
    <p v-if="message" role="status">{{ message }}</p>
    <ul v-if="queue" class="queue-counts"><li v-for="item in queue.queues" :key="item.key">{{ item.label }}：{{ item.count }}</li></ul>
    <p>本页可处理功能申请、资料与励志投稿审核、通知邮件异常；其余运营入口继续迁移，原数据保留。</p>
    <h3>待审批功能申请</h3>
    <p v-if="requests === null">功能申请尚未读取成功。</p>
    <p v-else-if="!requests.length">暂无待审批功能申请。</p>
    <form v-for="item in requests || []" :key="item.id" @submit.prevent="review('requests', item)">
      <h4>{{ item.feature_label }} · {{ item.user.nickname }}</h4><p>{{ item.reason }}</p>
      <label :for="'request-action-'+item.id">处理结果</label>
      <select :id="'request-action-'+item.id" v-model="draft('requests', item.id).action" :disabled="busy || loading"><option value="approve">通过</option><option value="reject">驳回</option></select>
      <label :for="'request-note-'+item.id">处理说明（驳回至少五个字）</label>
      <textarea :id="'request-note-'+item.id" v-model="draft('requests', item.id).note" maxlength="300" :disabled="busy || loading" />
      <button class="btn btn-primary" :disabled="busy || loading">提交功能审批</button>
    </form>
    <h3>待审核资料</h3>
    <p v-if="resources === null">资料审核队列尚未读取成功。</p>
    <p v-else-if="!resources.items.length">暂无待审核资料。</p>
    <form v-for="item in resources?.items || []" :key="item.id" @submit.prevent="review('resources', item)">
      <h4>{{ item.title }}</h4><p>{{ item.intro }}</p><p>资料地址：{{ item.url }}</p>
      <label :for="'resource-action-'+item.id">处理结果</label>
      <select :id="'resource-action-'+item.id" v-model="draft('resources', item.id).action" :disabled="busy || loading"><option value="approve">通过</option><option value="reject">驳回</option></select>
      <label :for="'resource-note-'+item.id">处理说明（驳回必填）</label>
      <textarea :id="'resource-note-'+item.id" v-model="draft('resources', item.id).note" maxlength="500" :disabled="busy || loading" />
      <button class="btn btn-primary" :disabled="busy || loading">提交资料审核</button>
    </form>
    <p v-if="resources?.next">本页仅展示前一批资料，处理后刷新可继续读取剩余待办。</p>
    <p v-if="requests?.length === 200">当前展示前 200 条申请，处理后刷新可继续。</p>
    <h3>最近操作回执</h3>
    <p v-if="receipts === null">操作回执尚未读取成功。</p>
    <p v-else-if="!receipts.items.length">暂无运营操作回执。</p>
    <ul v-else><li v-for="item in receipts.items" :key="item.id">{{ actionLabels[item.action] || '运营处理' }} · 回执 {{ item.id }}</li></ul>
  </section>
</template>

<style scoped>
.owner-work-queue{margin:24px 0;padding:20px 0;border-block:1px solid #ccc;overflow-wrap:anywhere}form{display:grid;gap:10px;padding:16px 0;border-top:1px solid #ddd}input,select,textarea{font:inherit;max-width:100%;min-width:0;box-sizing:border-box;padding:10px;border:1px solid #bbb;border-radius:8px}textarea{min-height:80px}h3{margin-top:24px}h4,p{margin:8px 0}[role=alert]{color:#a12030}[role=status]{color:#256044}ul{padding-left:20px}li{margin:8px 0}
</style>
