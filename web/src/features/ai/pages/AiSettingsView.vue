<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowLeft,
  KeyRound,
  RefreshCw,
  Save,
  Trash2,
  Crown,
  ChevronRight,
  ChevronDown,
} from 'lucide-vue-next'
import { aiApi } from '../../../api'
import { useAuthStore } from '../../account/stores/auth'
import { useToast } from '../../../shared/composables/useToast'
import { askConfirm } from '../../../shared/composables/useConfirm'

const router = useRouter()
const auth = useAuthStore()
const { toast } = useToast()

// 单一数据源：新增服务商只加一行。base / model 与后端 server/app/modules/ai/services/ai.py
// 的 PROVIDERS 表逐项对齐（17 家，含 2026-12-01 W1 按官方文档核实的 7 家新增），
// 不要凭印象加新服务商。
const PROVIDERS = [
  {
    id: 'deepseek',
    label: 'DeepSeek',
    base: 'https://api.deepseek.com/v1',
    model: 'deepseek-chat',
    tools: true,
    images: false,
  },
  {
    id: 'moonshot',
    label: 'Kimi',
    base: 'https://api.moonshot.cn/v1',
    model: 'moonshot-v1-8k',
    tools: true,
    images: false,
  },
  {
    id: 'zhipu',
    label: '智谱 GLM',
    base: 'https://open.bigmodel.cn/api/paas/v4',
    model: 'glm-4-flash',
    tools: true,
    images: true,
  },
  {
    id: 'siliconflow',
    label: '硅基流动',
    base: 'https://api.siliconflow.cn/v1',
    model: 'Qwen/Qwen2.5-7B-Instruct',
    tools: true,
    images: false,
  },
  {
    id: 'openai',
    label: 'OpenAI',
    base: 'https://api.openai.com/v1',
    model: 'gpt-4o-mini',
    tools: true,
    images: true,
  },
  {
    id: 'claude',
    label: 'Claude',
    base: 'https://api.anthropic.com',
    model: 'claude-sonnet-4-5',
    tools: false,
    images: true,
    note: '仅对话可用，暂不支持工具调用',
  },
  {
    id: 'gemini',
    label: 'Gemini',
    base: 'https://generativelanguage.googleapis.com/v1beta/openai',
    model: 'gemini-2.5-flash',
    tools: true,
    images: true,
  },
  {
    id: 'qwen',
    label: '通义千问 Qwen',
    base: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
    model: 'qwen-plus',
    tools: true,
    images: true,
  },
  {
    id: 'doubao',
    label: '豆包',
    base: 'https://ark.cn-beijing.volces.com/api/v3',
    model: '',
    tools: true,
    images: true,
    note: '模型为火山方舟 Endpoint ID，请展开下方修改模型',
  },
  {
    id: 'qianfan',
    label: '文心一言（千帆）',
    base: 'https://qianfan.baidubce.com/v2',
    model: 'ernie-5.1',
    tools: true,
    images: false,
    note: '用新版 API Key（bce-v3/ALTAK-…），旧版 v1 OAuth 已废弃',
  },
  {
    id: 'spark',
    label: '讯飞星火',
    base: 'https://maas-api.cn-huabei-1.xf-yun.com/v2',
    model: 'spark-x2.6',
    tools: true,
    images: false,
    note: '用星辰 MaaS API Key',
  },
  {
    id: 'baichuan',
    label: '百川智能',
    base: 'https://api.baichuan-ai.com/v1',
    model: 'Baichuan4-Turbo',
    tools: true,
    images: false,
  },
  {
    id: 'minimax',
    label: 'MiniMax',
    base: 'https://api.minimaxi.com/v1',
    model: 'MiniMax-M3.1-Flash',
    tools: true,
    images: true,
    note: '大陆账号默认地址；国际账号用 api.minimax.io/v1，可展开修改',
  },
  {
    id: 'stepfun',
    label: '阶跃星辰',
    base: 'https://api.stepfun.com/v1',
    model: 'step-5-preview',
    tools: true,
    images: true,
  },
  {
    id: 'hunyuan',
    label: '腾讯混元',
    base: 'https://api.hunyuan.cloud.tencent.com/v1',
    model: 'hunyuan-turbos-latest',
    tools: true,
    images: false,
    note: '用 TokenHub API Key，不是 CAM SecretId/SK',
  },
  {
    id: 'yi',
    label: '零一万物 Yi',
    base: 'https://api.lingyiwanwu.com/v1',
    model: 'yi-lightning',
    tools: true,
    images: false,
    note: '官方文档页未直接拉取到，模型名如遇 404 请先核对',
  },
  {
    id: 'custom',
    label: '自定义',
    base: '',
    model: '',
    tools: true,
    images: true,
    note: '默认放开工具与图片能力；请填写 OpenAI 兼容的服务地址与模型，如 OneAPI、Ollama、vLLM',
  },
]

