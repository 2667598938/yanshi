<script setup>
import { computed, onMounted, ref } from 'vue'
import { RefreshCw } from 'lucide-vue-next'
import { aiAdminApi } from '../../features/ai/api/aiAdmin'
import AiFeedback from './AiFeedback.vue'
import AiObservationDialog from './AiObservationDialog.vue'
import {
  capabilityLabels,
  costs,
  errorMessage,
  labelFor,
  money,
  number,
  observationStatuses,
  probeFailure,
  useRequest,
} from './state'

const emit = defineEmits(['navigate'])
const summary = ref(null)
const models = ref(null)
const connections = ref(null)
const observations = ref(null)
const warnings = ref([])
const detail = ref(null)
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
const available = computed(() =>
  models.value && connections.value
    ? models.value.filter(
        (model) =>
          model.status === 'published' &&
          model.capabilities.includes('text') &&
          model.verified_capabilities.includes('text') &&
          channelById.value.get(model.connection_id)?.enabled,
      ).length
    : null,
)
const alerts = computed(() =>
  (models.value ?? []).filter(
    (model) =>
      model.status === 'published' &&
      (!model.capabilities.includes('text') ||
        !model.verified_capabilities.includes('text') ||
        (connections.value && !channelById.value.get(model.connection_id)?.enabled)),
  ),
)
const modelNameById = computed(
  () => new Map((models.value ?? []).map(({ id, name }) => [id, name])),
)
const abnormalStatuses = new Set(['failed', 'truncated', 'unknown'])
const probeIncidents = computed(() => {
  const seen = new Set()
  const incidents = []
  // The usage cursor orders attempts by descending ID, with the most recent first.
  for (const entry of observations.value ?? []) {
    if (entry.status === 'dispatching') continue
    const key = JSON.stringify([entry.model_id, entry.capability])
    if (seen.has(key)) continue
    seen.add(key)
    if (abnormalStatuses.has(entry.status)) incidents.push(entry)
  }
  return incidents
})

const probeBudget = computed(() => summary.value?.probe_budget)
const walletConfiguration = computed(() => summary.value?.wallet_configuration)
const walletGapLabels = {
  fixed_credit_fallback: '未发布用户价目，沿用固定费率',
  supplier_rates_missing: '供应商费率待核，无法按费率估算',
  supplier_budget_not_configured: '未配置供应商支出上限',
  supplier_budget_incomplete_or_paused: '供应商三级预算缺失、币种不一致或已暂停',
}
const probeMetrics = computed(() => summary.value?.probe_metrics)
const probeSuccessLabel = computed(() => {
  const rate = probeMetrics.value?.success_rate
  return rate == null
    ? null
    : new Intl.NumberFormat('zh-CN', { style: 'percent', maximumFractionDigits: 1 }).format(rate)
})
const probeStatusEntries = computed(() => {
  const map = probeMetrics.value?.by_status
  return map ? Object.entries(map).filter(([, count]) => count > 0) : []
})
const rates = computed(() => {
  const rows = observations.value ?? []
  const completed = rows.filter(({ status }) => status !== 'dispatching')
  const latencies = rows.map(({ latency_ms }) => latency_ms).filter((value) => value != null)
  const measured = rows.filter(
    ({ input_tokens, output_tokens }) => input_tokens != null && output_tokens != null,
  )
  return {
    success: completed.length
      ? new Intl.NumberFormat('zh-CN', { style: 'percent', maximumFractionDigits: 1 }).format(
          completed.filter(({ status }) => status === 'succeeded').length / completed.length,
        )
      : null,
    latency: latencies.length
      ? Math.round(latencies.reduce((sum, value) => sum + value, 0) / latencies.length)
      : null,
    latencyCount: latencies.length,
    tokens: measured.length
      ? measured.reduce(
          (sum, { input_tokens, output_tokens }) => sum + input_tokens + output_tokens,
          0,
        )
      : null,
    tokenCount: measured.length,
    ...costs(rows),
  }
})
</script>

