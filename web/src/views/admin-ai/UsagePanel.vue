<script setup>
import { computed, onMounted, ref } from 'vue'
import { RefreshCw } from 'lucide-vue-next'
import { aiAdminApi } from '../../api/aiAdmin'
import AiDialog from './AiDialog.vue'
import AiFeedback from './AiFeedback.vue'
import AiPager from './AiPager.vue'
import AuditPanel from './AuditPanel.vue'
import { capabilityLabels, costs, labelFor, matches, money, number, observationStatuses, probeFailure, useRequest } from './state'

const view = ref('usage')
const page = ref(1)
const cursors = ref([undefined])
const payload = ref(null)
const models = ref([])
const modelId = ref('')
const search = ref('')
const status = ref('')
const pendingOnly = ref(false)
const detail = ref(null)
const failure = computed(() => detail.value ? probeFailure(detail.value) : '')
const usageDetailFields = [
  ['cached_input_tokens', '缓存输入 Token'],
  ['cache_read_input_tokens', '读取缓存 Token'],
  ['cache_creation_input_tokens', '创建缓存 Token'],
  ['reasoning_tokens', '推理 Token'],
]
const detailCounts = computed(() => usageDetailFields
  .map(([key, label]) => ({ key, label, value: detail.value?.usage_details?.[key] }))
  .filter(({ value }) => Number.isInteger(value) && value >= 0))
const { busy, error, run } = useRequest()
const { error: modelError, run: runModels } = useRequest()
const modelNames = computed(() => new Map(models.value.map(({ id, name }) => [id, name])))
const modelName = (id) => modelNames.value.get(id) ?? id
const statuses = computed(() => [...new Set((payload.value?.items ?? []).map(({ status }) => status).filter(Boolean))])
const rows = computed(() => (payload.value?.items ?? []).filter((item) =>
  (!status.value || status.value === item.status)
  && (!pendingOnly.value || item.cost_minor == null || !item.currency)
  && matches(search.value, [item.id, item.provider_request_id, item.model_id, modelName(item.model_id)]),
))
const grouped = computed(() => {
  const groups = new Map()
  for (const row of rows.value) {
    const group = groups.get(row.model_id) ?? []
    group.push(row)
    groups.set(row.model_id, group)
  }
  return [...groups].map(([id, records]) => ({
    id, count: records.length, input: total(records, 'input_tokens'), output: total(records, 'output_tokens'), ...costs(records),
  }))
})

function total(records, key) {
  const known = records.map((item) => item[key]).filter((value) => value != null)
  return {
    amount: known.length ? known.reduce((sum, value) => sum + value, 0) : null,
    missing: records.length - known.length,
  }
}

async function load(destination = 1) {
  const kind = view.value
  await run(async () => {
    const result = await aiAdminApi[kind]({
      model_id: modelId.value || undefined,
      limit: 25,
      before_id: cursors.value[destination - 1],
    })
    payload.value = result
    page.value = destination
    cursors.value = cursors.value.slice(0, destination)
    if (result.next_before_id != null) cursors.value.push(result.next_before_id)
  })
}

function changeSource(next) {
  view.value = next
  cursors.value = [undefined]
  page.value = 1
  payload.value = null
  status.value = ''
  if (next !== 'audit') load()
}

onMounted(() => {
  load()
  runModels(async () => { models.value = (await aiAdminApi.models()).items })
})
</script>

