<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { Plus, RefreshCw, Settings2 } from 'lucide-vue-next'
import { aiAdminApi } from '../../features/ai/api/aiAdmin'
import AiDialog from './AiDialog.vue'
import AiFeedback from './AiFeedback.vue'
import AiPager from './AiPager.vue'
import SupplierPricingEditor from './SupplierPricingEditor.vue'
import {
  capabilityLabels,
  labelFor,
  matches,
  modelStatuses,
  money,
  number,
  observationStatuses,
  probeFailure,
  probeIdentity,
  useLocalPage,
  useRequest,
} from './state'

const props = defineProps({ connectionId: String })
const items = ref(null)
const connections = ref([])
const routing = ref(null)
const budget = ref(null)
const query = ref('')
const connection = ref(props.connectionId || '')
const status = ref('')
const dialog = ref('')
const form = ref(null)
const target = ref(null)
const pricingTarget = ref(null)
const creditTarget = ref(null)
const creditForm = ref({})
const creditConfirmed = ref(false)
const creditFields = [
  ['input_units_per_million', '每百万供应商输入 Token 消耗的研时 Token', 0, 1000000000],
  ['output_units_per_million', '每百万供应商输出 Token 消耗的研时 Token', 0, 1000000000],
  ['max_output', '单次最大输出 Token（免费与计费共用）', 1, 4096],
]
const savedCreditDraft = computed(() => {
  const draft = creditTarget.value?.user_credit_pricing?.draft
  return draft && creditFields.every(([key]) => draft[key] === creditForm.value[key]) ? draft : null
})

const observation = ref(null)
const failure = computed(() => (observation.value ? probeFailure(observation.value) : ''))
const { busy, error, success, clear, run } = useRequest()
const connectionMap = computed(() => new Map(connections.value.map((item) => [item.id, item])))
const filtered = computed(() =>
  (items.value ?? []).filter(
    (item) =>
      (!status.value || item.status === status.value) &&
      (!connection.value || item.connection_id === connection.value) &&
      matches(query.value, [
        item.name,
        item.provider_model_id,
        connectionMap.value.get(item.connection_id)?.name,
        ...item.capabilities,
      ]),
  ),
)
const { currentPage, totalPages, rows, move, reset } = useLocalPage(filtered)
watch([query, status, connection], reset)
watch(
  () => props.connectionId,
  (id) => {
    connection.value = id || ''
  },
)
const isTextVerified = (item) =>
  item.capabilities.includes('text') && item.verified_capabilities.includes('text')
const requiresConfirmation = computed(
  () =>
    (dialog.value === 'grant' && !form.value.allowed) ||
    (dialog.value === 'edit' && target.value.access !== form.value.access),
)
const confirmed = ref(false)
watch(
  () => [form.value?.access, form.value?.allowed, form.value?.userId],
  () => {
    confirmed.value = false
  },
)
const routeCandidates = computed(() =>
  (items.value ?? []).filter(
    (item) =>
      item.status === 'published' &&
      isTextVerified(item) &&
      connectionMap.value.get(item.connection_id)?.enabled,
  ),
)

const routingIssue = computed(() => {
  if (dialog.value !== 'routing') return ''
  const { default_model_id, fallback_model_id } = form.value
  if (default_model_id && default_model_id === fallback_model_id)
    return '默认模型和备用模型必须不同。'
  if (
    [default_model_id, fallback_model_id].some(
      (id) => id && !routeCandidates.value.some((model) => model.id === id),
    )
  ) {
    return '请选择已发布、已验证文本且所属渠道启用的模型，或清除不可用的配置。'
  }
  return ''
})

