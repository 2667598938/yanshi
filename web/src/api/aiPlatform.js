import { http, streamPost } from './http'

function chatPayload({ modelId, learningRecords, supportsLearningOptOut, scene, content, conversationId, imageKeys, useTools, useSearch, publicSearch, requestId }) {
  if (!modelId) throw new Error('没有可用的授权模型')
  if (!learningRecords && !supportsLearningOptOut) throw new Error('当前服务无法关闭学习记录')
  return {
    model_id: modelId,
    ...(requestId ? { request_id: requestId } : {}),
    scene,
    content,
    conversation_id: conversationId,
    image_keys: imageKeys,
    use_tools: learningRecords && useTools,
    use_search: (learningRecords || publicSearch === true) && useSearch,
    // Older schemas reject unknown fields. Only send the preference when the server advertises enforcement.
    ...(supportsLearningOptOut ? { use_learning_records: learningRecords } : {}),
  }
}

export const aiPlatform = {
  catalog: () => http.get('/ai/catalog'),
  wallet: () => http.get('/ai/wallet'),
  receipt: (runId) => http.get(`/ai/runs/${runId}/receipt`),
  cancel: (messageId, runId) => http.post(`/ai/messages/${messageId}/cancel`, { run_id: runId }),
  async chatStream(request, onEvent, options) {
    return streamPost('/ai/runs', chatPayload(request), onEvent, options)
  },
  async documentChat(request, documents) {
    const form = new FormData()
    form.append('chat', JSON.stringify(chatPayload({ ...request, learningRecords: false, useTools: false })))
    for (const document of documents) form.append('file', document.blob, document.name)
    return http.post('/ai/chat/documents', form)
  },
  async transcribe(file, modelId) {
    if (!modelId) throw new Error('没有可用的授权语音模型')
    const form = new FormData()
    form.append('selection', JSON.stringify({ model_id: modelId }))
    form.append('file', file)
    return http.post('/ai/audio/transcriptions', form)
  },
}