<template>
  <section aria-labelledby="ai-usage-title">
    <div class="ai-section-head">
      <h2 id="ai-usage-title">用量与日志</h2>
      <button v-if="view !== 'audit'" class="btn btn-outline btn-sm" :disabled="busy" @click="load(page)"><RefreshCw :size="16" /> 刷新</button>
    </div>
    <div class="ai-actions ai-source">
      <button class="btn btn-sm" :class="view === 'usage' ? 'btn-primary' : 'btn-outline'" :aria-pressed="view === 'usage'" :disabled="busy" @click="changeSource('usage')">用量记录</button>
      <button class="btn btn-sm" :class="view === 'logs' ? 'btn-primary' : 'btn-outline'" :aria-pressed="view === 'logs'" :disabled="busy" @click="changeSource('logs')">请求日志</button>
      <button class="btn btn-sm" :class="view === 'audit' ? 'btn-primary' : 'btn-outline'" :aria-pressed="view === 'audit'" :disabled="busy" @click="changeSource('audit')">配置审计</button>
    </div>
    <AuditPanel v-if="view === 'audit'" />
    <template v-else>
      <AiFeedback :busy="busy" :error="error" />
      <p v-if="modelError" class="ai-note">模型目录加载失败，记录仍显示原始模型 ID。</p>
      <p class="ai-note">当前观测接口未提供用户标识、内部追踪 ID 或错误正文。请求详情显示已提供的供应商请求 ID 和脱敏故障归因。</p>
      <div class="ai-filters">
        <label>模型<select v-model="modelId" :disabled="busy" @change="changeSource(view)">
          <option value="">全部模型</option><option v-for="item in models" :key="item.id" :value="item.id">{{ item.name }}</option>
        </select></label>
        <label>搜索当前页<input v-model="search" type="search" placeholder="观测 ID、供应商请求 ID 或模型" /></label>
        <label>当前页状态<select v-model="status">
          <option value="">全部状态</option>
          <option v-if="status && !statuses.includes(status)" :value="status">{{ labelFor(observationStatuses, status) }}</option>
          <option v-for="value in statuses" :key="value" :value="value">{{ labelFor(observationStatuses, value) }}</option>
        </select></label>
        <label class="ai-checkbox"><input v-model="pendingOnly" type="checkbox" /> 仅成本待核</label>
      </div>
      <template v-if="payload">
        <div v-if="rows.length" class="ai-table-wrap" tabindex="0" aria-label="请求记录表格，可横向滚动">
          <table class="ai-table">
            <thead><tr><th scope="col">发生时间（UTC）</th><th scope="col">模型 / 能力</th><th scope="col">结果</th><th scope="col">输入 / 输出 Token</th><th scope="col">供应商成本</th><th scope="col">延迟</th><th scope="col">操作</th></tr></thead>
            <tbody>
              <tr v-for="item in rows" :key="item.id">
                <td><time :datetime="item.created_at">{{ item.created_at }}</time></td>
                <td class="ai-break">{{ modelName(item.model_id) }}<small>{{ labelFor(capabilityLabels, item.capability) }}</small></td>
                <td><span class="ai-chip" :data-active="item.status === 'succeeded'">{{ labelFor(observationStatuses, item.status) }}</span></td>
                <td>{{ number(item.input_tokens) }} / {{ number(item.output_tokens) }}</td>
                <td>
                  {{ money(item.cost_minor, item.currency, '待核') }}
                  <small v-if="item.estimated_cost_minor != null">估算 {{ money(item.estimated_cost_minor, item.currency) }}</small>
                </td>
                <td>{{ item.latency_ms == null ? '未提供' : number(item.latency_ms) + ' ms' }}</td>
                <td><button class="ai-link" @click="detail = item">详情</button></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="ai-empty">{{ payload.items.length ? '当前页没有符合条件的记录。' : '尚无请求记录。' }}</p>
        <AiPager :page="page" :previous="page > 1" :next="payload.next_before_id != null" :busy="busy" @move="(step) => load(page + step)" />
        <details v-if="view === 'usage' && grouped.length" class="ai-aggregate">
          <summary>按模型汇总当前筛选结果（{{ rows.length }} 条）</summary>
          <div class="ai-table-wrap" tabindex="0" aria-label="模型用量汇总表格，可横向滚动">
            <table class="ai-table">
              <thead><tr><th scope="col">模型</th><th scope="col">调用次数</th><th scope="col">输入 Token</th><th scope="col">输出 Token</th><th scope="col">供应商成本</th></tr></thead>
              <tbody>
                <tr v-for="group in grouped" :key="group.id">
                  <td class="ai-break">{{ modelName(group.id) }}</td><td>{{ group.count }}</td>
                  <td>{{ number(group.input.amount) }}<small v-if="group.input.missing">{{ group.input.missing }} 条未知</small></td>
                  <td>{{ number(group.output.amount) }}<small v-if="group.output.missing">{{ group.output.missing }} 条未知</small></td>
                  <td>
                    <span v-for="[currency, amount] in group.known" :key="currency" class="ai-cost">{{ currency }} {{ number(amount) }}（最小货币单位）</span>
                    <small v-if="group.pending">{{ group.pending }} 条待核</small>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </details>
      </template>
      <AiDialog v-if="detail" title="请求详情" @dismiss="detail = null">
        <dl class="ai-details">
          <dt>观测 ID</dt><dd>{{ detail.id }}</dd>
          <dt>模型 ID</dt><dd>{{ detail.model_id }}</dd>
          <dt>供应商请求 ID</dt><dd>{{ detail.provider_request_id ?? '未提供' }}</dd>
          <dt>请求状态</dt><dd>{{ labelFor(observationStatuses, detail.status) }}</dd>
          <template v-if="failure"><dt>故障原因</dt><dd>{{ failure }}</dd></template>
          <dt>供应商成本</dt><dd>{{ money(detail.cost_minor, detail.currency, '待核') }}</dd>
          <dt>估算成本</dt><dd>{{ money(detail.estimated_cost_minor, detail.currency) }}</dd>
          <dt>预算预留</dt><dd>{{ money(detail.reserved_cost_minor, detail.reserved_currency) }}</dd>
          <dt>用量质量</dt><dd>{{ detail.usage_quality ?? '未提供' }}</dd>
          <template v-for="{ key, label, value } in detailCounts" :key="key">
            <dt>{{ label }}</dt><dd>{{ number(value) }}</dd>
          </template>
          <dt>发生时间（UTC）</dt><dd>{{ detail.created_at }}</dd>
        </dl>
        <p v-if="detailCounts.length" class="ai-note">缓存和推理计数是输入、输出用量的细分。</p>
      </AiDialog>
    </template>
  </section>
</template>
