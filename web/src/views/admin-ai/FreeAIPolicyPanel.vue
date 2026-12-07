<script setup>
import { computed, ref } from 'vue'
import { aiAdminApi } from '../../api/aiAdmin'
import AiFeedback from './AiFeedback.vue'
import { useRequest } from './state'

const scope = ref('platform')
const target = ref('')
const form = ref(null)
const { busy, error, success, clear, run } = useRequest()
const isUser = computed(() => scope.value === 'users')
const selectedTarget = computed(() => scope.value === 'platform' ? 'default' : target.value.trim())

function reset() {
  form.value = null
  clear()
}

async function load() {
  reset()
  await run(async () => {
    const configured = await aiAdminApi.freeAIPolicy(scope.value, selectedTarget.value)
    form.value = configured ?? (isUser.value
      ? { daily_requests: '', daily_tokens: '', paused: false }
      : { currency: '', daily_minor: '', warning_percent: '', paused: false })
  })
}

async function save() {
  await run(async () => {
    form.value = await aiAdminApi.saveFreeAIPolicy(scope.value, selectedTarget.value, form.value)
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
        <label>每日调用次数<input v-model.number="form.daily_requests" type="number" min="0" max="100000" required :disabled="busy" /></label>
        <label>每日 Token 限额<input v-model.number="form.daily_tokens" type="number" min="0" max="100000000" required :disabled="busy" /></label>
      </template>
      <template v-else>
        <label>币种<input v-model.trim="form.currency" pattern="[A-Z]{3}" maxlength="3" required :disabled="busy" /></label>
        <label>每日预算<input v-model.number="form.daily_minor" type="number" min="0" max="1000000000" required :disabled="busy" /></label>
        <label>预警阈值（%）<input v-model.number="form.warning_percent" type="number" min="1" max="100" required :disabled="busy" /></label>
      </template>
      <label><input v-model="form.paused" type="checkbox" :disabled="busy" /> 暂停新调用</label>
      <button type="submit" class="btn" :disabled="busy">保存策略</button>
    </form>
  </section>
</template>
