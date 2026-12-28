<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { Plus, RefreshCw } from 'lucide-vue-next'
import { aiAdminApi } from '../../features/ai/api/aiAdmin'
import AiDialog from './AiDialog.vue'
import AiFeedback from './AiFeedback.vue'
import AiPager from './AiPager.vue'
import { matches, useLocalPage, useRequest } from './state'

const emit = defineEmits(['navigate'])
const protocols = { openai_compatible: 'OpenAI 兼容', anthropic: 'Anthropic' }
const requestProfiles = {
  standard: '默认（max_tokens）',
  completion_tokens: 'max_completion_tokens',
  completion_tokens_no_thinking: 'max_completion_tokens + 普通文本关闭默认思考',
}
const defaults = { requests_per_minute: 0, failure_threshold: 0, cooldown_seconds: 60 }
const items = ref(null)
const query = ref('')
const status = ref('')
const form = ref(null)
const dialog = ref('')
const target = ref(null)
const discovered = ref(null)
const connectionTest = ref(null)
const { busy, error, success, clear, run } = useRequest()
const filtered = computed(() =>
  (items.value ?? []).filter(
    (item) =>
      (!status.value || String(item.enabled) === status.value) &&
      matches(query.value, [item.name, item.base_url, protocols[item.protocol]]),
  ),
)
const { currentPage, totalPages, rows, move, reset } = useLocalPage(filtered)
watch([query, status], reset)
const needsKey = computed(
  () =>
    dialog.value !== 'edit' ||
    form.value.protocol !== target.value.protocol ||
    form.value.base_url.trim() !== target.value.base_url,
)

async function load() {
  await run(async () => {
    items.value = (await aiAdminApi.connections()).items
  })
}
onMounted(load)

function open(mode, item = null) {
  clear()
  target.value = item
  form.value = {
    name: item?.name ?? '',
    protocol: item?.protocol ?? 'openai_compatible',
    base_url: item?.base_url ?? '',
    request_profile: item?.request_profile ?? 'standard',
    api_key: '',
    limits: { ...defaults, ...item?.traffic_policy },
  }
  dialog.value = mode
}

function close() {
  dialog.value = ''
  form.value = null
  target.value = null
  error.value = ''
}

function replace(item) {
  const current = items.value ?? []
  items.value = current.some(({ id }) => id === item.id)
    ? current.map((row) => (row.id === item.id ? item : row))
    : [item, ...current]
}

async function save() {
  const input = form.value
  const mode = dialog.value
  const item = target.value
  const key = input.api_key.trim()
  const body = {
    name: input.name.trim(),
    protocol: input.protocol,
    base_url: input.base_url.trim(),
  }
  if (!key && needsKey.value) {
    error.value = '请填写对应的 API Key。'
    return
  }
  if (mode !== 'rotate') {
    if (!body.name) {
      error.value = '请填写服务商名称。'
      return
    }
    let url
    try {
      url = new URL(body.base_url)
    } catch {
      /* Invalid absolute URL. */
    }
    if (
      !url ||
      url.protocol !== 'https:' ||
      url.username ||
      url.password ||
      url.search ||
      url.hash
    ) {
      error.value = '请输入 HTTPS API 前缀，地址中不能包含凭据、查询参数或片段。'
      return
    }
  }
  const profile = input.protocol === 'openai_compatible' ? input.request_profile : 'standard'
  const profileChanged = profile !== (item?.request_profile ?? 'standard')
  if (profile !== 'standard' || profileChanged) body.request_profile = profile
  if (
    mode !== 'rotate' &&
    Object.keys(defaults).some(
      (name) => input.limits[name] !== (item?.traffic_policy?.[name] ?? defaults[name]),
    )
  ) {
    body.traffic_policy = { ...input.limits }
  }
  if (key) body.api_key = key
  await run(
    async () => {
      if (mode === 'create') replace(await aiAdminApi.createConnection({ ...body, enabled: true }))
      if (mode === 'edit') replace(await aiAdminApi.updateConnection(item.id, body))
      if (mode === 'rotate') replace(await aiAdminApi.rotateKey(item.id, key))
      close()
    },
    {
      secret: Boolean(key),
      confirm:
        mode === 'edit' && profileChanged
          ? '变更请求兼容配置将使此渠道的模型重新探测，已发布模型退回草稿。确认保存？'
          : undefined,
      message: mode === 'rotate' ? '密钥已轮换。' : '渠道已保存。',
    },
  )
  input.api_key = ''
}