const provider = ref('deepseek')
const baseUrl = ref('https://api.deepseek.com/v1')
const apiKey = ref('')
const model = ref('')
const supportsImages = ref(false)
const supportsTools = ref(false)
const status = ref(null)
const models = ref([])
const modelSearch = ref('')
const filteredModels = computed(() => {
  const q = modelSearch.value.trim().toLowerCase()
  return q ? models.value.filter((m) => m.id.toLowerCase().includes(q)) : models.value
})
const fetching = ref(false)
const saving = ref(false)
const deleting = ref(false)
const loading = ref(true)
const loadError = ref('')
const usage = ref(null)
const contextTurns = ref(10)
const fetchFailed = ref(false)
// 高级设置（服务地址与模型）默认收起：已按服务商自动配置好，不用改；
// 自定义服务商没有默认值，选中时自动展开。
const showAdvanced = ref(false)
// 能力默认按模型目录明细探测，目录没有声明时才回退到服务商缺省值。
const detectedImages = computed(() => {
  const detail = models.value.find((m) => m.id === model.value)
  if (detail && detail.supports_images != null) return detail.supports_images
  return !!currentProvider.value?.images
})
const detectedTools = computed(() => {
  const detail = models.value.find((m) => m.id === model.value)
  if (detail && detail.supports_tools != null) return detail.supports_tools
  return !!currentProvider.value?.tools
})
const showCapabilityOverride = computed(() => fetchFailed.value || provider.value === 'custom')
const modelEditable = computed(() => fetchFailed.value || models.value.length === 0)
const keyReady = computed(() => !!apiKey.value.trim() || canReuseKey.value)
const step = computed(() => (!keyReady.value ? 2 : 3))
let catalogGeneration = 0
watch(
  [provider, baseUrl, apiKey],
  () => {
    if (loading.value || saving.value) return
    catalogGeneration++
    models.value = []
    if (!currentProvider.value?.model) model.value = ''
    fetchFailed.value = false
    fetching.value = false
  },
  { flush: 'sync' },
)
// 第 2 步填好 Key 后自动拉取模型列表，不用再点“拉取列表”。
watch(apiKey, (key) => {
  if (loading.value || saving.value || deleting.value) return
  if (key.trim().length >= 8) fetchModels()
})

function applyModelCapabilities() {
  supportsImages.value = detectedImages.value
  supportsTools.value = detectedTools.value
}

async function saveContext() {
  try {
    await aiApi.preferences({ context_turns: Number(contextTurns.value) })
    toast('上下文轮数已保存')
  } catch (e) {
    toast(e.message)
  }
}

const isVip = computed(() => auth.isVip)
const canUse = ref(false)
const configured = computed(() => !!status.value?.configured)
const canReuseKey = computed(
  () =>
    configured.value &&
    provider.value === status.value.provider &&
    baseUrl.value.trim().replace(/\/+$/, '') === status.value.base_url?.replace(/\/+$/, ''),
)
const currentProvider = computed(() => PROVIDERS.find((p) => p.id === provider.value))

function pickProvider(p) {
  if (saving.value || deleting.value) return
  provider.value = p.id
  baseUrl.value = p.base || ''
  fetchFailed.value = false
  model.value = p.model || ''
  models.value = []
  apiKey.value = ''
  supportsImages.value = !!p.images
  supportsTools.value = !!p.tools
  // 自定义没有自动配置，展开高级设置让用户填地址与模型。
  showAdvanced.value = p.id === 'custom'
}