const probeIssue = computed(() => {
  const model = target.value
  const daily = budget.value
  if (dialog.value !== 'probe' || !model) return ''
  if (model.status === 'disabled' || !connectionMap.value.get(model.connection_id)?.enabled)
    return '模型或所属渠道已停用。'
  if (!model.capabilities.length) return '请先声明要探测的模型能力。'
  if (!model.supplier_rates || model.probe_max_cost_minor == null)
    return '请先设置供应商费率和单次探测成本上限。'
  if (!daily) return '暂无法读取探测预算。'
  if (!daily.enabled) return '运维探测预算尚未启用。'
  if (model.supplier_rates.currency !== daily.currency) return '模型费率币种须与运维预算一致。'
  if (daily.statement_exceeded) return '今日已匹配账单超过探测预留，探测已暂停。'
  if (daily.estimate_exceeded) return '今日探测估算超过已预留额度，探测已暂停。'
  if (daily.attempts >= daily.daily_limit) return '今日探测次数已用完。'
  if (daily.reserved_minor == null) return '今日预留金额暂无法按当前币种核计。'
  if (daily.reserved_minor + model.probe_max_cost_minor > daily.daily_budget_minor)
    return '今日剩余额度低于此模型的单次探测上限。'
  return ''
})

function setOverview(summary) {
  routing.value = summary?.routing ?? null
  budget.value = summary?.probe_budget ?? null
}

async function refreshBudget() {
  budget.value = null
  setOverview(await aiAdminApi.overview())
}

async function load() {
  const results = await Promise.allSettled([
    aiAdminApi.models(),
    aiAdminApi.connections(),
    aiAdminApi.overview(),
  ])
  if (results[0].status === 'fulfilled') items.value = results[0].value.items
  if (results[1].status === 'fulfilled') connections.value = results[1].value.items
  setOverview(results[2].status === 'fulfilled' ? results[2].value : null)
  const failure = results.find((result) => result.status === 'rejected')
  if (failure) throw failure.reason
}
onMounted(() => run(load))

function replace(item) {
  const current = items.value ?? []
  items.value = current.some(({ id }) => id === item.id)
    ? current.map((row) => (row.id === item.id ? item : row))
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
    currency: item?.supplier_rates?.currency ?? '',
    inputRate: item?.supplier_rates?.input_minor_per_million ?? '',
    outputRate: item?.supplier_rates?.output_minor_per_million ?? '',
    probeMax: item?.probe_max_cost_minor ?? '',
    probeOutput: 32,
    userId: '',
    allowed: true,
    capability: item?.capabilities.includes('text') ? 'text' : (item?.capabilities[0] ?? ''),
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
    if (routingIssue.value) return
    const body = {
      default_model_id: input.default_model_id || null,
      fallback_model_id: input.fallback_model_id || null,
    }
    await run(
      async () => {
        routing.value = await aiAdminApi.updateRouting(body)
        close()
      },
      { message: '模型路由已保存。' },
    )
    return
  }
  if (mode === 'grant') {
    const userId = input.userId.trim()
    if (!/^[1-9]\d*$/.test(userId) || !Number.isSafeInteger(Number(userId))) {
      error.value = '请输入有效的数字用户 ID。'
      return
    }
    await run(
      async () => {
        await aiAdminApi.grant(item.id, userId, input.allowed)
        close()
      },
      { message: input.allowed ? '用户授权已保存。' : '用户授权已撤销。' },
    )
    return
  }
  if (mode === 'probe') {
    if (probeIssue.value) return
    await run(async () => {
      observation.value = null
      try {
        observation.value = await aiAdminApi.probe(
          item.id,
          input.capability,
          ['text', 'stream_text'].includes(input.capability) ? input.probeOutput : undefined,
        )
      } finally {
        // A failed probe can still reserve budget or change verified capabilities.
        const [models, overview] = await Promise.allSettled([
          aiAdminApi.models(),
          aiAdminApi.overview(),
        ])
        if (models.status === 'fulfilled') {
          items.value = models.value.items
          target.value = models.value.items.find(({ id }) => id === item.id) ?? item
        }
        setOverview(overview.status === 'fulfilled' ? overview.value : null)
      }
    })
    return
  }

  const name = input.name.trim()
  const providerModelId = input.provider_model_id.trim()
  if (!name || (mode === 'create' && !providerModelId)) {
    error.value = '请填写模型名称和供应商模型 ID。'
    return
  }
  const currency = input.currency.trim().toUpperCase()
  const rateEntered = currency || input.inputRate !== '' || input.outputRate !== ''
  const amountValid = (value, minimum) =>
    Number.isInteger(value) && value >= minimum && value <= 1_000_000_000
  if (
    rateEntered &&
    (!/^[A-Z]{3}$/.test(currency) ||
      !amountValid(input.inputRate, 0) ||
      !amountValid(input.outputRate, 0))
  ) {
    error.value = '请填写三个英文字母的币种，并填写 0 至 1,000,000,000 的整数费率。'
    return
  }
  if (input.probeMax !== '' && !amountValid(input.probeMax, 1)) {
    error.value = '单次探测成本上限须为 1 至 1,000,000,000 的整数。'
    return
  }
  const body = { name, capabilities: input.capabilities }
  if (rateEntered) {
    body.supplier_rates = {
      currency,
      input_minor_per_million: input.inputRate,
      output_minor_per_million: input.outputRate,
    }
  } else if (item?.supplier_rates) {
    body.supplier_rates = null
  }
  if (input.probeMax !== '') body.probe_max_cost_minor = input.probeMax
  else if (item?.probe_max_cost_minor != null) body.probe_max_cost_minor = null
  await run(
    async () => {
      if (mode === 'create') {
        replace(
          await aiAdminApi.createModel({
            ...body,
            connection_id: input.connection_id,
            provider_model_id: providerModelId,
          }),
        )
      } else {
        replace(await aiAdminApi.updateModel(item.id, { ...body, access: input.access }))
      }
      close()
    },
    { message: '模型已保存。' },
  )
}