<template>
  <section aria-labelledby="ai-overview-title">
    <div class="ai-section-head">
      <h2 id="ai-overview-title">运行概览</h2>
      <button class="btn btn-outline btn-sm" :disabled="busy" @click="run(load)">
        <RefreshCw :size="16" /> 刷新
      </button>
    </div>
    <AiFeedback :busy="busy" :error="error" />
    <ul v-if="warnings.length" class="ai-error ai-list" role="alert">
      <li v-for="warning in warnings" :key="warning">{{ warning }}</li>
    </ul>
    <dl class="ai-metrics">
      <div>
        <dt>网关管理 API</dt>
        <dd>{{ summary ? '可访问' : busy ? '检查中' : '不可用' }}</dd>
        <small>依据概览接口响应</small>
      </div>
      <div>
        <dt>可用配置</dt>
        <dd>{{ number(available) }}</dd>
        <small>已发布、文本验证通过、渠道启用</small>
      </div>
      <div>
        <dt>渠道 / 模型总数</dt>
        <dd>
          {{ summary ? number(summary.connections) + ' / ' + number(summary.models) : '未提供' }}
        </dd>
      </div>
      <div>
        <dt>计量与结算</dt>
        <dd>{{ summary ? (summary.billing_ready ? '已就绪' : '尚未开放') : '未提供' }}</dd>
      </div>
    </dl>

    <section v-if="walletConfiguration" aria-label="钱包配置检查" class="ai-glass-card">
      <div class="ai-section-head">
        <h3>钱包配置检查</h3>
        <button class="btn btn-outline btn-sm" @click="emit('navigate', 'models')">
          核对模型价目
        </button>
      </div>
      <p>
        {{ walletConfiguration.wallet_enabled ? '钱包已开启' : '钱包未开启' }} ·
        {{ walletConfiguration.billing_mode === 'free' ? '免费模式' : '额度扣减模式' }}
      </p>
      <p>
        {{
          walletConfiguration.supplier_limits_configured
            ? '已配置供应商预算，请逐模型核对完整性'
            : '额度扣减模式尚无供应商支出上限'
        }}
      </p>
      <ul v-if="walletConfiguration.models_with_gaps?.length" class="ai-list">
        <li v-for="model in walletConfiguration.models_with_gaps" :key="model.model_id">
          {{ model.name }}：{{
            model.issues.map((issue) => walletGapLabels[issue] ?? issue).join('；')
          }}
        </li>
      </ul>
    </section>

    <div class="ai-section-head ai-subsection"><h3>管理员探测预算（UTC 当日）</h3></div>
    <dl v-if="probeBudget" class="ai-metrics">
      <div>
        <dt>预算状态</dt>
        <dd>
          {{
            !probeBudget.enabled
              ? '未启用'
              : probeBudget.estimate_exceeded || probeBudget.statement_exceeded
                ? '已暂停'
                : '已启用'
          }}
        </dd>
      </div>
      <div>
        <dt>探测次数 / 日上限</dt>
        <dd>{{ number(probeBudget.attempts) }} / {{ number(probeBudget.daily_limit) }}</dd>
      </div>
      <div>
        <dt>预留金额 / 日预算</dt>
        <dd>{{ money(probeBudget.reserved_minor, probeBudget.currency) }}</dd>
        <small>日预算 {{ money(probeBudget.daily_budget_minor, probeBudget.currency) }}</small>
      </div>
      <div>
        <dt>最大并发</dt>
        <dd>{{ number(probeBudget.max_concurrency) }}</dd>
      </div>
    </dl>
    <p v-else class="ai-note">探测预算暂未获取。</p>
    <p v-if="probeBudget?.statement_exceeded" class="ai-error" role="status">
      今日已匹配账单超过探测预留，后续探测已暂停。
    </p>
    <p v-if="probeBudget?.estimate_exceeded" class="ai-error" role="status">
      今日探测估算超过已预留额度，后续探测已暂停。
    </p>

    <div v-if="probeMetrics" class="ai-subsection">
      <div class="ai-section-head"><h3>管理员探测运行统计（UTC 当日）</h3></div>
      <dl class="ai-metrics">
        <div>
          <dt>今日探测总数 / 终态</dt>
          <dd>
            {{ number(probeMetrics.requests) }} / {{ number(probeMetrics.terminal_requests) }}
          </dd>
          <small v-if="probeStatusEntries.length" class="ai-chips" style="margin-top: 6px">
            <span
              v-for="[st, cnt] in probeStatusEntries"
              :key="st"
              class="ai-chip"
              :data-active="st === 'succeeded'"
              >{{ labelFor(observationStatuses, st) }} {{ number(cnt) }}</span
            >
          </small>
        </div>
        <div>
          <dt>探测成功率</dt>
          <dd>{{ probeSuccessLabel ?? '待定' }}</dd>
          <div v-if="probeMetrics.success_rate != null" class="ai-quota-meter">
            <span
              class="ai-quota-fill"
              :style="{ width: Math.round(probeMetrics.success_rate * 100) + '%' }"
            ></span>
          </div>
        </div>
        <div>
          <dt>平均实测延迟</dt>
          <dd>
            {{
              probeMetrics.average_latency_ms == null
                ? '未提供'
                : number(probeMetrics.average_latency_ms) + ' ms'
            }}
          </dd>
          <small>{{ number(probeMetrics.latency_samples) }} 条实测样本</small>
        </div>
        <div>
          <dt>探测用量 / 实际成本</dt>
          <dd>
            {{ number((probeMetrics.input_tokens ?? 0) + (probeMetrics.output_tokens ?? 0)) }}
            <small>Token</small>
          </dd>
          <small v-for="c in probeMetrics.actual_costs || []" :key="c.currency"
            >{{ c.currency }} {{ number(c.amount_minor) }}（实际）</small
          >
          <small v-if="probeMetrics.cost_pending">{{ probeMetrics.cost_pending }} 条待核账</small>
        </div>
      </dl>
    </div>

    <div class="ai-section-head ai-subsection">
      <h3>近期调用</h3>
      <button class="ai-link" @click="emit('navigate', 'usage')">查看用量与日志</button>
    </div>
    <p class="ai-note ai-footnote">
      统计范围为用量接口返回的最近 {{ observations?.length ?? '—' }} 条观测，最多 25 条。
    </p>
    <dl class="ai-metrics">
      <div>
        <dt>请求成功率</dt>
        <dd>{{ rates.success ?? '未提供' }}</dd>
        <small>按已结束的观测统计</small>
      </div>
      <div>
        <dt>平均响应延迟</dt>
        <dd>{{ rates.latency == null ? '未提供' : number(rates.latency) + ' ms' }}</dd>
        <small v-if="observations?.length">{{ rates.latencyCount }} 条有延迟</small>
      </div>
      <div>
        <dt>供应商用量 · Token</dt>
        <dd>{{ number(rates.tokens) }}</dd>
        <small v-if="observations?.length">{{ rates.tokenCount }} 条有完整用量</small>
      </div>
      <div>
        <dt>已核供应商成本</dt>
        <dd v-if="!rates.known.size">{{ rates.pending ? '待核' : '未提供' }}</dd>
        <dd v-for="[currency, amount] in rates.known" :key="currency">
          {{ currency }} {{ number(amount) }} <small>最小货币单位</small>
        </dd>
        <small v-if="rates.pending">{{ rates.pending }} 条成本待核</small>
      </div>
    </dl>

    <div class="ai-section-head ai-subsection"><h3>模型异常与待处理事项</h3></div>
    <ul class="ai-list ai-work">
      <li v-for="model in alerts" :key="model.id">
        <span
          ><strong>{{ model.name }}</strong> ·
          {{
            !model.capabilities.includes('text') || !model.verified_capabilities.includes('text')
              ? '文本能力未验证'
              : '所属渠道不可用'
          }}</span
        >
        <button class="ai-link" @click="emit('navigate', 'models', model.connection_id)">
          查看模型
        </button>
      </li>
      <li v-if="summary && !summary.billing_ready">平台聊天计量与结算待开放。</li>
      <li v-if="rates.pending">
        <span>最近观测有 {{ rates.pending }} 条成本待核。</span>
        <button class="ai-link" @click="emit('navigate', 'usage')">查看用量</button>
      </li>
    </ul>
    <p v-if="models && connections && !alerts.length" class="ai-note">
      已发布模型未发现渠道或文本验证配置异常。
    </p>
    <p v-if="!models || !connections" class="ai-note">模型配置异常暂无法核查。</p>

    <div class="ai-section-head ai-subsection"><h3>近期探测异常</h3></div>
    <div
      v-if="probeIncidents.length"
      class="ai-table-wrap"
      tabindex="0"
      aria-label="近期探测异常表格，可横向滚动"
    >
      <table class="ai-table">
        <thead>
          <tr>
            <th scope="col">模型 / 能力</th>
            <th scope="col">结果</th>
            <th scope="col">发生时间（UTC）</th>
            <th scope="col">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="entry in probeIncidents" :key="entry.id">
            <td class="ai-break">
              <strong>{{ modelNameById.get(entry.model_id) ?? entry.model_id }}</strong>
              <small>{{ labelFor(capabilityLabels, entry.capability) }}</small>
            </td>
            <td>
              <span class="ai-chip">{{ labelFor(observationStatuses, entry.status) }}</span>
              <small v-if="probeFailure(entry)">{{ probeFailure(entry) }}</small>
            </td>
            <td>
              <time :datetime="entry.created_at">{{ entry.created_at }}</time>
            </td>
            <td><button class="ai-link" @click="detail = entry">请求详情</button></td>
          </tr>
        </tbody>
      </table>
    </div>
    <p v-else-if="observations" class="ai-empty">
      {{ observations.length ? '近期观测中未发现探测异常。' : '尚无近期探测记录。' }}
    </p>
    <p v-else-if="!busy" class="ai-note">探测异常暂无法核查，请刷新后再试。</p>
    <p class="ai-note ai-footnote">
      提示：异常范围取最近 25 条观测，按各模型能力最后一次已结束探测判定。
    </p>
    <AiObservationDialog v-if="detail" :observation="detail" @dismiss="detail = null" />
  </section>
</template>