async function setEnabled(item) {
  const action = item.enabled ? '停用' : '启用'
  await run(
    async () => {
      replace(await aiAdminApi.updateConnection(item.id, { enabled: !item.enabled }))
    },
    {
      confirm: item.enabled
        ? `确认停用「${item.name}」？该渠道的模型将从用户目录移除。`
        : undefined,
      danger: item.enabled,
      message: `渠道已${action}。`,
    },
  )
}

async function removeConnection(item) {
  await run(
    async () => {
      await aiAdminApi.deleteConnection(item.id)
      items.value = items.value.filter((row) => row.id !== item.id)
      if (connectionTest.value?.id === item.id) connectionTest.value = null
      if (discovered.value?.id === item.id) discovered.value = null
    },
    {
      danger: true,
      confirm:
        '确认删除「' +
        item.name +
        '」？将清除密钥、下架所有关联模型并移除路由。此操作无法撤销，历史账单和审计记录会保留。',
      message: '渠道已删除。',
    },
  )
}

async function checkConnection(item) {
  connectionTest.value = null
  await run(
    async () => {
      const result = await aiAdminApi.testConnection(item.id)
      connectionTest.value = { id: item.id, name: item.name, ...result }
    },
    { message: '渠道连接测试通过。' },
  )
}

async function discover(item) {
  discovered.value = null
  await run(
    async () => {
      const result = await aiAdminApi.discover(item.id)
      discovered.value = { id: item.id, count: result.items.length }
    },
    { message: '模型发现请求已完成。' },
  )
}
</script>

