<script setup>
import { computed, onMounted, ref } from 'vue'
import { RefreshCw } from 'lucide-vue-next'
import { aiAdminApi } from '../../api/aiAdmin'
import AiObservationDialog from './AiObservationDialog.vue'
import AiFeedback from './AiFeedback.vue'
import AiPager from './AiPager.vue'
import AuditPanel from './AuditPanel.vue'
import WalletPanel from './WalletPanel.vue'
import { useAuthStore } from '../../stores/auth'
import StatementPanel from './StatementPanel.vue'
import {
  capabilityLabels,
  costs,
  labelFor,
  matches,
  money,
  number,
  observationStatuses,
  useRequest,
} from './state'

const auth = useAuthStore()
const props = defineProps({ initialStatementConnection: String })
const view = ref(props.initialStatementConnection ? 'statements' : 'usage')
const page = ref(1)
const cursors = ref([undefined])
const payload = ref(null)
const models = ref([])
const modelId = ref('')
const search = ref('')
const status = ref('')
const pendingOnly = ref(false)
const detail = ref(null)
const { busy, error, run } = useRequest()
const { error: modelError, run: runModels } = useRequest()
const modelNames = computed(() => new Map(models.value.map(({ id, name }) => [id, name])))
const modelName = (id) => modelNames.value.get(id) ?? id
const statuses = computed(() => [
  ...new Set((payload.value?.items ?? []).map(({ status }) => status).filter(Boolean)),
])
const rows = computed(() =>
  (payload.value?.items ?? []).filter(
    (item) =>
      (!status.value || status.value === item.status) &&
      (!pendingOnly.value || item.cost_minor == null || !item.currency) &&
      matches(search.value, [
        item.id,
        item.provider_request_id,
        item.model_id,
        modelName(item.model_id),
      ]),
  ),
)
const grouped = computed(() => {
  const groups = new Map()
  for (const row of rows.value) {
    const group = groups.get(row.model_id) ?? []
    group.push(row)
    groups.set(row.model_id, group)
  }
  return [...groups].map(([id, records]) => ({
    id,
    count: records.length,
    input: total(records, 'input_tokens'),
    output: total(records, 'output_tokens'),
    ...costs(records),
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
  if (next === 'usage' || next === 'logs') load()
}

onMounted(() => {
  if (view.value === 'usage') load()
  runModels(async () => {
    models.value = (await aiAdminApi.models()).items
  })
})
</script>

<template>
  <section aria-labelledby="ai-usage-title">
    <div class="ai-section-head">
      <h2 id="ai-usage-title">用量与日志</h2>
      <button
        v-if="view === 'usage' || view === 'logs'"
        class="btn btn-outline btn-sm"
        :disabled="busy"
        @click="load(page)"
      >
        <RefreshCw :size="16" /> 刷新
      </button>
    </div>
    <div class="ai-actions ai-source">
      <button
        class="btn btn-sm"
        :class="view === 'usage' ? 'btn-primary' : 'btn-outline'"
        :aria-pressed="view === 'usage'"
        :disabled="busy"
        @click="changeSource('usage')"
      >
        用量记录
      </button>
      <button
        class="btn btn-sm"
        :class="view === 'logs' ? 'btn-primary' : 'btn-outline'"
        :aria-pressed="view === 'logs'"
        :disabled="busy"
        @click="changeSource('logs')"
      >
        请求日志
      </button>
      <button
        class="btn btn-sm"
        :class="view === 'audit' ? 'btn-primary' : 'btn-outline'"
        :aria-pressed="view === 'audit'"
        :disabled="busy"
        @click="changeSource('audit')"
      >
        配置审计
      </button>
      <button
        class="btn btn-sm"
        :class="view === 'wallet' ? 'btn-primary' : 'btn-outline'"
        :aria-pressed="view === 'wallet'"
        :disabled="busy"
        @click="changeSource('wallet')"
      >
        隔离钱包
      </button>
      <button
        class="btn btn-sm"
        :class="view === 'statements' ? 'btn-primary' : 'btn-outline'"
        :aria-pressed="view === 'statements'"
        :disabled="busy"
        @click="changeSource('statements')"
      >
        供应商账单
      </button>
    </div>
    <StatementPanel
      v-if="view === 'statements'"
      :initial-connection-id="initialStatementConnection"
    />
    <AuditPanel v-else-if="view === 'audit'" />
    <WalletPanel
      v-else-if="view === 'wallet'"
      :key="`${auth.user?.id}:${auth.sessionGeneration}:${auth.isAdmin}`"
    />
    <template v-else>
      <AiFeedback :busy="busy" :error="error" />
      <p v-if="modelError" class="ai-note">模型目录加载失败，记录仍显示原始模型 ID。</p>
      <div class="ai-filters">
        <label
          >模型<select v-model="modelId" :disabled="busy" @change="changeSource(view)">
            <option value="">全部模型</option>
            <option v-for="item in models" :key="item.id" :value="item.id">{{ item.name }}</option>
          </select></label
        >
        <label
          >搜索当前页<input
            v-model="search"
            type="search"
            placeholder="观测 ID、供应商请求 ID 或模型"
        /></label>
        <label
          >当前页状态<select v-model="status">
            <option value="">全部状态</option>
            <option v-if="status && !statuses.includes(status)" :value="status">
              {{ labelFor(observationStatuses, status) }}
            </option>
            <option v-for="value in statuses" :key="value" :value="value">
              {{ labelFor(observationStatuses, value) }}
            </option>
          </select></label
        >
        <label class="ai-checkbox"
          ><input v-model="pendingOnly" type="checkbox" /> 仅成本待核</label
        >
      </div>
      <template v-if="payload">
        <div v-if="rows.length" class="ai-table-wrap" tabindex="0" aria-label="请求记录明细">
          <table class="ai-table">
            <thead>
              <tr>
                <th scope="col">发生时间（UTC）</th>
                <th scope="col">模型 / 能力</th>
                <th scope="col">结果</th>
                <th scope="col">输入 / 输出 Token</th>
                <th scope="col">供应商成本</th>
                <th scope="col">延迟</th>
                <th scope="col">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in rows" :key="item.id">
                <td>
                  <time :datetime="item.created_at">{{ item.created_at }}</time>
                </td>
                <td class="ai-break">
                  {{ modelName(item.model_id)
                  }}<small>{{ labelFor(capabilityLabels, item.capability) }}</small>
                </td>
                <td>
                  <span class="ai-chip" :data-active="item.status === 'succeeded'">{{
                    labelFor(observationStatuses, item.status)
                  }}</span>
                </td>
                <td>{{ number(item.input_tokens) }} / {{ number(item.output_tokens) }}</td>
                <td>
                  {{ money(item.cost_minor, item.currency, '待核') }}
                  <small v-if="item.estimated_cost_minor != null"
                    >估算 {{ money(item.estimated_cost_minor, item.currency) }}</small
                  >
                </td>
                <td>{{ item.latency_ms == null ? '未提供' : number(item.latency_ms) + ' ms' }}</td>
                <td><button class="ai-link" @click="detail = item">详情</button></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="ai-empty">
          {{ payload.items.length ? '当前页没有符合条件的记录。' : '尚无请求记录。' }}
        </p>
        <AiPager
          :page="page"
          :previous="page > 1"
          :next="payload.next_before_id != null"
          :busy="busy"
          @move="(step) => load(page + step)"
        />
        <details v-if="view === 'usage' && grouped.length" class="ai-aggregate">
          <summary>按模型汇总当前筛选结果（{{ rows.length }} 条）</summary>
          <div class="ai-table-wrap" tabindex="0" aria-label="模型用量汇总表格，可横向滚动">
            <table class="ai-table">
              <thead>
                <tr>
                  <th scope="col">模型</th>
                  <th scope="col">调用次数</th>
                  <th scope="col">输入 Token</th>
                  <th scope="col">输出 Token</th>
                  <th scope="col">供应商成本</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="group in grouped" :key="group.id">
                  <td class="ai-break">{{ modelName(group.id) }}</td>
                  <td>{{ group.count }}</td>
                  <td>
                    {{ number(group.input.amount)
                    }}<small v-if="group.input.missing">{{ group.input.missing }} 条未知</small>
                  </td>
                  <td>
                    {{ number(group.output.amount)
                    }}<small v-if="group.output.missing">{{ group.output.missing }} 条未知</small>
                  </td>
                  <td>
                    <span v-for="[currency, amount] in group.known" :key="currency" class="ai-cost"
                      >{{ currency }} {{ number(amount) }}（最小货币单位）</span
                    >
                    <small v-if="group.pending">{{ group.pending }} 条待核</small>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </details>
      </template>
      <AiObservationDialog v-if="detail" :observation="detail" @dismiss="detail = null" />
      <p class="ai-note ai-footnote">提示：观测详情仅展示脱敏故障归因与供应商请求 ID。</p>
    </template>
  </section>
</template>
