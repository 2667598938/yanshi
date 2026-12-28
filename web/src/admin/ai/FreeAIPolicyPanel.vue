<script setup>
import { computed, ref } from 'vue'
import { Coins, RefreshCw, ShieldAlert, Sliders } from 'lucide-vue-next'
import { aiAdminApi } from '../../features/ai/api/aiAdmin'
import AiFeedback from './AiFeedback.vue'
import { errorMessage, money, number, useRequest } from './state'

const props = defineProps({ budgetMode: { type: String, default: 'free' } })
const supplier = computed(() => props.budgetMode === 'supplier')
const policyTitle = computed(() => (supplier.value ? '供应商支出预算' : '免费额度与预算'))
const usageTitle = computed(() => (supplier.value ? '供应商支出' : '免费用量'))
const api = computed(() =>
  supplier.value
    ? {
        policy: aiAdminApi.supplierBudgetPolicy,
        usage: aiAdminApi.supplierBudgetUsage,
        save: aiAdminApi.saveSupplierBudget,
      }
    : {
        policy: aiAdminApi.freeAIPolicy,
        usage: aiAdminApi.freeAIUsage,
        save: aiAdminApi.saveFreeAIPolicy,
      },
)
const scopes = computed(() =>
  [
    { value: 'platform', label: '平台预算' },
    { value: 'user-default', label: '用户默认额度' },
    { value: 'users', label: '指定用户' },
    { value: 'providers', label: '供应商渠道' },
    { value: 'models', label: '指定模型' },
  ].filter((item) => !supplier.value || !['users', 'user-default'].includes(item.value)),
)
const scope = ref('platform')
const target = ref('')
const form = ref(null)
const savedPolicy = ref(null)
const usage = ref(null)
const usageError = ref('')
const { busy, error, success, clear, run } = useRequest()
const isDefaultUser = computed(() => scope.value === 'user-default')
const isUser = computed(() => scope.value === 'users' || isDefaultUser.value)
const policyScope = computed(() => (isDefaultUser.value ? 'users' : scope.value))
const isModel = computed(() => scope.value === 'models')
const fixedTarget = computed(() => scope.value === 'platform' || isDefaultUser.value)
const selectedTarget = computed(() => (fixedTarget.value ? 'default' : target.value.trim()))
const consumedTokens = computed(
  () => (usage.value?.known_tokens ?? 0) + (usage.value?.held_tokens ?? 0),
)
const userLimits = computed(() => usage.value?.user_limits ?? savedPolicy.value)
const remainingTokens = computed(() =>
  isUser.value && usage.value && Number.isInteger(userLimits.value?.daily_tokens)
    ? Math.max(0, userLimits.value.daily_tokens - consumedTokens.value)
    : null,
)
const remainingRequests = computed(() =>
  isUser.value &&
  Number.isInteger(usage.value?.active_requests) &&
  Number.isInteger(userLimits.value?.daily_requests)
    ? Math.max(0, userLimits.value.daily_requests - usage.value.active_requests)
    : null,
)
const tokenWarning = computed(
  () =>
    remainingTokens.value != null &&
    consumedTokens.value * 100 >= userLimits.value.daily_tokens * 80,
)

const quotaPercent = computed(() => {
  if (!usage.value) return 0
  if (isUser.value && userLimits.value?.daily_tokens > 0) {
    return Math.min(100, Math.round((consumedTokens.value / userLimits.value.daily_tokens) * 100))
  }
  if (!isUser.value && savedPolicy.value?.daily_minor > 0) {
    const used = (usage.value.matched_statement_minor ?? 0) + (usage.value.held_minor ?? 0)
    return Math.min(100, Math.round((used / savedPolicy.value.daily_minor) * 100))
  }
  return 0
})

const quotaTone = computed(() => {
  if (
    usage.value?.statement_exceeded ||
    usage.value?.unverified_requests > 0 ||
    form.value?.paused ||
    userLimits.value?.paused ||
    remainingTokens.value === 0 ||
    remainingRequests.value === 0
  )
    return 'danger'
  if (usage.value?.warning || tokenWarning.value || quotaPercent.value >= 80) return 'warn'
  return 'ok'
})

function reset() {
  form.value = null
  savedPolicy.value = null
  usage.value = null
  usageError.value = ''
  clear()
}

function selectScope(next) {
  if (scope.value === next || busy.value) return
  scope.value = next
  reset()
}