function selectModel(m) {
  model.value = m.id
  applyModelCapabilities()
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const cfg = await aiApi.enabled()
    // The server must revoke legacy API access before advertising the cutover.
    if (cfg.personal_api_enabled === false) {
      canUse.value = false
      status.value = null
      await router.replace('/ai')
      return
    }
    // P5：免费用户靠当日免费额度也能配 Key；额度用完才进引导。
    canUse.value = !!cfg.access || (cfg.free_remaining ?? 0) > 0
    status.value = await aiApi.key()
    if (!canUse.value) return
    if (status.value.configured) {
      provider.value = status.value.provider || 'deepseek'
      baseUrl.value = status.value.base_url || ''
      model.value = status.value.model || ''
      supportsImages.value = !!status.value.supports_images
      supportsTools.value = !!status.value.supports_tools
    } else {
      // 未配置时按默认服务商自动填好地址与模型，只等填 Key。
      const p = currentProvider.value
      baseUrl.value = p?.base || ''
      model.value = p?.model || ''
    }
    // 用量故障不应阻止本人已保存配置回填。
    try {
      usage.value = await aiApi.usage()
      contextTurns.value = usage.value.context_turns
    } catch (e) {
      toast(e.message || '用量暂时无法读取')
    }
  } catch (e) {
    loadError.value = e.message || '配置读取失败，请重试'
  } finally {
    loading.value = false
  }
}

async function fetchModels() {
  if (fetching.value || saving.value || deleting.value) return
  if (!apiKey.value.trim() && !canReuseKey.value) return toast('请先填写当前服务商的 API Key')
  fetching.value = true
  const generation = catalogGeneration
  const requestedProvider = provider.value,
    requestedBase = baseUrl.value,
    requestedKey = apiKey.value
  try {
    const data = await aiApi.models({
      provider: provider.value,
      base_url: baseUrl.value.trim(),
      api_key: apiKey.value.trim(),
      force_refresh: true,
    })
    if (
      generation !== catalogGeneration ||
      provider.value !== requestedProvider ||
      baseUrl.value !== requestedBase ||
      apiKey.value !== requestedKey
    )
      return
    const details = new Map((data.details || []).map((item) => [item.id, item]))
    models.value = (data.models || []).map((id) => ({ id, ...details.get(id) }))
    if (data.fallback) {
      fetchFailed.value = true
      toast(data.error?.message || '未拉取到模型列表，可手动填写模型名')
    } else {
      fetchFailed.value = false
      toast(`${data.cached ? '使用24小时缓存' : '已拉取'} ${models.value.length} 个模型`)
    }
    if (!model.value && models.value.length) model.value = models.value[0].id
    applyModelCapabilities()
  } catch (e) {
    if (
      generation !== catalogGeneration ||
      provider.value !== requestedProvider ||
      baseUrl.value !== requestedBase ||
      apiKey.value !== requestedKey
    )
      return
    fetchFailed.value = true
    toast(e.message)
  } finally {
    if (generation === catalogGeneration) fetching.value = false
  }
}

async function save() {
  if (saving.value || deleting.value) return
  if (!apiKey.value.trim() && !canReuseKey.value) return toast('请填写当前服务商的 API Key')
  if (!baseUrl.value.trim()) return toast('请填写服务商地址')
  if (!model.value.trim()) return toast('请选择或填写模型名')
  saving.value = true
  catalogGeneration++
  fetching.value = false
  try {
    status.value = await aiApi.saveKey({
      provider: provider.value,
      base_url: baseUrl.value.trim(),
      model: model.value.trim(),
      supports_images: supportsImages.value,
      supports_tools: supportsTools.value,
      ...(apiKey.value.trim() ? { api_key: apiKey.value.trim() } : {}),
    })
    apiKey.value = ''
    models.value = []
    modelSearch.value = ''
    toast('已保存，Key 已加密')
  } catch (e) {
    toast(e.message)
  } finally {
    saving.value = false
  }
}

async function removeKey() {
  if (saving.value || deleting.value) return
  if (!(await askConfirm('删除已保存的 AI Key？历史对话仍会保留。'))) return
  catalogGeneration++
  fetching.value = false
  fetchFailed.value = false
  deleting.value = true
  try {
    status.value = await aiApi.deleteKey()
    models.value = []
    model.value = currentProvider.value?.model || ''
    modelSearch.value = ''
    apiKey.value = ''
    toast('已删除')
  } catch (e) {
    toast(e.message)
  } finally {
    deleting.value = false
  }
}

