<script setup>
import { computed, onMounted, ref } from 'vue'
import { RefreshCw } from 'lucide-vue-next'
import { aiAdminApi } from '../../api/aiAdmin'
import AiFeedback from './AiFeedback.vue'
import { costs, errorMessage, money, number, useRequest } from './state'

const emit = defineEmits(['navigate'])
const summary = ref(null)
const models = ref(null)
const connections = ref(null)
const observations = ref(null)
const warnings = ref([])
const { busy, error, run } = useRequest()

async function load() {
  const requests = [
    ['网关概览', summary, aiAdminApi.overview()],
    ['模型配置', models, aiAdminApi.models().then(({ items }) => items)],
    ['渠道配置', connections, aiAdminApi.connections().then(({ items }) => items)],
    ['近期用量', observations, aiAdminApi.usage({ limit: 25 }).then(({ items }) => items)],
  ]
  const results = await Promise.allSettled(requests.map((entry) => entry[2]))
  warnings.value = []
  results.forEach((result, i) => {
    const [name, target] = requests[i]
    target.value = result.status === 'fulfilled' ? result.value : null
    if (result.status === 'rejected') warnings.value.push(`${name}：${errorMessage(result.reason)}`)
  })
}
onMounted(() => run(load))

const channelById = computed(() => new Map((connections.value ?? []).map((row) => [row.id, row])))
const available = computed(() => models.value && connections.value
  ? models.value.filter((model) => model.status === 'published'
    && model.capabilities.includes('text') && model.verified_capabilities.includes('text')
    && channelById.value.get(model.connection_id)?.enabled).length
  : null)
const alerts = computed(() => (models.value ?? []).filter((model) => model.status === 'published' && (
  (!model.capabilities.includes('text') || !model.verified_capabilities.includes('text')) || (connections.value && !channelById.value.get(model.connection_id)?.enabled)
)))
const probeBudget = computed(() => summary.value?.probe_budget)
const rates = computed(() => {
  const rows = observations.value ?? []
  const completed = rows.filter(({ status }) => status !== 'dispatching')
  const latencies = rows.map(({ latency_ms }) => latency_ms).filter((value) => value != null)
  const measured = rows.filter(({ input_tokens, output_tokens }) => input_tokens != null && output_tokens != null)
  return {
    success: completed.length ? new Intl.NumberFormat('zh-CN', { style: 'percent', maximumFractionDigits: 1 })
      .format(completed.filter(({ status }) => status === 'succeeded').length / completed.length) : null,
    latency: latencies.length ? Math.round(latencies.reduce((sum, value) => sum + value, 0) / latencies.length) : null,
    latencyCount: latencies.length,
    tokens: measured.length ? measured.reduce((sum, { input_tokens, output_tokens }) => sum + input_tokens + output_tokens, 0) : null,
    tokenCount: measured.length,
    ...costs(rows),
  }
})
</script>

<template>
  <section aria-labelledby="ai-overview-title">
    <div class="ai-section-head">
      <h2 id="ai-overview-title">运行概览</h2>
      <button class="btn btn-outline btn-sm" :disabled="busy" @click="run(load)"><RefreshCw :size="16" /> 刷新</button>
    </div>
    <AiFeedback :busy="busy" :error="error" />
    <ul v-if="warnings.length" class="ai-error ai-list" role="alert">
      <li v-for="warning in warnings" :key="warning">{{ warning }}</li>
    </ul>
    <dl class="ai-metrics">
      <div><dt>网关管理 API</dt><dd>{{ summary ? '可访问' : busy ? '检查中' : '不可用' }}</dd><small>依据概览接口响应</small></div>
      <div><dt>可用配置</dt><dd>{{ number(available) }}</dd><small>已发布、文本验证通过、渠道启用</small></div>
      <div><dt>渠道 / 模型总数</dt><dd>{{ summary ? number(summary.connections) + ' / ' + number(summary.models) : '未提供' }}</dd></div>
      <div><dt>计量与结算</dt><dd>{{ summary ? summary.billing_ready ? '已就绪' : '尚未开放' : '未提供' }}</dd></div>
    </dl>

    <div class="ai-section-head ai-subsection"><h3>管理员探测预算（UTC 当日）</h3></div>
    <dl v-if="probeBudget" class="ai-metrics">
      <div><dt>预算状态</dt><dd>{{ !probeBudget.enabled ? '未启用' : probeBudget.estimate_exceeded ? '已暂停' : '已启用' }}</dd></div>
      <div><dt>探测次数 / 日上限</dt><dd>{{ number(probeBudget.attempts) }} / {{ number(probeBudget.daily_limit) }}</dd></div>
      <div><dt>预留金额 / 日预算</dt><dd>{{ money(probeBudget.reserved_minor, probeBudget.currency) }}</dd><small>日预算 {{ money(probeBudget.daily_budget_minor, probeBudget.currency) }}</small></div>
      <div><dt>最大并发</dt><dd>{{ number(probeBudget.max_concurrency) }}</dd></div>
    </dl>
    <p v-else class="ai-note">探测预算暂未获取。</p>
    <p v-if="probeBudget?.estimate_exceeded" class="ai-error" role="status">今日探测估算超过已预留额度，后续探测已暂停。</p>

    <div class="ai-section-head ai-subsection">
      <h3>近期调用</h3>
      <button class="ai-link" @click="emit('navigate', 'usage')">查看用量与日志</button>
    </div>
    <p class="ai-note">统计范围为用量接口返回的最近 {{ observations?.length ?? '—' }} 条观测，最多 25 条。</p>
    <dl class="ai-metrics">
      <div><dt>请求成功率</dt><dd>{{ rates.success ?? '未提供' }}</dd><small>按已结束的观测统计</small></div>
      <div><dt>平均响应延迟</dt><dd>{{ rates.latency == null ? '未提供' : number(rates.latency) + ' ms' }}</dd><small v-if="observations?.length">{{ rates.latencyCount }} 条有延迟</small></div>
      <div><dt>供应商用量 · Token</dt><dd>{{ number(rates.tokens) }}</dd><small v-if="observations?.length">{{ rates.tokenCount }} 条有完整用量</small></div>
      <div>
        <dt>已核供应商成本</dt>
        <dd v-if="!rates.known.size">{{ rates.pending ? '待核' : '未提供' }}</dd>
        <dd v-for="[currency, amount] in rates.known" :key="currency">{{ currency }} {{ number(amount) }} <small>最小货币单位</small></dd>
        <small v-if="rates.pending">{{ rates.pending }} 条成本待核</small>
      </div>
    </dl>

    <div class="ai-section-head ai-subsection"><h3>模型异常与待处理事项</h3></div>
    <ul class="ai-list ai-work">
      <li v-for="model in alerts" :key="model.id">
        <span><strong>{{ model.name }}</strong> · {{ (!model.capabilities.includes('text') || !model.verified_capabilities.includes('text')) ? '文本能力未验证' : '所属渠道不可用' }}</span>
        <button class="ai-link" @click="emit('navigate', 'models', model.connection_id)">查看模型</button>
      </li>
      <li v-if="summary && !summary.billing_ready">平台聊天计量与结算待开放。</li>
      <li v-if="rates.pending">
        <span>最近观测有 {{ rates.pending }} 条成本待核。</span>
        <button class="ai-link" @click="emit('navigate', 'usage')">查看用量</button>
      </li>
    </ul>
    <p v-if="models && connections && !alerts.length" class="ai-note">已发布模型未发现渠道或文本验证配置异常。</p>
    <p v-if="!models || !connections" class="ai-note">模型配置异常暂无法核查。</p>
  </section>
</template>