function openPricing(item) {
  clear()
  pricingTarget.value = item
}

function closePricing() {
  pricingTarget.value = null
  clear()
}

async function savePricing(draft) {
  const item = pricingTarget.value
  await run(
    async () => {
      replace(await aiAdminApi.updateModel(item.id, { supplier_pricing_draft: draft }))
      closePricing()
    },
    { message: draft ? '供应商价目草稿已保存。' : '供应商价目草稿已清除。' },
  )
}

function openCreditPricing(item) {
  clear()
  creditConfirmed.value = false
  creditTarget.value = item
  const pricing = item.user_credit_pricing
  const existing = pricing?.draft ?? pricing?.published ?? {}
  creditForm.value = Object.fromEntries(creditFields.map(([key]) => [key, existing[key] ?? '']))
}

function closeCreditPricing() {
  creditTarget.value = null
  clear()
}

async function saveCreditPricing() {
  const item = creditTarget.value
  await run(
    async () => {
      const user_credit_pricing = await aiAdminApi.saveUserCreditDraft(item.id, creditForm.value)
      creditTarget.value = { ...item, user_credit_pricing }
      replace(creditTarget.value)
      creditConfirmed.value = false
    },
    { message: '研时 Token 价目草稿已保存。' },
  )
}

async function publishCreditPricing() {
  const item = creditTarget.value
  if (!savedCreditDraft.value || !creditConfirmed.value) return
  await run(
    async () => {
      const user_credit_pricing = await aiAdminApi.publishUserCreditPrice(
        item.id,
        savedCreditDraft.value.version,
      )
      replace({ ...item, user_credit_pricing })
      closeCreditPricing()
    },
    { message: '研时 Token 价目已发布。' },
  )
}