onMounted(load)
</script>

<template>
  <div>
    <div class="nav">
      <button class="back" aria-label="返回" @click="router.back()">
        <ArrowLeft :size="20" />
      </button>
      <div class="nav-title">AI 设置</div>
    </div>

    <div class="page">
      <div v-if="loading" class="empty">读取中…</div>
      <div v-else-if="loadError" class="card" role="alert">
        <p>AI 配置未能读取：{{ loadError }}</p>
        <button class="btn btn-outline" @click="load">重新读取</button>
      </div>

      <div v-else-if="!canUse" class="card guide">
        <div class="guide-badge"><Crown :size="24" /></div>
        <div class="guide-title">今日免费次数已用完</div>
        <div class="guide-desc">
          今日免费 AI 次数已用完，次日北京时间零点重置；开通
          VIP（月/季/年）可继续使用，开通走兑换码或管理员发放，不会自动扣费。已保存的 Key
          可继续管理。
        </div>
        <button class="btn btn-accent btn-block" @click="router.push('/vip')">
          <Crown :size="17" />去开通 VIP
        </button>
      </div>

      <div v-if="!loading && !loadError && !canUse && configured" class="card mt16">
        <p>已保存的Key：{{ status.key_mask }} · {{ status.model }}</p>
        <p class="field-hint">调用权限到期不影响你删除自己的Key，历史会话仍保留。</p>
        <button class="btn btn-outline" :disabled="deleting" @click="removeKey">删除我的Key</button>
      </div>

      <template v-if="!loading && !loadError && canUse">
        <div v-if="usage" class="card">
          <div v-if="usage.vip_unlimited">VIP 不限量 · 今日 AI 请求 {{ usage.requests }} 次</div>
          <div v-else>
            今日 AI 请求 {{ usage.requests }} / {{ usage.daily_limit }} · 剩余 {{ usage.remaining }}
          </div>
          <div class="field-hint">
            北京时间零点重置，失败尝试计入请求预算。成功 {{ usage.succeeded }} 次，失败
            {{ usage.failed }} 次。
          </div>
          <div class="field-hint">
            服务商已报告的 Token：输入 {{ usage.prompt_tokens }} / 输出
            {{ usage.completion_tokens }}（不含未报告用量）。
          </div>
          <label class="field-label">携带历史对话轮数（0–50）</label>
          <input v-model.number="contextTurns" class="input" type="number" min="0" max="50" />
          <button class="btn btn-outline mt8" @click="saveContext">保存上下文设置</button>
        </div>
        <div class="card status-card">
          <div class="status-head">
            <span class="status-ic"><KeyRound :size="18" /></span>
            <div class="status-main">
              <div class="status-title">{{ configured ? '已配置' : '未配置' }}</div>
              <div class="status-sub">
                <template v-if="configured"
                  >{{ status.provider }} · {{ status.key_mask }} · {{ status.model }}</template
                >
                <template v-else>选一个服务商，填 Key 就能用</template>
              </div>
            </div>
          </div>
        </div>

        <div class="steps" aria-label="配置步骤">
          <span :class="{ done: step > 1, on: step === 1 }">1 选服务商</span>
          <span :class="{ done: step > 2, on: step === 2 }">2 只填 Key</span>
          <span :class="{ on: step === 3 }">3 保存即用</span>
        </div>

        <div class="section-title">服务商</div>
        <div class="provider-grid">
          <button
            v-for="p in PROVIDERS"
            :key="p.id"
            class="provider-card"
            :class="{ on: provider === p.id }"
            :disabled="saving || deleting"
            @click="pickProvider(p)"
          >
            <span class="provider-name">{{ p.label }}</span>
            <span class="provider-auto">{{
              p.model ? `默认模型 ${p.model}` : '模型按需填写'
            }}</span>
            <span v-if="configured && status.provider === p.id" class="provider-current"
              >当前使用</span
            >
          </button>
        </div>

        <div v-if="currentProvider?.note" class="field-hint provider-note">
          {{ currentProvider.note }}
        </div>

        <div class="card form-card">
          <label class="field-label"
            >API Key<span class="field-req">（{{ currentProvider?.label }}）</span></label
          >
          <input
            v-model="apiKey"
            :disabled="saving || deleting"
            class="input"
            type="password"
            autocomplete="off"
            :placeholder="canReuseKey ? `已保存 ${status.key_mask}，留空继续使用` : 'sk-...'"
          />
          <div class="field-hint">
            Key 使用 AES-256-GCM 加密存储，页面不回显明文。填好 Key 后自动拉取模型列表。
          </div>

          <div class="auto-config">
            <div class="auto-config-title">已自动配置，无需填写</div>
            <div class="auto-config-row">
              <span>服务地址</span><strong>{{ baseUrl || '未自动配置，请展开下方填写' }}</strong>
            </div>
            <div class="auto-config-row">
              <span>默认模型</span><strong>{{ model || '未自动配置，请展开下方填写' }}</strong>
            </div>
            <div class="field-hint">
              能力自动探测：{{ detectedImages ? '支持图片' : '不支持图片' }} ·
              {{ detectedTools ? '支持工具' : '不支持工具'
              }}{{ currentProvider?.id === 'claude' ? '（Claude 仅对话，暂不支持工具调用）' : '' }}
            </div>
          </div>

          <button
            type="button"
            class="advanced-toggle"
            :aria-expanded="showAdvanced"
            :disabled="saving || deleting"
            @click="showAdvanced = !showAdvanced"
          >
            修改服务地址与模型<ChevronDown :size="15" :class="{ flipped: showAdvanced }" />
          </button>
          <div v-if="showAdvanced" class="advanced">
            <label class="field-label">服务地址</label>
            <input
              v-model="baseUrl"
              :disabled="saving || deleting"
              class="input"
              placeholder="https://api.deepseek.com/v1"
            />
            <div v-if="currentProvider?.id === 'custom'" class="field-hint">
              请填写 OpenAI 兼容的服务地址，如 OneAPI、Ollama、vLLM
            </div>

            <label class="field-label">模型</label>
            <div class="model-row">
              <input
                v-model="model"
                :disabled="saving || deleting || !modelEditable"
                class="input"
                :placeholder="modelEditable ? '模型名' : '请从下方列表选择模型'"
              />
              <button
                class="btn btn-outline btn-sm"
                :disabled="fetching || saving || deleting"
                @click="fetchModels"
              >
                <RefreshCw :size="15" />{{ fetching ? '拉取中…' : '拉取列表' }}
              </button>
            </div>
            <div v-if="fetchFailed" class="field-hint">模型列表拉取失败，可手动填写模型名。</div>
            <div v-else-if="models.length" class="field-hint">模型名从列表选，不用手填。</div>
            <div v-if="models.length" class="model-filter">
              <input
                v-model="modelSearch"
                class="input"
                placeholder="搜索模型 ID"
                aria-label="搜索模型 ID"
              />
              <span class="model-count">{{ filteredModels.length }} / {{ models.length }}</span>
            </div>
            <div v-if="models.length" class="model-list">
              <button
                v-for="m in filteredModels"
                :key="m.id"
                class="model-chip"
                :class="{ on: model === m.id }"
                :disabled="saving || deleting"
                @click="selectModel(m)"
              >
                {{ m.id }}{{ m.id === currentProvider?.model ? ' · 推荐' : '' }} ·
                {{
                  m.supports_images == null
                    ? '图片能力未知'
                    : m.supports_images
                      ? '支持图片'
                      : '不支持图片'
                }}
                ·
                {{
                  m.supports_tools == null
                    ? '工具能力未知'
                    : m.supports_tools
                      ? '支持工具'
                      : '不支持工具'
                }}
                · 上下文{{ m.context_length || '未知' }}
              </button>
              <p v-if="!filteredModels.length" class="field-hint">
                没有匹配的模型，可直接在上方输入完整模型 ID。
              </p>
            </div>

            <template v-if="showCapabilityOverride">
              <div class="field-hint">自动探测失败，可手动设置能力。</div>
              <label class="field-label"
                ><input v-model="supportsImages" :disabled="saving || deleting" type="checkbox" />
                该模型支持图片输入</label
              >
              <label class="field-label"
                ><input v-model="supportsTools" :disabled="saving || deleting" type="checkbox" />
                该模型支持工具调用</label
              >
            </template>
          </div>

          <button
            class="btn btn-primary btn-block mt16"
            :disabled="saving || deleting"
            @click="save"
          >
            <Save :size="17" />{{ saving ? '保存中…' : '保存设置' }}
          </button>
          <button
            v-if="configured"
            class="btn btn-danger btn-block mt8"
            :disabled="deleting || saving"
            @click="removeKey"
          >
            <Trash2 :size="16" />删除 Key
          </button>
        </div>

        <button class="benefit-link" @click="router.push('/vip')">
          <Crown :size="15" />VIP 权益与到期时间<ChevronRight :size="15" />
        </button>
      </template>
    </div>
  </div>
