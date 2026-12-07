<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { Plus, RefreshCw, Settings2 } from 'lucide-vue-next'
import { aiAdminApi } from '../../api/aiAdmin'
import AiDialog from './AiDialog.vue'
import AiFeedback from './AiFeedback.vue'
import AiPager from './AiPager.vue'
import { capabilityLabels, labelFor, matches, modelStatuses, number, observationStatuses, useLocalPage, useRequest } from './state'

const props = defineProps({ connectionId: String })
const items = ref(null)
const connections = ref([])
const routing = ref(null)
const query = ref('')
const connection = ref(props.connectionId || '')
const status = ref('')
const dialog = ref('')
const form = ref(null)
const target = ref(null)
const observation = ref(null)
const { busy, error, success, clear, run } = useRequest()
const connectionMap = computed(() => new Map(connections.value.map((item) => [item.id, item])))
const filtered = computed(() => (items.value ?? []).filter((item) =>
  (!status.value || item.status === status.value)
  && (!connection.value || item.connection_id === connection.value)
  && matches(query.value, [item.name, item.provider_model_id, connectionMap.value.get(item.connection_id)?.name, ...item.capabilities]),
))
const { currentPage, totalPages, rows, move, reset } = useLocalPage(filtered)
watch([query, status, connection], reset)
watch(() => props.connectionId, (id) => { connection.value = id || '' })
const isTextVerified = (item) => item.capabilities.includes('text') && item.verified_capabilities.includes('text')
const requiresConfirmation = computed(() => dialog.value === 'grant' && !form.value.allowed
  || dialog.value === 'edit' && target.value.access !== form.value.access)
const confirmed = ref(false)
watch(() => [form.value?.access, form.value?.allowed, form.value?.userId], () => { confirmed.value = false })
const routeCandidates = computed(() => (items.value ?? []).filter((item) =>
  item.status === 'published' && isTextVerified(item) && connectionMap.value.get(item.connection_id)?.enabled,
))

async function load() {
  const results = await Promise.allSettled([aiAdminApi.models(), aiAdminApi.connections(), aiAdminApi.overview()])
  if (results[0].status === 'fulfilled') items.value = results[0].value.items
  if (results[1].status === 'fulfilled') connections.value = results[1].value.items
  if (results[2].status === 'fulfilled') routing.value = results[2].value.routing
  const failure = results.find((result) => result.status === 'rejected')
  if (failure) throw failure.reason
}
onMounted(() => run(load))

function replace(item) {
  const current = items.value ?? []
  items.value = current.some(({ id }) => id === item.id)
    ? current.map((row) => row.id === item.id ? item : row)
    : [item, ...current]
}

function open(mode, item = null) {
  clear()
  confirmed.value = false
  observation.value = null
  target.value = item
  dialog.value = mode
  if (mode === 'routing') {
    form.value = {
      default_model_id: routing.value.default_model_id ?? '',
      fallback_model_id: routing.value.fallback_model_id ?? '',
    }
    return
  }
  form.value = {
    name: item?.name ?? '',
    provider_model_id: item?.provider_model_id ?? '',
    connection_id: item?.connection_id ?? connection.value,
    capabilities: [...(item?.capabilities ?? ['text'])],
    access: item?.access ?? 'restricted',
    userId: '',
    allowed: true,
    capability: item?.capabilities.includes('text') ? 'text' : item?.capabilities[0] ?? '',
  }
}

function close() {
  dialog.value = ''
  form.value = null
  target.value = null
  observation.value = null
  error.value = ''
}

async function save() {
  if (requiresConfirmation.value && !confirmed.value) return
  const input = form.value
  const mode = dialog.value
  const item = target.value
  if (mode === 'routing') {
    const body = { default_model_id: input.default_model_id || null, fallback_model_id: input.fallback_model_id || null }
    await run(async () => {
      routing.value = await aiAdminApi.updateRouting(body)
      close()
    }, { message: '模型路由已保存。' })
    return
  }
  if (mode === 'grant') {
    await run(async () => {
      await aiAdminApi.grant(item.id, input.userId.trim(), input.allowed)
      close()
    }, { message: input.allowed ? '用户授权已保存。' : '用户授权已撤销。' })
    return
  }
  if (mode === 'probe') {
    await run(async () => {
      observation.value = null
      observation.value = await aiAdminApi.probe(item.id, input.capability)
      const result = await aiAdminApi.models()
      items.value = result.items
      target.value = result.items.find(({ id }) => id === item.id) ?? item
    })
    return
  }

  const name = input.name.trim()
  const providerModelId = input.provider_model_id.trim()
  if (!name || (mode === 'create' && !providerModelId)) {
    error.value = '请填写模型名称和供应商模型 ID。'
    return
  }
  const body = { name, capabilities: input.capabilities }
  await run(async () => {
    if (mode === 'create') {
      replace(await aiAdminApi.createModel({ ...body, connection_id: input.connection_id, provider_model_id: providerModelId }))
    } else {
      replace(await aiAdminApi.updateModel(item.id, { ...body, access: input.access }))
    }
    close()
  }, { message: '模型已保存。' })
}

