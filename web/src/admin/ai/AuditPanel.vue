<script setup>
import { computed, onMounted, ref } from 'vue'
import { RefreshCw } from 'lucide-vue-next'
import { aiAdminApi } from '../../features/ai/api/aiAdmin'
import AiDialog from './AiDialog.vue'
import AiFeedback from './AiFeedback.vue'
import AiPager from './AiPager.vue'
import { pricingAuditRows } from './supplierPricing'
import {
  capabilityLabels,
  labelFor,
  matches,
  modelStatuses,
  money,
  number,
  statementStatuses,
  useRequest,
} from './state'

const actions = {
  'connection.create': '新增渠道',
  'connection.update': '修改渠道',
  'connection.delete': '删除渠道',
  'model.probe_limit': '调整单次探测上限',
  'connection.rotate': '轮换密钥',
  'model.discover': '发现模型',
  'model.create': '添加模型',
  'model.update': '修改模型',
  'model.grant': '变更用户授权',
  'model.verification': '更新能力验证',
  'routing.fallback': '自动切换备用模型',
  'circuit.open': '渠道熔断',
  'circuit.close': '渠道恢复',
  'routing.update': '切换模型路由',
  'supplier.statement': '录入供应商账单',
}
const access = { all: '全体用户', restricted: '指定用户' }
const protocols = { openai_compatible: 'OpenAI 兼容', anthropic: 'Anthropic' }
const records = ref(null)
const cursors = ref([undefined])
const page = ref(1)
const search = ref('')
const action = ref('')
const detail = ref(null)
const { busy, error, run } = useRequest()
const actionLabel = (value) => (Object.hasOwn(actions, value) ? actions[value] : '其他配置变更')
const actionOptions = computed(() => [
  ...new Set((records.value?.items ?? []).map(({ action }) => action).filter(Boolean)),
])

const rows = computed(() =>
  (records.value?.items ?? []).filter(
    (record) =>
      (!action.value || record.action === action.value) &&
      matches(search.value, [
        record.id,
        record.actor_id,
        record.resource_id,
        actionLabel(record.action),
      ]),
  ),
)

function capabilities(value) {
  const labels = value
    .filter((key) => Object.hasOwn(capabilityLabels, key))
    .map((key) => capabilityLabels[key])
  return labels.join('、') || '无'
}

const enabled = (value) => (value ? '已启用' : '已停用')
const configured = (value) => (value ? '已配置' : '未配置')
const allowed = (value) => (value ? '已授权' : '未授权')
const unset = (value) => (value == null ? '未设置' : String(value))

function snapshot(value, kind) {
  if (kind === 'supplier.statement' && Object.hasOwn(statementStatuses, value))
    return [['账单状态', statementStatuses[value]]]
  if (kind === 'model.verification' && Array.isArray(value))
    return [['已验证能力', capabilities(value)]]
  if (kind === 'model.grant' && typeof value === 'boolean') return [['用户权限', allowed(value)]]
  if (!value || typeof value !== 'object') return []
  const fields = [
    ['每分钟请求数', value.traffic_policy?.requests_per_minute ?? null],
    ['熔断阈值', value.traffic_policy?.failure_threshold ?? null],
    ['冷却秒数', value.traffic_policy?.cooldown_seconds ?? null],
    ['名称', typeof value.name === 'string' ? value.name : null],
    ['协议', Object.hasOwn(protocols, value.protocol) ? protocols[value.protocol] : null],
    ['渠道状态', typeof value.enabled === 'boolean' ? enabled(value.enabled) : null],
    [
      '密钥状态',
      typeof value.key_configured === 'boolean' ? configured(value.key_configured) : null,
    ],
    ['模型状态', Object.hasOwn(modelStatuses, value.status) ? modelStatuses[value.status] : null],
    ['访问范围', Object.hasOwn(access, value.access) ? access[value.access] : null],
    ['声明能力', Array.isArray(value.capabilities) ? capabilities(value.capabilities) : null],
    [
      '已验证能力',
      Array.isArray(value.verified_capabilities) ? capabilities(value.verified_capabilities) : null,
    ],
    [
      '默认模型 ID',
      Object.hasOwn(value, 'default_model_id') ? unset(value.default_model_id) : null,
    ],
    [
      '备用模型 ID',
      Object.hasOwn(value, 'fallback_model_id') ? unset(value.fallback_model_id) : null,
    ],
    [
      '单次探测上限',
      Object.hasOwn(value, 'probe_max_cost_minor')
        ? money(value.probe_max_cost_minor, value.supplier_rates?.currency, '未设置')
        : null,
    ],
  ]
  if (Object.hasOwn(value, 'supplier_pricing_draft'))
    fields.push(...pricingAuditRows(value.supplier_pricing_draft))
  return fields.filter(([, value]) => value !== null)
}