</template>

<style scoped>
.page {
  width: min(100%, 760px);
  margin: 0 auto;
  padding-bottom: 42px;
}
.back {
  border: 1px solid rgba(79, 70, 229, 0.12);
  background: rgba(255, 255, 255, 0.85);
  width: 38px;
  height: 38px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--sub);
  cursor: pointer;
  backdrop-filter: blur(18px);
  box-shadow: 0 4px 12px -4px rgba(49, 46, 129, 0.1);
  transition:
    transform 140ms ease,
    color 160ms ease,
    border-color 160ms ease;
}
.back:hover {
  color: var(--primary);
  border-color: rgba(79, 70, 229, 0.28);
}
.back:active {
  transform: scale(0.95);
}
.guide {
  text-align: center;
  padding: 28px 20px 22px;
}
.guide-badge {
  width: 54px;
  height: 54px;
  margin: 0 auto 12px;
  border-radius: 16px;
  background: rgba(245, 158, 11, 0.12);
  color: var(--accent-deep);
  display: flex;
  align-items: center;
  justify-content: center;
}
.guide-title {
  font-size: 16px;
  font-weight: 800;
}
.guide-desc {
  font-size: 14px;
  color: var(--sub);
  line-height: 1.7;
  margin: 8px 4px 18px;
}
.status-card {
  padding: 15px 18px;
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.8);
  border: 1px solid rgba(79, 70, 229, 0.11);
  backdrop-filter: blur(22px) saturate(175%);
  -webkit-backdrop-filter: blur(22px) saturate(175%);
  box-shadow:
    0 12px 30px -14px rgba(49, 46, 129, 0.12),
    inset 0 1px 0 rgba(255, 255, 255, 0.95);
}
.status-head {
  display: flex;
  align-items: center;
  gap: 12px;
}
.status-ic {
  width: 40px;
  height: 40px;
  border-radius: 12px;
  background: rgba(79, 70, 229, 0.09);
  color: var(--primary);
  display: flex;
  align-items: center;
  justify-content: center;
}
.status-main {
  flex: 1;
  min-width: 0;
}
.status-title {
  font-size: 14px;
  font-weight: 700;
}
.status-sub {
  font-size: 12px;
  color: var(--faint);
  margin-top: 2px;
  word-break: break-all;
}
.provider-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px;
}
@media (min-width: 600px) {
  .provider-grid {
    grid-template-columns: repeat(3, 1fr);
  }
}
.steps {
  display: flex;
  gap: 6px;
  margin-bottom: 14px;
}
.steps span {
  flex: 1;
  text-align: center;
  font-size: 12px;
  font-weight: 700;
  color: var(--faint);
  border: 1px solid rgba(79, 70, 229, 0.1);
  border-radius: 999px;
  padding: 6px 4px;
  background: rgba(255, 255, 255, 0.72);
  backdrop-filter: blur(14px);
}
.steps span.on {
  border-color: rgba(79, 70, 229, 0.35);
  color: var(--primary);
  background: rgba(79, 70, 229, 0.08);
}
.steps span.done {
  color: var(--sub);
  background: rgba(255, 255, 255, 0.88);
}
.provider-note {
  margin-top: 8px;
  color: var(--accent-deep);
}
.provider-card {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  border: 1px solid rgba(79, 70, 229, 0.11);
  border-radius: 16px;
  padding: 13px;
  background: rgba(255, 255, 255, 0.76);
  color: var(--ink);
  backdrop-filter: blur(22px) saturate(175%);
  -webkit-backdrop-filter: blur(22px) saturate(175%);
  box-shadow:
    0 10px 24px -14px rgba(49, 46, 129, 0.12),
    inset 0 1px 0 rgba(255, 255, 255, 0.95);
  cursor: pointer;
  text-align: left;
  min-width: 0;
  transition:
    transform 180ms cubic-bezier(0.22, 1, 0.36, 1),
    border-color 180ms ease,
    box-shadow 180ms ease;
}
.provider-card:hover:not(:disabled) {
  transform: translateY(-2px);
  border-color: rgba(79, 70, 229, 0.25);
  box-shadow:
    0 14px 28px -12px rgba(79, 70, 229, 0.18),
    inset 0 1px 0 rgba(255, 255, 255, 0.95);
}
.provider-card:active:not(:disabled) {
  transform: scale(0.97);
}
.provider-card.on {
  border-color: var(--primary);
  background: linear-gradient(135deg, rgba(79, 70, 229, 0.09), rgba(139, 92, 246, 0.06));
  box-shadow:
    0 0 0 1px var(--primary),
    0 10px 24px -10px rgba(79, 70, 229, 0.18);
}
.provider-name {
  font-size: 14px;
  font-weight: 700;
}
.provider-auto {
  font-size: 11px;
  color: var(--faint);
  word-break: break-all;
  line-height: 1.5;
}
.provider-current {
  font-size: 10.5px;
  font-weight: 700;
  color: #fff;
  background: var(--primary-grad);
  border-radius: 999px;
  padding: 2px 8px;
  margin-top: 2px;
}
.form-card {
  margin-top: 14px;
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.82);
  border: 1px solid rgba(79, 70, 229, 0.11);
  backdrop-filter: blur(22px) saturate(175%);
  box-shadow:
    0 14px 36px -14px rgba(49, 46, 129, 0.12),
    inset 0 1px 0 rgba(255, 255, 255, 0.95);
}
.field-label {
  display: block;
  font-size: 13px;
  font-weight: 600;
  color: var(--sub);
  margin: 13px 2px 6px;
}
.field-label:first-child {
  margin-top: 0;
}
.field-req {
  color: var(--faint);
  font-size: 12px;
}
.field-hint {
  font-size: 12px;
  color: var(--faint);
  margin-top: 5px;
  line-height: 1.6;
}
.auto-config {
  margin-top: 14px;
  padding: 12px 14px;
  border-radius: 14px;
  background: rgba(79, 70, 229, 0.055);
  border: 1px solid rgba(79, 70, 229, 0.14);
}
.auto-config-title {
  font-size: 13px;
  font-weight: 700;
  color: var(--primary);
  margin-bottom: 8px;
}
.auto-config-row {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  font-size: 13px;
  line-height: 1.7;
}
.auto-config-row span {
  color: var(--sub);
  flex-shrink: 0;
}
.auto-config-row strong {
  font-weight: 600;
  word-break: break-all;
  text-align: right;
}
.advanced-toggle {
  width: 100%;
  margin-top: 12px;
  border: none;
  background: none;
  color: var(--primary);
  font-size: 13px;
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  cursor: pointer;
}
.advanced-toggle .flipped {
  transform: rotate(180deg);
  transition: transform 180ms ease;
}
.advanced {
  margin-top: 12px;
  padding-top: 8px;
  border-top: 1px dashed rgba(79, 70, 229, 0.18);
}
.model-row {
  display: flex;
  gap: 8px;
}
.model-row .input {
  flex: 1;
}
.model-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 9px;
  max-height: 30vh;
  overflow-y: auto;
}
.model-filter {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 9px;
}
.model-filter .input {
  flex: 1;
}
.model-count {
  font-size: 12px;
  color: var(--faint);
  white-space: nowrap;
}
.model-chip {
  border: 1px solid rgba(79, 70, 229, 0.14);
  background: rgba(255, 255, 255, 0.85);
  color: var(--sub);
  border-radius: 999px;
  padding: 5px 11px;
  font-size: 12px;
  cursor: pointer;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  transition:
    border-color 150ms ease,
    background-color 150ms ease,
    color 150ms ease;
}
.model-chip.on {
  border-color: var(--primary);
  color: var(--primary);
  background: rgba(79, 70, 229, 0.09);
  font-weight: 600;
}
.benefit-link {
  width: 100%;
  margin-top: 14px;
  border: none;
  background: none;
  color: var(--sub);
  font-size: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  cursor: pointer;
}
</style>
