// 对外保留统一导出，接口实现随各业务模块维护。
export { publicApi, operationApi } from '../features/operations/api/site'
export { authApi } from '../features/account/api/auth'
export { syncApi } from '../platform/sync/api'
export { roomApi, groupApi } from '../features/rooms/api/rooms'
export { attachmentApi } from '../platform/http/attachments'
export { timeNodeApi, errorTypeApi, timerApi } from '../features/study/api/study'
export { schoolApi } from '../features/schools/api/schools'
export { aiApi } from '../features/ai/api/chat'
export { vipApi, commerceApi, marketingApi } from '../features/commerce/api/commerce'
export { helpApi, supportApi } from '../features/support/api/support'
export {
  requestApi,
  eventApi,
  resourceApi,
  postApi,
  inspirationApi,
} from '../features/community/api/community'
export { noticeApi, messageApi } from '../features/notifications/api/messages'
export { adminHelpApi, adminSupportApi } from '../admin/support/api'
export { adminSegmentApi, adminCockpitApi, adminAppearanceApi } from '../admin/operations/api'
export { adminNoticeApi } from '../admin/notifications/api'
export { adminMarketingApi, adminCommerceApi } from '../admin/commerce/api'
export { adminApi } from '../admin/overview/api'