async function readUsage() {
  usageError.value = ''
  if (isDefaultUser.value) return
  try {
    usage.value = await api.value.usage(policyScope.value, selectedTarget.value)
  } catch (cause) {
    usage.value = null
    usageError.value = `${usageTitle.value}读取失败。${errorMessage(cause)}`
  }
}

async function load() {
  reset()
  await run(async () => {
    const configured = await api.value.policy(policyScope.value, selectedTarget.value)
    savedPolicy.value = configured
    if (isUser.value) {
      form.value = {
        daily_tokens: configured?.daily_tokens ?? '',
        daily_requests: configured?.daily_requests ?? '',
        paused: configured?.paused ?? false,
      }
    } else {
      form.value = {
        currency: configured?.currency ?? '',
        daily_minor: configured?.daily_minor ?? '',
        warning_percent: configured?.warning_percent ?? '',
        paused: configured?.paused ?? false,
      }
      if (isModel.value) form.value.max_request_minor = configured?.max_request_minor ?? ''
    }
    await readUsage()
  })
}

async function save() {
  if (
    isModel.value &&
    (!Number.isSafeInteger(form.value.max_request_minor) ||
      form.value.max_request_minor < 1 ||
      form.value.max_request_minor > 1_000_000_000)
  ) {
    error.value = '模型单次成本上限须为 1 至 1,000,000,000 之间的整数（最小货币单位）。'
    return
  }
  await run(
    async () => {
      const payload = { ...form.value }
      if (isUser.value && payload.daily_requests === '') delete payload.daily_requests
      const updated = await api.value.save(policyScope.value, selectedTarget.value, payload)
      savedPolicy.value = updated
      form.value = { ...form.value, ...updated }
      await readUsage()
    },
    { message: supplier.value ? '供应商支出策略已保存。' : '免费 AI 策略已保存。' },
  )
}
</script>