async function transition(item, nextStatus) {
  const action = { published: '发布', unlisted: '下架', disabled: '停用' }[nextStatus]
  await run(async () => {
    replace(await aiAdminApi.updateModel(item.id, { status: nextStatus }))
  }, {
    confirm: `确认${action}「${item.name}」？此操作会改变用户目录中的可用性。`,
    danger: nextStatus !== 'published',
    message: `模型已${action}。`,
  })
}
</script>

<template>
  <section aria-labelledby="ai-models-title">
    <div class="ai-section-head">
      <h2 id="ai-models-title">模型与发布</h2>
      <div class="ai-actions">
        <button class="btn btn-outline btn-sm" :disabled="busy" @click="run(load)"><RefreshCw :size="16" /> 刷新</button>
        <button class="btn btn-outline btn-sm" :disabled="busy || !routing" @click="open('routing')"><Settings2 :size="16" /> 默认与备用</button>
        <button class="btn btn-primary btn-sm" :disabled="busy || !connections.length" @click="open('create')"><Plus :size="16" /> 手动添加</button>
      </div>
    </div>
    <AiFeedback :busy="busy" :error="dialog ? '' : error" :success="success" />
    <div v-if="routing" class="ai-notice">
      <span>默认模型 <strong>{{ items?.find(({ id }) => id === routing.default_model_id)?.name ?? (routing.default_model_id || '未设置') }}</strong></span>
      <span>备用模型 <strong>{{ items?.find(({ id }) => id === routing.fallback_model_id)?.name ?? (routing.fallback_model_id || '未设置') }}</strong></span>
    </div>
    <p class="ai-note">发布前须通过文本能力探测。访问范围支持全体用户或按用户授权，会员等级权限尚未开放。</p>
    <template v-if="items">
      <div class="ai-filters">
        <label>搜索模型<input v-model="query" type="search" placeholder="名称、模型 ID 或能力" /></label>
        <label>渠道<select v-model="connection">
          <option value="">全部渠道</option>
          <option v-if="connection && !connectionMap.has(connection)" :value="connection">{{ connection }}</option>
          <option v-for="item in connections" :key="item.id" :value="item.id">{{ item.name }}</option>
        </select></label>
        <label>发布状态<select v-model="status">
          <option value="">全部状态</option><option v-for="(label, value) in modelStatuses" :key="value" :value="value">{{ label }}</option>
        </select></label>
      </div>
      <div v-if="rows.length" class="ai-table-wrap" tabindex="0" aria-label="模型表格，可横向滚动">
        <table class="ai-table">
          <thead><tr><th scope="col">模型</th><th scope="col">渠道</th><th scope="col">能力</th><th scope="col">状态 / 权限</th><th scope="col">操作</th></tr></thead>
          <tbody>
            <tr v-for="item in rows" :key="item.id">
              <td><strong>{{ item.name }}</strong><small class="ai-break">{{ item.provider_model_id }}</small></td>
              <td class="ai-break">{{ connectionMap.get(item.connection_id)?.name ?? item.connection_id }}</td>
              <td>
                <div class="ai-chips">
                  <span v-for="capability in item.capabilities" :key="capability" class="ai-chip" :data-active="item.verified_capabilities.includes(capability)">
                    {{ labelFor(capabilityLabels, capability) }} · {{ item.verified_capabilities.includes(capability) ? '已验证' : '待验证' }}
                  </span>
                  <small v-if="!item.capabilities.length">未配置能力</small>
                </div>
                <small v-if="item.status !== 'published' && !isTextVerified(item)">缺少已验证的文本能力</small>
              </td>
              <td><span class="ai-chip" :data-active="item.status === 'published'">{{ labelFor(modelStatuses, item.status) }}</span><small>{{ item.access === 'all' ? '全体用户' : '按用户授权' }}</small></td>
              <td><div class="ai-actions">
                <button class="ai-link" :disabled="busy" @click="open('edit', item)">编辑</button>
                <button class="ai-link" :disabled="busy || !item.capabilities.length" @click="open('probe', item)">探测</button>
                <button class="ai-link" :disabled="busy || item.access !== 'restricted'" @click="open('grant', item)">用户授权</button>
                <button v-if="item.status !== 'published'" class="ai-link" :disabled="busy || !isTextVerified(item)" @click="transition(item, 'published')">发布</button>
                <button v-if="item.status === 'published'" class="ai-link" :disabled="busy" @click="transition(item, 'unlisted')">下架</button>
                <button v-if="item.status !== 'disabled'" class="ai-link" :disabled="busy" @click="transition(item, 'disabled')">停用</button>
              </div></td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="ai-empty">{{ items.length ? '没有符合条件的模型。' : '尚无模型。请先发现目录或手动添加。' }}</p>
      <AiPager v-if="totalPages > 1" :page="currentPage" :pages="totalPages" :previous="currentPage > 1" :next="currentPage < totalPages" @move="move" />
    </template>

    <AiDialog v-if="dialog" :title="{ create: '手动添加模型', edit: '编辑模型', probe: '模型探测', grant: '用户授权', routing: '默认与备用模型' }[dialog]" :busy="busy" :error="error" @dismiss="close">
      <form class="ai-form" @submit.prevent="save">
        <template v-if="dialog === 'routing'">
          <label v-for="[key, label] in [['default_model_id', '默认模型'], ['fallback_model_id', '备用模型']]" :key="key">
            {{ label }}
            <select v-model="form[key]">
              <option value="">未设置</option>
              <option v-if="form[key] && !routeCandidates.some(({ id }) => id === form[key])" :value="form[key]">
                当前模型不可用 · {{ items?.find(({ id }) => id === form[key])?.name ?? form[key] }}
              </option>
              <option v-for="candidate in routeCandidates" :key="candidate.id" :value="candidate.id">{{ candidate.name }}</option>
            </select>
          </label>
          <p class="ai-note">可选模型须已发布、通过文本探测且所属渠道已启用。</p>
        </template>
        <template v-else-if="dialog === 'grant'">
          <p class="ai-note">{{ target.name }}</p>
          <label>用户 ID<input v-model.trim="form.userId" required /></label>
          <label>授权操作<select v-model="form.allowed"><option :value="true">允许使用</option><option :value="false">撤销授权</option></select></label>
        </template>
        <template v-else-if="dialog === 'probe'">
          <p class="ai-note">将使用固定合成输入实际调用「{{ target.name }}」，供应商可能产生费用。</p>
          <label>探测能力<select v-model="form.capability" required>
            <option v-for="capability in target.capabilities" :key="capability" :value="capability">{{ labelFor(capabilityLabels, capability) }}</option>
          </select></label>
          <div v-if="observation" class="ai-notice" role="status">
            <span>探测结果 <strong>{{ labelFor(observationStatuses, observation.status) }}</strong></span>
            <span>延迟 {{ observation.latency_ms == null ? '未提供' : number(observation.latency_ms) + ' ms' }}</span>
            <span v-if="observation.provider_request_id" class="ai-break">供应商请求 ID {{ observation.provider_request_id }}</span>
          </div>
        </template>
        <template v-else>
          <label>模型名称<input v-model="form.name" required /></label>
          <template v-if="dialog === 'create'">
            <label>所属渠道<select v-model="form.connection_id" required>
              <option value="">请选择渠道</option>
              <option v-for="item in connections" :key="item.id" :value="item.id">{{ item.name }}</option>
            </select></label>
            <label>供应商模型 ID<input v-model="form.provider_model_id" required /></label>
          </template>
          <fieldset class="ai-fieldset">
            <legend>声明能力</legend>
            <label v-for="(label, value) in capabilityLabels" :key="value" class="ai-checkbox">
              <input v-model="form.capabilities" type="checkbox" :value="value" /> {{ label }}
            </label>
          </fieldset>
          <label v-if="dialog === 'edit'">访问范围<select v-model="form.access"><option value="restricted">按用户授权</option><option value="all">全体用户</option></select></label>
        </template>
        <label v-if="requiresConfirmation" class="ai-checkbox">
          <input v-model="confirmed" type="checkbox" required /> 确认变更模型访问权限
        </label>
        <div class="ai-actions ai-dialog-actions">
          <button type="button" class="btn btn-outline btn-sm" :disabled="busy" @click="close">{{ observation ? '关闭' : '取消' }}</button>
          <button class="btn btn-primary btn-sm" :disabled="busy">{{ busy ? '正在处理…' : dialog === 'probe' ? '开始探测' : '保存' }}</button>
        </div>
      </form>
    </AiDialog>
  </section>
</template>
