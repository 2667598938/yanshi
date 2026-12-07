import { http, streamPost } from './http'

export const aiPlatform = {
  catalog: () => http.get('/ai/catalog'),
  async chatStream({ modelId, learningRecords, supportsLearningOptOut, scene, content, conversationId, imageKeys, useTools, useSearch }, onEvent, options) {
    if (!modelId) throw new Error('没有可用的授权模型')
    if (!learningRecords && !supportsLearningOptOut) throw new Error('当前服务无法关闭学习记录')
    return streamPost('/ai/chat/stream', {
      model_id: modelId,
      scene,
      content,
      conversation_id: conversationId,
      image_keys: imageKeys,
      use_tools: useTools,
      use_search: useSearch,
      // Older schemas reject unknown fields. Only send the preference when the server advertises enforcement.
      ...(supportsLearningOptOut ? { use_learning_records: learningRecords } : {}),
    }, onEvent, options)
  },
}