<template>
  <section aria-labelledby="ai-connections-title">
    <div class="ai-section-head">
      <h2 id="ai-connections-title">渠道与密钥</h2>
      <div class="ai-actions">
        <button class="btn btn-outline btn-sm" :disabled="busy" @click="load">
          <RefreshCw :size="16" /> 刷新
        </button>
        <button class="btn btn-primary btn-sm" :disabled="busy" @click="open('create')">
          <Plus :size="16" /> 添加服务商
        </button>
      </div>
    </div>
    <AiFeedback :busy="busy" :error="dialog ? '' : error" :success="success" />
    <div v-if="connectionTest" class="ai-notice">
      <span class="ai-chip" data-active="true">已连通</span>
      <span
        >「{{ connectionTest.name }}」目录可读取 · 返回
        {{ connectionTest.catalog_count }} 个模型</span
      >
    </div>
    <div v-if="discovered" class="ai-notice">
      本次发现返回 {{ discovered.count }} 个模型。
      <button class="ai-link" @click="emit('navigate', 'models', discovered.id)">
        前往模型与发布
      </button>
    </div>
    <template v-if="items">
      <div class="ai-filters">
        <label
          >搜索渠道<input v-model="query" type="search" placeholder="名称、协议或 API 地址"
        /></label>
        <label
          >渠道状态<select v-model="status">
            <option value="">全部</option>
            <option value="true">启用</option>
            <option value="false">停用</option>
          </select></label
        >
      </div>
      <div v-if="rows.length" class="ai-table-wrap" tabindex="0" aria-label="渠道表格，可横向滚动">
        <table class="ai-table">
          <thead>
            <tr>
              <th scope="col">服务商</th>
              <th scope="col">API 前缀</th>
              <th scope="col">密钥</th>
              <th scope="col">状态</th>
              <th scope="col">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in rows" :key="item.id">
              <td>
                <strong>{{ item.name }}</strong><small>{{
                  protocols[item.protocol] ?? item.protocol
                }}</small>
                <small v-if="item.request_profile && item.request_profile !== 'standard'">
                  {{ requestProfiles[item.request_profile] ?? '未知兼容配置' }}
                </small>
              </td>
              <td class="ai-break">{{ item.base_url }}</td>
              <td>{{ item.key_configured ? '已配置 · ••••••••' : '未配置' }}</td>
              <td>
                <span class="ai-chip" :data-active="item.enabled">{{
                  item.enabled ? '启用' : '停用'
                }}</span>
                <small v-if="item.traffic && item.enabled">
                  <template v-if="item.traffic.circuit === 'open'"
                    >熔断中 · 剩余 {{ item.traffic.remaining_seconds }} 秒</template
                  >
                  <template v-else-if="item.traffic.circuit === 'half_open'"
                    >冷却结束 · 等待试发</template
                  >
                  <template v-else-if="item.traffic.rate_limited">本分钟已限流</template>
                  <template v-else-if="item.traffic_policy?.failure_threshold"
                    >连续异常 {{ item.traffic.failures }} 次</template
                  >
                </small>
                <small v-if="item.traffic_policy?.requests_per_minute"
                  >本分钟 {{ item.traffic?.minute_requests ?? 0 }} /
                  {{ item.traffic_policy.requests_per_minute }}</small
                >
              </td>
              <td>
                <div class="ai-actions">
                  <button class="ai-link" :disabled="busy" @click="open('edit', item)">编辑</button>
                  <button class="ai-link" :disabled="busy" @click="open('rotate', item)">
                    轮换密钥
                  </button>
                  <button
                    class="ai-link"
                    :disabled="busy || !item.enabled || !item.key_configured"
                    @click="checkConnection(item)"
                  >
                    测试连接
                  </button>
                  <button
                    class="ai-link"
                    :disabled="busy || !item.enabled || !item.key_configured"
                    @click="discover(item)"
                  >
                    发现模型
                  </button>
                  <button
                    class="ai-link"
                    :disabled="busy"
                    @click="emit('navigate', 'usage', item.id)"
                  >
                    账单
                  </button>
                  <button class="ai-link" :disabled="busy" @click="setEnabled(item)">
                    {{ item.enabled ? '停用' : '启用' }}
                  </button>
                  <button class="ai-link" :disabled="busy" @click="removeConnection(item)">
                    删除渠道
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="ai-empty">
        {{ items.length ? '没有符合条件的渠道。' : '尚未配置服务商。' }}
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
      提示：发现模型会使用已保存密钥请求供应商目录；密钥只保存在服务端。
    </p>

    <AiDialog
      v-if="dialog"
      :title="{ create: '添加服务商', edit: '编辑服务商', rotate: '轮换密钥' }[dialog]"
      :busy="busy"
      :error="error"
      @dismiss="close"
    >
      <form class="ai-form" @submit.prevent="save">
        <template v-if="dialog !== 'rotate'">
          <label>服务商名称<input v-model="form.name" required /></label>
          <label
            >协议<select v-model="form.protocol">
              <option v-for="(label, value) in protocols" :key="value" :value="value">
                {{ label }}
              </option>
            </select></label
          >
          <label
            >Base URL<input
              v-model="form.base_url"
              type="url"
              placeholder="https://api.example.com/v1"
              aria-describedby="ai-base-url-hint"
              required
          /></label>
          <label v-if="form.protocol === 'openai_compatible'">
            请求兼容配置
            <select v-model="form.request_profile" name="request-profile">
              <option v-for="(label, value) in requestProfiles" :key="value" :value="value">
                {{ label }}
              </option>
            </select>
          </label>
          <p v-if="form.protocol === 'openai_compatible'" class="ai-note">
            按供应商文档选择，不确定时保留默认。修改后需要重新验证模型；不会提高 Token 限制。
          </p>
          <details>
            <summary>限流与熔断</summary>
            <p class="ai-note">
              用户生成和管理员探测共用渠道限额。每分钟请求数或连续异常次数填 0
              可分别关闭限制。冷却结束后只允许一个请求试发。
            </p>
            <label
              >每分钟请求数<input
                v-model.number="form.limits.requests_per_minute"
                type="number"
                name="channel-rpm"
                min="0"
                max="1000000"
                required
            /></label>
            <label
              >连续异常次数<input
                v-model.number="form.limits.failure_threshold"
                type="number"
                name="channel-failures"
                min="0"
                max="100"
                required
            /></label>
            <label
              >冷却秒数<input
                v-model.number="form.limits.cooldown_seconds"
                type="number"
                name="channel-cooldown"
                min="1"
                max="86400"
                required
            /></label>
          </details>
          <p id="ai-base-url-hint" class="ai-note">
            填写供应商公布的 HTTPS API 前缀，通常以 /v1 结尾，网关会自动追加模型目录等接口路径。
          </p>
        </template>
        <p v-else class="ai-note">
          保存后，「{{
            target.name
          }}」将使用新密钥。该渠道已发布的模型会退回草稿，已有能力验证和关联默认、备用路由会被清除。
        </p>
        <label
          >API Key<input
            v-model="form.api_key"
            type="password"
            autocomplete="new-password"
            :required="needsKey"
        /></label>
        <p v-if="!needsKey" class="ai-note">留空继续使用现有密钥。</p>
        <div class="ai-actions ai-dialog-actions">
          <button type="button" class="btn btn-outline btn-sm" :disabled="busy" @click="close">
            取消
          </button>
          <button class="btn btn-primary btn-sm" :disabled="busy">
            {{ busy ? '正在保存…' : dialog === 'rotate' ? '确认轮换' : '保存' }}
          </button>
        </div>
      </form>
    </AiDialog>
  </section>
</template>