<template>
  <section aria-labelledby="free-ai-policy-title">
    <div class="ai-section-head">
      <h2 id="free-ai-policy-title">{{ policyTitle }}</h2>
      <div class="ai-scope-pills" role="group" aria-label="快捷切换范围">
        <button
          v-for="item in scopes"
          :key="item.value"
          type="button"
          class="ai-scope-btn"
          :class="{ active: scope === item.value }"
          :disabled="busy"
          @click="selectScope(item.value)"
        >
          {{ item.label }}
        </button>
      </div>
    </div>

    <AiFeedback :busy="busy" :error="error" :success="success" />
    <p v-if="supplier" class="ai-note">
      首次保存即启用额度扣减模式的供应商预算。请配齐平台、渠道和模型的同币种预算；未知成本保留至账单核对。用户额度与免费模式预算分别计算。
    </p>

    <form class="ai-filters" @submit.prevent="load">
      <label
        >策略范围
        <select v-model="scope" aria-label="策略范围" :disabled="busy" @change="reset">
          <option value="platform">平台</option>
          <option v-if="!supplier" value="user-default">用户默认额度</option>
          <option v-if="!supplier" value="users">用户</option>
          <option value="providers">供应商渠道</option>
          <option value="models">模型</option>
        </select>
      </label>
      <label v-if="!fixedTarget"
        >对象 ID
        <input
          v-model="target"
          required
          :disabled="busy"
          placeholder="输入对应数字/UUID 标识"
          @input="reset"
        />
      </label>
      <button type="submit" class="btn btn-primary btn-sm" :disabled="busy">读取策略</button>
    </form>

    <div v-if="form" class="ai-split-grid">
      <section v-if="!isDefaultUser" :aria-label="usageTitle" class="ai-glass-card">
        <div class="ai-section-head">
          <h3><Coins :size="16" aria-hidden="true" /> {{ usageTitle }}</h3>
          <button
            type="button"
            class="btn btn-outline btn-sm"
            :disabled="busy"
            @click="run(readUsage)"
          >
            <RefreshCw :size="14" /> 刷新用量
          </button>
        </div>
        <p v-if="usageError" class="ai-error" role="alert">{{ usageError }}</p>
        <template v-if="usage">
          <p v-if="usage.statement_exceeded" class="ai-error" role="alert">
            <ShieldAlert :size="15" aria-hidden="true" /> 供应商账单超出单次成本上限，当前 UTC
            日后续{{ supplier ? '额度扣减' : '免费' }}调用已暂停。
          </p>
          <p v-if="supplier && usage.unverified_requests" class="ai-error" role="alert">
            有 {{ usage.unverified_requests }} 条旧请求成本或币种待核，预算金额暂不能确认。
          </p>
          <p v-if="usage.warning === true" class="ai-notice" role="alert">
            已达到预算预警阈值。请核对已匹配金额和未结预留。
          </p>
          <p v-if="tokenWarning" class="ai-notice" role="alert">
            {{
              remainingTokens === 0
                ? '每日 Token 额度已耗尽。'
                : '已使用或预留至少 80% 的每日 Token 额度。'
            }}
          </p>

          <div class="ai-quota-box">
            <div class="ai-quota-head">
              <span>今日消耗进度</span>
              <span class="ai-chip" :data-active="quotaTone === 'ok'" :data-tone="quotaTone">
                {{
                  quotaTone === 'danger'
                    ? '超限 / 暂停'
                    : quotaTone === 'warn'
                      ? '接近阈值'
                      : '运行正常'
                }}
                · {{ quotaPercent }}%
              </span>
            </div>
            <div class="ai-quota-meter">
              <span
                class="ai-quota-fill"
                :class="'tone-' + quotaTone"
                :style="{ width: quotaPercent + '%' }"
              ></span>
            </div>
          </div>

          <dl class="ai-details">
            <dt>统计日期（UTC）</dt>
            <dd>{{ usage.day }}</dd>
            <template v-if="!supplier"
              ><dt>已核实 Token</dt>
              <dd>{{ number(usage.known_tokens) }}</dd>
              <dt>预留 Token</dt>
              <dd>{{ number(usage.held_tokens) }}</dd>
            </template>
            <template v-if="remainingTokens != null"
              ><dt>可用 Token</dt>
              <dd>{{ number(remainingTokens) }}</dd></template
            >
            <template v-if="remainingRequests != null">
              <dt>剩余调用次数</dt>
              <dd>{{ number(remainingRequests) }}</dd>
            </template>
            <dt>待匹配账单</dt>
            <dd>{{ number(usage.awaiting_statement) }}</dd>
            <template v-if="!isUser">
              <dt>已匹配实际金额</dt>
              <dd>{{ money(usage.matched_statement_minor, usage.currency, '待核') }}</dd>
              <dt>未结成本预留</dt>
              <dd>{{ money(usage.held_minor, usage.currency) }}</dd>
            </template>
          </dl>
        </template>
      </section>

      <div class="ai-glass-card">
        <div class="ai-section-head">
          <h3><Sliders :size="16" aria-hidden="true" /> 策略参数配置</h3>
        </div>
        <form class="ai-form" @submit.prevent="save">
          <div class="ai-rate-fields">
            <template v-if="isUser">
              <label
                >每日 Token 限额
                <input
                  v-model.number="form.daily_tokens"
                  type="number"
                  min="0"
                  max="100000000"
                  required
                  :disabled="busy"
                />
              </label>
              <label
                >每日调用次数
                <input
                  v-model.number="form.daily_requests"
                  type="number"
                  min="0"
                  max="100000000"
                  :placeholder="isDefaultUser ? '可选' : '留空沿用默认次数'"
                  :disabled="busy"
                />
              </label>
            </template>
            <template v-else>
              <label
                >币种<input
                  v-model.trim="form.currency"
                  pattern="[A-Z]{3}"
                  maxlength="3"
                  placeholder="CNY"
                  required
                  :disabled="busy"
              /></label>
              <label
                >每日预算<input
                  v-model.number="form.daily_minor"
                  type="number"
                  min="0"
                  max="1000000000"
                  required
                  :disabled="busy"
              /></label>
              <label
                >预警阈值（%）<input
                  v-model.number="form.warning_percent"
                  type="number"
                  min="1"
                  max="100"
                  required
                  :disabled="busy"
              /></label>
              <label v-if="isModel"
                >模型单次成本上限<input
                  v-model.number="form.max_request_minor"
                  name="max_request_minor"
                  type="number"
                  min="1"
                  max="1000000000"
                  step="1"
                  required
                  :disabled="busy"
              /></label>
            </template>
          </div>
          <label class="ai-checkbox ai-pause-toggle">
            <input v-model="form.paused" type="checkbox" :disabled="busy" /> 暂停新调用
          </label>
          <div class="ai-actions ai-dialog-actions">
            <button type="submit" class="btn btn-primary btn-sm" :disabled="busy">保存策略</button>
          </div>
        </form>
      </div>
    </div>

    <p v-else class="ai-empty">请选择策略范围并点击「读取策略」，以查看今日预算遥测与参数设置。</p>
    <p class="ai-note ai-footnote">
      提示：预算按 UTC
      日统计，金额使用币种最小单位（如人民币分）；未匹配账单前保留预留额度，匹配后替换为实际金额。
    </p>
  </section>
</template>
