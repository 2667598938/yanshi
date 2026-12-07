<script setup>
import { computed, ref } from 'vue'
import { aiAdminApi } from '../../api/aiAdmin'
import AiFeedback from './AiFeedback.vue'
import { errorMessage, money, number, useRequest } from './state'

const scope = ref('platform')
const target = ref('')
const form = ref(null)
const savedPolicy = ref(null)
const usage = ref(null)
const usageError = ref('')
const { busy, error, success, clear, run } = useRequest()
const isUser = computed(() => scope.value === 'users')
const isModel = computed(() => scope.value === 'models')
const selectedTarget = computed(() => scope.value === 'platform' ? 'default' : target.value.trim())
const consumedTokens = computed(() => usage.value?.known_tokens + usage.value?.held_tokens)
const remainingTokens = computed(() => isUser.value && usage.value && Number.isInteger(savedPolicy.value?.daily_tokens)
  ? Math.max(0, savedPolicy.value.daily_tokens - consumedTokens.value) : null)
const tokenWarning = computed(() => remainingTokens.value != null
  && consumedTokens.value * 100 >= savedPolicy.value.daily_tokens * 80)

function reset() {
  form.value = null
  savedPolicy.value = null
  usage.value = null
  usageError.value = ''
  clear()
}

async function readUsage() {
  usageError.value = ''
  try {
    usage.value = await aiAdminApi.freeAIUsage(scope.value, selectedTarget.value)
  } catch (cause) {
    usage.value = null
    usageError.value = `免费用量读取失败。${errorMessage(cause)}`
  }
}

async function load() {
  reset()
  await run(async () => {
    const configured = await aiAdminApi.freeAIPolicy(scope.value, selectedTarget.value)
    savedPolicy.value = configured
    if (isUser.value) {
      form.value = { daily_tokens: configured?.daily_tokens ?? '', paused: configured?.paused ?? false }
    } else {
      form.value = {
        currency: configured?.currency ?? '', daily_minor: configured?.daily_minor ?? '',
        warning_percent: configured?.warning_percent ?? '', paused: configured?.paused ?? false,
      }
      if (isModel.value) form.value.max_request_minor = configured?.max_request_minor ?? ''
    }
    await readUsage()
  })
}

async function save() {
  if (isModel.value && (!Number.isSafeInteger(form.value.max_request_minor)
      || form.value.max_request_minor < 1 || form.value.max_request_minor > 1_000_000_000)) {
    error.value = '模型单次成本上限须为 1 至 1,000,000,000 之间的整数（最小货币单位）。'
    return
  }
  await run(async () => {
    const updated = await aiAdminApi.saveFreeAIPolicy(scope.value, selectedTarget.value, form.value)
    savedPolicy.value = updated
    form.value = { ...form.value, ...updated }
    await readUsage()
  }, { message: '免费 AI 策略已保存。' })
}
</script>

<template>
  <section aria-labelledby="free-ai-policy-title">
    <h2 id="free-ai-policy-title">免费额度与预算</h2>
    <p>设置用户每日额度，或管理平台、供应商渠道和模型预算。</p>
    <p>预算按 UTC 日配置，金额使用币种的最小单位，例如人民币分。</p>
    <AiFeedback :busy="busy" :error="error" :success="success" />
    <form class="ai-form" @submit.prevent="load">
      <label>策略范围
        <select v-model="scope" :disabled="busy" @change="reset">
          <option value="platform">平台</option>
          <option value="users">用户</option>
          <option value="providers">供应商渠道</option>
          <option value="models">模型</option>
        </select>
      </label>
      <label v-if="scope !== 'platform'">对象 ID
        <input v-model="target" required :disabled="busy" @input="reset" />
      </label>
      <button type="submit" class="btn btn-outline" :disabled="busy">读取策略</button>
    </form>
    <form v-if="form" class="ai-form" @submit.prevent="save">
      <template v-if="isUser">
        <label>每日 Token 限额<input v-model.number="form.daily_tokens" type="number" min="0" max="100000000" required :disabled="busy" /></label>
      </template>
      <template v-else>
        <label>币种<input v-model.trim="form.currency" pattern="[A-Z]{3}" maxlength="3" required :disabled="busy" /></label>
        <label>每日预算<input v-model.number="form.daily_minor" type="number" min="0" max="1000000000" required :disabled="busy" /></label>
        <label>预警阈值（%）<input v-model.number="form.warning_percent" type="number" min="1" max="100" required :disabled="busy" /></label>
        <label v-if="isModel">模型单次成本上限<input v-model.number="form.max_request_minor" name="max_request_minor" type="number" min="1" max="1000000000" step="1" required :disabled="busy" /></label>
      </template>
      <label><input v-model="form.paused" type="checkbox" :disabled="busy" /> 暂停新调用</label>
      <button type="submit" class="btn" :disabled="busy">保存策略</button>
    </form>
    <section v-if="form" aria-label="免费用量">
      <div class="ai-section-head">
        <h3>免费用量</h3>
        <button type="button" class="btn btn-outline" :disabled="busy" @click="run(readUsage)">刷新用量</button>
      </div>
      <p v-if="usageError" class="ai-error" role="alert">{{ usageError }}</p>
      <template v-if="usage">
        <p v-if="usage.statement_exceeded" class="ai-notice" role="alert">供应商账单超出单次成本上限，当前 UTC 日后续免费调用已暂停。</p>
        <p v-if="usage.warning === true" class="ai-notice" role="alert">已达到预算预警阈值。请核对已匹配金额和未结预留。</p>
        <p v-if="tokenWarning" class="ai-notice" role="alert">{{ remainingTokens === 0 ? '每日 Token 额度已耗尽。' : '已使用或预留至少 80% 的每日 Token 额度。' }}</p>
        <dl class="ai-details">
          <dt>统计日期（UTC）</dt><dd>{{ usage.day }}</dd>
          <dt>已核实 Token</dt><dd>{{ number(usage.known_tokens) }}</dd>
          <dt>预留 Token</dt><dd>{{ number(usage.held_tokens) }}</dd>
          <template v-if="remainingTokens != null"><dt>可用 Token</dt><dd>{{ number(remainingTokens) }}</dd></template>
          <dt>待匹配账单</dt><dd>{{ number(usage.awaiting_statement) }}</dd>
          <template v-if="!isUser">
            <dt>已匹配实际金额</dt><dd>{{ money(usage.matched_statement_minor, usage.currency, '待核') }}</dd>
            <dt>未结成本预留</dt><dd>{{ money(usage.held_minor, usage.currency) }}</dd>
          </template>
        </dl>
        <p v-if="!isUser" class="ai-note">未匹配的调用继续保留成本预留，匹配后由实际金额替换预留。</p>
      </template>
    </section>
  </section>
</template>