const summary = computed(() => {
  const change = detail.value?.changes ?? {}
  const kind = detail.value?.action
  const fields = [
    ['原模型 ID', change.from_model_id ?? null],
    ['备用模型 ID', change.to_model_id ?? null],
    ['原因代码', change.reason ?? null],
    ['冷却秒数', change.cooldown_seconds ?? null],
    ['探测输出上限', change.max_output_tokens ?? null],
    ['目标用户 ID', typeof change.user_id === 'number' ? change.user_id : null],
    [
      '账单明细 ID',
      typeof change.statement_entry_id === 'number' ? change.statement_entry_id : null,
    ],
    ['观测 ID', typeof change.attempt_id === 'number' ? change.attempt_id : null],
    ['钱包运行 ID', typeof change.wallet_run_id === 'string' ? change.wallet_run_id : null],
    ['免费运行 ID', typeof change.free_run_id === 'string' ? change.free_run_id : null],
    ['密钥变更', change.key_replaced === true ? '已更换' : null],
    [
      '需重新验证的模型',
      Array.isArray(change.invalidated_model_ids)
        ? number(change.invalidated_model_ids.length)
        : null,
    ],
    ['发现模型数', typeof change.discovered === 'number' ? number(change.discovered) : null],
    [
      '新增模型数',
      Array.isArray(change.created_model_ids) ? number(change.created_model_ids.length) : null,
    ],
    [
      '原模型状态',
      Object.hasOwn(modelStatuses, change.status_before)
        ? modelStatuses[change.status_before]
        : null,
    ],
    [
      '新模型状态',
      Object.hasOwn(modelStatuses, change.status_after) ? modelStatuses[change.status_after] : null,
    ],
  ]
  return {
    fields: fields.filter(([, value]) => value !== null),
    before: snapshot(change.before, kind),
    after: snapshot(change.after, kind),
  }
})

async function load(destination = 1) {
  await run(async () => {
    const result = await aiAdminApi.audit({ limit: 25, before_id: cursors.value[destination - 1] })
    records.value = result
    page.value = destination
    cursors.value = cursors.value.slice(0, destination)
    if (result.next_before_id != null) cursors.value.push(result.next_before_id)
  })
}
onMounted(() => load())
</script>

<template>
  <div>
    <div class="ai-section-head">
      <h3>配置审计</h3>
      <button class="btn btn-outline btn-sm" :disabled="busy" @click="load(page)">
        <RefreshCw :size="16" /> 刷新
      </button>
    </div>
    <AiFeedback :busy="busy" :error="error" />
    <div class="ai-filters">
      <label
        >搜索当前页<input v-model="search" type="search" placeholder="审计 ID、操作人 ID 或资源 ID"
      /></label>
      <label
        >当前页操作<select v-model="action">
          <option value="">全部操作</option>
          <option v-if="action && !actionOptions.includes(action)" :value="action">
            {{ actionLabel(action) }}
          </option>
          <option v-for="value in actionOptions" :key="value" :value="value">
            {{ actionLabel(value) }}
          </option>
        </select></label
      >
    </div>
    <template v-if="records">
      <div
        v-if="rows.length"
        class="ai-table-wrap"
        tabindex="0"
        aria-label="配置审计表格，可横向滚动"
      >
        <table class="ai-table">
          <thead>
            <tr>
              <th scope="col">发生时间（UTC）</th>
              <th scope="col">操作</th>
              <th scope="col">操作人 ID</th>
              <th scope="col">资源 ID</th>
              <th scope="col">详情</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="record in rows" :key="record.id">
              <td>
                <time :datetime="record.created_at">{{ record.created_at }}</time>
              </td>
              <td>{{ actionLabel(record.action) }}</td>
              <td>{{ record.actor_id ?? '未提供' }}</td>
              <td class="ai-break">{{ record.resource_id }}</td>
              <td><button class="ai-link" @click="detail = record">查看变更</button></td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="ai-empty">
        {{ records.items.length ? '当前页没有符合条件的记录。' : '尚无配置变更。' }}
      </p>
      <AiPager
        :page="page"
        :previous="page > 1"
        :next="records.next_before_id != null"
        :busy="busy"
        @move="(step) => load(page + step)"
      />
    </template>
    <AiDialog v-if="detail" title="配置变更详情" @dismiss="detail = null">
      <dl class="ai-details">
        <dt>审计 ID</dt>
        <dd>{{ detail.id }}</dd>
        <dt>操作</dt>
        <dd>{{ actionLabel(detail.action) }}</dd>
        <dt>操作人 ID</dt>
        <dd>{{ detail.actor_id ?? '未提供' }}</dd>
        <dt>资源 ID</dt>
        <dd>{{ detail.resource_id }}</dd>
        <template v-for="[label, value] in summary.fields" :key="label">
          <dt>{{ label }}</dt>
          <dd>{{ value }}</dd>
        </template>
      </dl>
      <template
        v-for="[title, fields] in [
          ['变更前', summary.before],
          ['变更后', summary.after],
        ]"
        :key="title"
      >
        <template v-if="fields.length">
          <h3>{{ title }}</h3>
          <dl class="ai-details">
            <template v-for="[label, value] in fields" :key="label">
              <dt>{{ label }}</dt>
              <dd>{{ value }}</dd>
            </template>
          </dl>
        </template>
      </template>
    </AiDialog>
  </div>
</template>
