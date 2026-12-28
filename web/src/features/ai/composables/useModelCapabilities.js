import { computed, ref } from 'vue'

export function useModelCapabilities({
  catalog,
  catalogModels,
  modelId,
  platform,
  isolatedText,
  features,
}) {
  const supportsLearningOptOut = computed(() => catalog.value?.learning_records_opt_out === true)
  const automaticModel = computed(() => {
    const ids = [catalog.value?.default_model_id, catalog.value?.fallback_model_id]
    for (const id of ids) {
      if (!id) continue
      const model = catalogModels.value.find((item) => item.id === id && item.available !== false)
      if (model) return model
    }
    return null
  })
  const currentModel = computed(() =>
    modelId.value
      ? catalogModels.value.find((model) => model.id === modelId.value)
      : automaticModel.value,
  )
  const modelUnavailable = computed(
    () => platform.value && (!currentModel.value || currentModel.value.available === false),
  )
  const platformStatus = computed(() => {
    if (catalog.value?.blocked_code === 40321)
      return '当前账号没有可用的文本模型，请联系管理员检查模型上架和授权。'
    if (catalog.value?.blocked_code === 40920) return '平台模型计量与结算尚未启用'
    return '平台模型暂不可用'
  })
  const modelLabel = computed(() =>
    modelId.value ? currentModel.value?.name || '所选模型不可用' : '自动选择',
  )
  const capabilityLabels = { text: '文本', vision: '图片', tools: '工具', reasoning: '推理' }
  const canUseVision = computed(
    () =>
      !isolatedText.value &&
      !!features.value.vision &&
      (platform.value
        ? currentModel.value?.capabilities?.includes('vision') && !modelUnavailable.value
        : features.value.model_vision),
  )
  const canUseTools = computed(
    () =>
      !isolatedText.value &&
      !!features.value.tools &&
      (platform.value
        ? currentModel.value?.capabilities?.includes('tools') && !modelUnavailable.value
        : features.value.model_tools),
  )
  // The integrated backend advertises the privacy behavior for its independent public search.
  const publicSearch = computed(
    () =>
      !isolatedText.value &&
      platform.value &&
      supportsLearningOptOut.value &&
      features.value.personal_api_enabled === false,
  )
  const canUseSearch = computed(
    () =>
      features.value.search &&
      (publicSearch.value
        ? !modelUnavailable.value
        : canUseTools.value && useLearningRecords.value),
  )
  const canUseDocuments = computed(
    () =>
      !isolatedText.value &&
      platform.value &&
      supportsLearningOptOut.value &&
      !modelUnavailable.value,
  )
  const canTranscribe = computed(
    () =>
      !isolatedText.value &&
      platform.value &&
      !modelUnavailable.value &&
      currentModel.value?.capabilities?.includes('audio_transcription'),
  )
  const useLearningRecords = ref(false)
  const privacyLocked = computed(
    () =>
      !isolatedText.value &&
      !useLearningRecords.value &&
      (!platform.value || !supportsLearningOptOut.value),
  )
  const privacyMessage = computed(() =>
    platform.value
      ? '当前服务暂不支持关闭学习记录。开启后可发送。'
      : '当前可用的个人服务需要学习记录授权。开启后可发送。',
  )

  return {
    supportsLearningOptOut,
    automaticModel,
    currentModel,
    modelUnavailable,
    platformStatus,
    modelLabel,
    capabilityLabels,
    canUseVision,
    canUseTools,
    publicSearch,
    canUseSearch,
    canUseDocuments,
    canTranscribe,
    useLearningRecords,
    privacyLocked,
    privacyMessage,
  }
}