async function transition(item, nextStatus) {
  const action = { published: '发布', unlisted: '下架', disabled: '停用' }[nextStatus]
  const affectsRouting =
    nextStatus !== 'published' &&
    [routing.value?.default_model_id, routing.value?.fallback_model_id].includes(item.id)
  await run(
    async () => {
      replace(await aiAdminApi.updateModel(item.id, { status: nextStatus }))
      if (affectsRouting) {
        routing.value = null
        const overview = await aiAdminApi.overview().catch(() => null)
        if (overview) setOverview(overview)
      }
    },
    {
      confirm: `确认${action}「${item.name}」？此操作会改变用户目录中的可用性。${affectsRouting ? '关联的默认或备用路由会被清除。' : ''}`,
      danger: nextStatus !== 'published',
      message: `模型已${action}。`,
    },
  )
}
</script>

<template>
  <section aria-labelledby="ai-models-title">
    <div class="ai-section-head">
      <h2 id="ai-models-title">模型与发布</h2>
      <div class="ai-actions">
        <button class="btn btn-outline btn-sm" :disabled="busy" @click="run(load)">
          <RefreshCw :size="16" /> 刷新
        </button>
        <button
          class="btn btn-outline btn-sm"
          :disabled="busy || !routing"
          @click="open('routing')"
        >
          <Settings2 :size="16" /> 默认与备用
        </button>
        <button
          class="btn btn-primary btn-sm"
          :disabled="busy || !connections.length"
          @click="open('create')"
        >
          <Plus :size="16" /> 手动添加
        </button>
      </div>
    </div>
    <AiFeedback
      :busy="busy"
      :error="dialog || pricingTarget || creditTarget ? '' : error"
      :success="success"
    />
    <div v-if="routing" class="ai-notice">
      <span
        >默认模型
        <strong>{{
          items?.find(({ id }) => id === routing.default_model_id)?.name ??
          (routing.default_model_id || '未设置')
        }}</strong></span
      >
      <span
        >备用模型
        <strong>{{
          items?.find(({ id }) => id === routing.fallback_model_id)?.name ??
          (routing.fallback_model_id || '未设置')
        }}</strong></span
      >
    </div>
    <p v-else-if="items && !busy" class="ai-note">默认与备用路由暂无法读取，请刷新。</p>
    <template v-if="items">
      <div class="ai-filters">
        <label
          >搜索模型<input v-model="query" type="search" placeholder="名称、模型 ID 或能力"
        /></label>
        <label
          >渠道<select v-model="connection">
            <option value="">全部渠道</option>
            <option v-if="connection && !connectionMap.has(connection)" :value="connection">
              {{ connection }}
            </option>
            <option v-for="item in connections" :key="item.id" :value="item.id">
              {{ item.name }}
            </option>
          </select></label
        >
        <label
          >发布状态<select v-model="status">
            <option value="">全部状态</option>
            <option v-for="(label, value) in modelStatuses" :key="value" :value="value">
              {{ label }}
            </option>
          </select></label
        >
      </div>
      <div v-if="rows.length" class="ai-table-wrap" tabindex="0" aria-label="模型表格，可横向滚动">
        <table class="ai-table">
          <thead>
            <tr>
              <th scope="col">模型</th>
              <th scope="col">渠道</th>
              <th scope="col">能力</th>
              <th scope="col">状态 / 权限</th>
              <th scope="col">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in rows" :key="item.id">
              <td>
                <strong>{{ item.name }}</strong><small class="ai-break">{{
                  item.provider_model_id
                }}</small>
              </td>
              <td class="ai-break">
                {{ connectionMap.get(item.connection_id)?.name ?? item.connection_id }}
              </td>
              <td>
                <div class="ai-chips">
                  <span
                    v-for="capability in item.capabilities"
                    :key="capability"
                    class="ai-chip"
                    :data-active="item.verified_capabilities.includes(capability)"
                  >
                    {{ labelFor(capabilityLabels, capability) }} ·
                    {{ item.verified_capabilities.includes(capability) ? '已验证' : '待验证' }}
                  </span>
                  <small v-if="!item.capabilities.length">未配置能力</small>
                </div>
                <small v-if="item.reported_capabilities?.length"
                  >目录声明（未实测） ·
                  {{
                    item.reported_capabilities
                      .map((key) => labelFor(capabilityLabels, key))
                      .join('、')
                  }}</small
                >
                <small v-if="item.status !== 'published' && !isTextVerified(item)"
                  >缺少已验证的文本能力</small
                >
              </td>
              <td>
                <span class="ai-chip" :data-active="item.status === 'published'">{{
                  labelFor(modelStatuses, item.status)
                }}</span><small>{{ item.access === 'all' ? '全体用户' : '按用户授权' }}</small>
              </td>
              <td>
                <div class="ai-actions">
                  <button class="ai-link" :disabled="busy" @click="open('edit', item)">编辑</button>
                  <button class="ai-link" :disabled="busy" @click="open('probe', item)">
                    探测
                  </button>
                  <button
                    v-if="Object.hasOwn(item, 'user_credit_pricing')"
                    class="ai-link"
                    :disabled="busy"
                    @click="openCreditPricing(item)"
                  >
                    研时 Token 价目
                  </button>
                  <button
                    v-if="Object.hasOwn(item, 'supplier_pricing_draft')"
                    class="ai-link"
                    :disabled="busy"
                    @click="openPricing(item)"
                  >
                    价目草稿
                  </button>
                  <button
                    class="ai-link"
                    :disabled="busy || item.access !== 'restricted'"
                    @click="open('grant', item)"
                  >
                    用户授权
                  </button>
                  <button
                    v-if="item.status !== 'published'"
                    class="ai-link"
                    :disabled="busy || !isTextVerified(item)"
                    @click="transition(item, 'published')"
                  >
                    发布
                  </button>
                  <button
                    v-if="item.status === 'published'"
                    class="ai-link"
                    :disabled="busy"
                    @click="transition(item, 'unlisted')"
                  >
                    下架
                  </button>
                  <button
                    v-if="item.status !== 'disabled'"
                    class="ai-link"
                    :disabled="busy"
                    @click="transition(item, 'disabled')"
                  >
                    停用
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="ai-empty">
        {{ items.length ? '没有符合条件的模型。' : '尚无模型。请先发现目录或手动添加。' }}
      </p>
      <AiPager
        v-if="totalPages > 1"
        :page="currentPage"
        :pages="totalPages"
        :previous="currentPage > 1"
        :next="currentPage < totalPages"
        @move="move"
      />
    </template>
    <p class="ai-note ai-footnote">
      提示：发现模型后先配置能力、费率与探测上限，通过文本验证即可发布。访问范围支持全体用户或按用户授权。
    </p>

    <AiDialog
      v-if="creditTarget"
      title="研时 Token 价目"
      :busy="busy"
      :error="error"
      @dismiss="closeCreditPricing"
    >
      <div class="ai-notice" style="width: 100%; margin-top: 12px">
        <strong>{{ creditTarget.name }}</strong>
        <span v-if="creditTarget.user_credit_pricing?.published">
          生效费率（输入/输出 每百万 Token）：{{
            creditTarget.user_credit_pricing.published.input_units_per_million
          }}
          / {{ creditTarget.user_credit_pricing.published.output_units_per_million }}
        </span>
        <span v-else>尚未发布正式价目</span>
      </div>
      <form class="ai-form" @submit.prevent="saveCreditPricing">
        <div class="ai-rate-fields">
          <label v-for="[key, label, min, max] in creditFields" :key="key">
            {{ label }}
            <input
              v-model.number="creditForm[key]"
              type="number"
              :min="min"
              :max="max"
              step="1"
              required
              :disabled="busy"
              @input="creditConfirmed = false"
            />
          </label>
        </div>
        <label v-if="savedCreditDraft" class="ai-checkbox ai-pause-toggle">
          <input v-model="creditConfirmed" type="checkbox" :disabled="busy" />
          确认新报价立即采用该版本
        </label>
        <div class="ai-actions ai-dialog-actions">
          <button type="submit" class="btn btn-outline btn-sm" :disabled="busy">保存草稿</button>
          <button
            type="button"
            class="btn btn-primary btn-sm"
            :disabled="busy || !savedCreditDraft || !creditConfirmed"
            @click="publishCreditPricing"
          >
            发布价目
          </button>
        </div>
      </form>
    </AiDialog>
    <SupplierPricingEditor
      v-if="pricingTarget"
      :model="pricingTarget"
      :busy="busy"
      :error="error"
      @dismiss="closePricing"
      @save="savePricing"
    />
    <AiDialog
      v-if="dialog"
      :title="
        {
          create: '手动添加模型',
          edit: '编辑模型',
          probe: '模型探测',
          grant: '用户授权',
          routing: '默认与备用模型',
        }[dialog]
      "
      :busy="busy"
      :error="error"
      @dismiss="close"
    >
      <form class="ai-form" @submit.prevent="save">
        <template v-if="dialog === 'routing'">
          <label
            v-for="[key, label] in [
              ['default_model_id', '默认模型'],
              ['fallback_model_id', '备用模型'],
            ]"
            :key="key"
          >
            {{ label }}
            <select v-model="form[key]" :name="key">
              <option value="">未设置</option>
              <option
                v-if="form[key] && !routeCandidates.some(({ id }) => id === form[key])"
                :value="form[key]"
              >
                当前模型不可用 · {{ items?.find(({ id }) => id === form[key])?.name ?? form[key] }}
              </option>
              <option
                v-for="candidate in routeCandidates"
                :key="candidate.id"
                :value="candidate.id"
              >
                {{ candidate.name }}
              </option>
            </select>
          </label>
          <p class="ai-note">
            可选模型须已发布、通过文本探测且所属渠道已启用。用户仍需拥有访问权限。
          </p>
          <p v-if="routingIssue" class="ai-note" role="status">{{ routingIssue }}</p>
        </template>
        <template v-else-if="dialog === 'grant'">
          <p class="ai-note">{{ target.name }}</p>
          <label
            >用户 ID<input
              v-model.trim="form.userId"
              inputmode="numeric"
              pattern="[1-9][0-9]*"
              required
          /></label>
          <label
            >授权操作<select v-model="form.allowed">
              <option :value="true">允许使用</option>
              <option :value="false">撤销授权</option>
            </select></label
          >
        </template>
        <template v-else-if="dialog === 'probe'">
          <p class="ai-note">
            将使用固定合成输入实际调用「{{ target.name }}」。单次预算预留
            {{ money(target.probe_max_cost_minor, target.supplier_rates?.currency) }}。
          </p>
          <div class="ai-actions">
            <button
              type="button"
              class="btn btn-outline btn-sm"
              :disabled="busy"
              @click="run(refreshBudget)"
            >
              刷新预算
            </button>
            <button type="button" class="ai-link" :disabled="busy" @click="open('edit', target)">
              编辑能力、费率和探测上限
            </button>
          </div>
          <p v-if="probeIssue" class="ai-note" role="status">{{ probeIssue }}</p>
          <label v-if="target.capabilities.length"
            >探测能力<select v-model="form.capability" required>
              <option
                v-for="capability in target.capabilities"
                :key="capability"
                :value="capability"
              >
                {{ labelFor(capabilityLabels, capability) }}
              </option>
            </select></label
          >
          <label v-if="['text', 'stream_text'].includes(form.capability)">
            本次探测输出上限（Token）
            <input
              v-model.number="form.probeOutput"
              type="number"
              min="32"
              max="256"
              required
              name="probe-output"
            />
            <small>若思考耗尽默认的 32 Token，可核对费率后提高上限，仍受单次和每日预算限制。</small>
          </label>
          <div v-if="observation" class="ai-notice" role="status">
            <span
              >探测结果
              <strong>{{ labelFor(observationStatuses, observation.status) }}</strong></span
            >
            <span v-if="failure">{{ failure }}</span>
            <span class="ai-break">{{ probeIdentity(observation) }}</span>
            <span
              >延迟
              {{
                observation.latency_ms == null ? '未提供' : number(observation.latency_ms) + ' ms'
              }}</span
            >
            <span
              >估算成本 {{ money(observation.estimated_cost_minor, observation.currency) }}</span
            >
            <span
              >预留金额
              {{ money(observation.reserved_cost_minor, observation.reserved_currency) }}</span
            >
            <span
              >供应商成本 {{ money(observation.cost_minor, observation.currency, '待核') }}</span
            >
            <span v-if="observation.provider_request_id" class="ai-break"
              >供应商请求 ID {{ observation.provider_request_id }}</span
            >
          </div>
        </template>
        <template v-else>
          <label>模型名称<input v-model="form.name" required /></label>
          <template v-if="dialog === 'create'">
            <label
              >所属渠道<select v-model="form.connection_id" required>
                <option value="">请选择渠道</option>
                <option v-for="item in connections" :key="item.id" :value="item.id">
                  {{ item.name }}
                </option>
              </select></label
            >
            <label>供应商模型 ID<input v-model="form.provider_model_id" required /></label>
          </template>
          <fieldset class="ai-fieldset">
            <legend>声明能力</legend>
            <label v-for="(label, value) in capabilityLabels" :key="value" class="ai-checkbox">
              <input v-model="form.capabilities" type="checkbox" :value="value" /> {{ label }}
            </label>
          </fieldset>
          <details class="ai-rate-config" :open="dialog === 'edit'">
            <summary>供应商费率与探测上限</summary>
            <p class="ai-note">
              金额以最小货币单位填写。费率按每百万 Token
              计。清空费率的三个字段可移除费率，清空上限可移除上限。
            </p>
            <div class="ai-rate-fields">
              <label
                >币种<input
                  v-model.trim="form.currency"
                  name="currency"
                  maxlength="3"
                  placeholder="如 CNY"
              /></label>
              <label
                >输入费率<input
                  v-model.number="form.inputRate"
                  name="inputRate"
                  type="number"
                  inputmode="numeric"
                  min="0"
                  max="1000000000"
                  step="1"
              /></label>
              <label
                >输出费率<input
                  v-model.number="form.outputRate"
                  name="outputRate"
                  type="number"
                  inputmode="numeric"
                  min="0"
                  max="1000000000"
                  step="1"
              /></label>
              <label
                >单次探测成本上限<input
                  v-model.number="form.probeMax"
                  name="probeMax"
                  type="number"
                  inputmode="numeric"
                  min="1"
                  max="1000000000"
                  step="1"
              /></label>
            </div>
          </details>
          <label v-if="dialog === 'edit'"
            >访问范围<select v-model="form.access">
              <option value="restricted">按用户授权</option>
              <option value="all">全体用户</option>
            </select></label
          >
        </template>
        <label v-if="requiresConfirmation" class="ai-checkbox">
          <input v-model="confirmed" type="checkbox" required /> 确认变更模型访问权限
        </label>
        <div class="ai-actions ai-dialog-actions">
          <button type="button" class="btn btn-outline btn-sm" :disabled="busy" @click="close">
            {{ observation ? '关闭' : '取消' }}
          </button>
          <button
            class="btn btn-primary btn-sm"
            :disabled="busy || Boolean(probeIssue) || Boolean(routingIssue)"
          >
            {{ busy ? '正在处理…' : dialog === 'probe' ? '开始探测' : '保存' }}
          </button>
        </div>
      </form>
    </AiDialog>
  </section>
</template>
