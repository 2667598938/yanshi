import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../../features/account/stores/auth'
import { afterLogout } from '../../platform/sync/account'
import { authorizeRoute, GUEST_TASK_PATH } from './access'

// 管理后台视图由独立分支交付，集成后注册同一管理入口。
const adminAiView = import.meta.glob('../../admin/ai/AdminAIView.vue')[
  '../../admin/ai/AdminAIView.vue'
]

export const routes = [
  { path: '/group/admission', redirect: '/rooms' },
  { path: '/admin/group', redirect: '/admin' },
  { path: '/group', redirect: '/rooms' },
  {
    path: '/schools/manage',
    component: () => import('../../features/schools/pages/SchoolAdminView.vue'),
    meta: { title: '管理梦校', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/settings/time-nodes',
    component: () => import('../../features/study/pages/TimeNodesView.vue'),
    meta: { title: '时间节点', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/admin/operations',
    component: () => import('../../admin/operations/AdminOperationsView.vue'),
    meta: { title: '设置与日志', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/appearance',
    name: 'admin-appearance',
    component: () => import('../../admin/operations/AdminAppearanceView.vue'),
    meta: { title: '网站装修', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/segments',
    name: 'admin-segments',
    component: () => import('../../admin/operations/AdminSegmentsView.vue'),
    meta: { title: '用户分群', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/cockpit',
    name: 'admin-cockpit',
    component: () => import('../../admin/operations/AdminCockpitView.vue'),
    meta: { title: '运营驾驶舱', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/support',
    name: 'admin-support',
    component: () => import('../../admin/support/AdminSupportView.vue'),
    meta: { title: '客服工单', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/commerce',
    name: 'admin-commerce',
    component: () => import('../../admin/commerce/AdminCommerceView.vue'),
    meta: { title: '商业化与财务', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/marketing',
    name: 'admin-marketing',
    component: () => import('../../admin/operations/AdminMarketingView.vue'),
    meta: { title: '营销活动', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/help',
    name: 'admin-help',
    component: () => import('../../admin/support/AdminHelpView.vue'),
    meta: { title: '帮助中心管理', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/notices',
    name: 'admin-notices',
    component: () => import('../../admin/notifications/AdminNoticesView.vue'),
    meta: { title: '定向公告', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/contacts',
    name: 'admin-contacts',
    component: () => import('../../admin/operations/AdminContactsView.vue'),
    meta: { title: '运营联系方式', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/manual-orders',
    name: 'admin-manual-orders',
    component: () => import('../../admin/commerce/AdminManualOrdersView.vue'),
    meta: {
      workspace: 'admin-manual-orders',
      title: '人工订单',
      requiresAuth: true,
      requiresAdmin: true,
      hideTabbar: true,
    },
  },
  {
    path: '/admin/manual-orders/:orderNo',
    name: 'admin-manual-order',
    component: () => import('../../admin/commerce/AdminManualOrdersView.vue'),
    meta: {
      workspace: 'admin-manual-orders',
      title: '人工订单',
      requiresAuth: true,
      requiresAdmin: true,
      hideTabbar: true,
    },
  },
  {
    path: '/admin/resources',
    component: () => import('../../admin/community/ResourceReviewView.vue'),
    meta: { title: '资料审核', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/schools',
    name: 'school-admin',
    component: () => import('../../features/schools/pages/SchoolAdminView.vue'),
    meta: { title: '院校与校园图片', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/me/phone',
    name: 'phone-settings',
    component: () => import('../../features/account/pages/PhoneSettingsView.vue'),
    meta: { title: '绑定手机号', requiresAuth: true, hideTabbar: true },
  },
  {
    path: '/',
    name: 'home',
    component: () => import('../../features/study/pages/HomeView.vue'),
    meta: { title: '今日首页' },
  },
  {
    path: '/spaces',
    name: 'spaces',
    component: () => import('../../features/rooms/pages/StudySpacesView.vue'),
    meta: { title: '学习空间', requiresAuth: true, hideTabbar: true, navigation: 'home' },
  },
  {
    path: '/focus',
    name: 'focus',
    component: () => import('../../features/study/pages/FocusView.vue'),
    meta: { title: '专注与模考' },
  },
  {
    path: '/ai',
    name: 'ai',
    component: () => import('../../features/ai/pages/AiView.vue'),
    meta: { title: 'AI', requiresAuth: true },
  },
  {
    path: '/overview',
    name: 'overview',
    component: () => import('../../features/study/pages/OverviewBoardView.vue'),
    meta: { title: '全功能总览板', requiresAuth: true },
  },
  {
    path: '/me/:category(learning|content|account|group|data)',
    name: 'settings-category',
    component: () => import('../../features/account/pages/SettingsCategoryView.vue'),
    meta: { title: '我的设置', requiresAuth: true, hideTabbar: true },
  },
  {
    path: '/me',
    name: 'me',
    component: () => import('../../features/account/pages/MeView.vue'),
    meta: { title: '我的与复试调剂工作台', requiresAuth: true },
  },
  {
    path: '/activities',
    name: 'activities',
    component: () => import('../../features/operations/pages/ActivitiesView.vue'),
    meta: { title: '活动中心', requiresAuth: true },
  },
  {
    path: '/rewards',
    name: 'rewards',
    component: () => import('../../features/study/pages/RewardsView.vue'),
    meta: { title: '星光奖励商店', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/admission',
    name: 'admission',
    component: () => import('../../features/schools/pages/AdmissionView.vue'),
    meta: { title: '复试与调剂工作台', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },

  // 会员 / 功能申请（隐藏底部导航）
  {
    path: '/vip',
    name: 'vip',
    component: () => import('../../features/commerce/pages/VipView.vue'),
    meta: { title: '会员中心', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/help',
    name: 'help',
    component: () => import('../../features/support/pages/HelpCenterView.vue'),
    meta: { title: '帮助中心', requiresAuth: true, hideTabbar: true },
  },
  {
    path: '/support',
    name: 'support',
    component: () => import('../../features/support/pages/SupportView.vue'),
    meta: { title: '联系客服', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/support/:ticketNo',
    name: 'support-ticket',
    component: () => import('../../features/support/pages/SupportView.vue'),
    meta: { title: '工单详情', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/orders',
    name: 'orders',
    component: () => import('../../features/commerce/pages/OrdersView.vue'),
    meta: { title: '我的订单', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/orders/:orderNo',
    name: 'order-detail',
    component: () => import('../../features/commerce/pages/OrdersView.vue'),
    meta: { title: '订单详情', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/manual-orders',
    name: 'manual-orders',
    component: () => import('../../features/commerce/pages/ManualOrdersView.vue'),
    meta: { title: '人工订单', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/manual-orders/:orderNo',
    name: 'manual-order-detail',
    component: () => import('../../features/commerce/pages/ManualOrderDetailView.vue'),
    meta: { title: '人工订单详情', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/vip/redeem',
    name: 'vip-redeem',
    component: () => import('../../features/commerce/pages/VipRedeemView.vue'),
    meta: { title: '开通 VIP', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/requests',
    name: 'requests',
    component: () => import('../../features/account/pages/RequestsView.vue'),
    meta: { title: '功能申请', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/error-types',
    name: 'error-types',
    component: () => import('../../features/study/pages/ErrorTypesView.vue'),
    meta: { title: '错误类型', requiresAuth: true, hideTabbar: true },
  },
  {
    path: '/disclaimer',
    name: 'disclaimer',
    component: () => import('../../features/account/pages/DisclaimerView.vue'),
    meta: { title: '免责声明', hideTabbar: true },
  },
  {
    path: GUEST_TASK_PATH,
    name: 'guest-tasks',
    component: () => import('../../features/study/pages/TasksView.vue'),
    props: { guest: true },
    meta: { title: '游客任务', hideTabbar: true },
  },
  { path: '/ai/settings', name: 'ai-settings', redirect: '/ai' },

  {
    path: '/messages',
    name: 'messages',
    component: () => import('../../features/notifications/pages/MessagesView.vue'),
    meta: { title: '消息中心', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/dream-wall',
    name: 'dream-wall',
    component: () => import('../../features/schools/pages/DreamWallView.vue'),
    meta: { title: '梦校墙', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/onboarding',
    name: 'onboarding',
    component: () => import('../../features/account/pages/OnboardingView.vue'),
    meta: { title: '新手引导', requiresAuth: true, hideTabbar: true },
  },

  // 子页继续使用原来的绝对路径，直接打开链接也会进入对应工作区。
  {
    path: '/review',
    redirect: '/stats',
    component: () => import('../components/WorkspaceSection.vue'),
    meta: { requiresAuth: true, workspace: 'review' },
    children: [
      {
        path: '/stats',
        name: 'stats',
        component: () => import('../../features/study/pages/StatsView.vue'),
        meta: { title: '统计', workspaceTab: 'stats' },
      },
      {
        path: '/plan',
        name: 'exam-plan',
        component: () => import('../../features/study/pages/ExamPlanView.vue'),
        meta: { title: '分科周计划', workspaceTab: 'tasks' },
      },
      {
        path: '/tasks',
        name: 'tasks',
        component: () => import('../../features/study/pages/TasksView.vue'),
        meta: { title: '任务计划', workspaceTab: 'tasks' },
      },
      {
        path: '/mistakes',
        name: 'mistakes',
        component: () => import('../../features/study/pages/MistakesView.vue'),
        meta: { title: '错题本', workspaceTab: 'mistakes' },
      },
      {
        path: '/cloze',
        name: 'cloze',
        component: () => import('../../features/study/pages/ClozeView.vue'),
        meta: { title: '挖空背诵', workspaceTab: 'cloze' },
      },
      {
        path: '/papers',
        name: 'papers',
        component: () => import('../../features/study/pages/PapersView.vue'),
        meta: { title: '真题套卷', workspaceTab: 'papers' },
      },
      {
        path: '/retest',
        name: 'retest',
        component: () => import('../../features/study/pages/RetestView.vue'),
        meta: { title: '二刷重测', workspaceTab: 'retest' },
      },
      {
        path: '/mistake/edit',
        name: 'mistake-edit',
        component: () => import('../../features/study/pages/MistakeEditView.vue'),
        meta: { title: '记一道错题', workspaceTab: 'mistakes', hideTabbar: true },
      },
    ],
  },
  {
    path: '/companion',
    redirect: '/rooms',
    component: () => import('../components/WorkspaceSection.vue'),
    meta: { requiresAuth: true, workspace: 'companion' },
    children: [
      {
        path: '/room',
        name: 'room',
        component: () => import('../../features/rooms/pages/RoomView.vue'),
        meta: { title: '一起学', workspaceTab: 'rooms' },
      },
      {
        path: '/rooms',
        name: 'rooms',
        component: () => import('../../features/rooms/pages/RoomsView.vue'),
        meta: { title: '一起学', workspaceTab: 'rooms' },
      },
      {
        path: '/rooms/learning',
        name: 'room-learning',
        component: () => import('../../features/rooms/pages/GroupLearningView.vue'),
        meta: { title: '学习互助', workspaceTab: 'rooms', requiresAuth: true },
      },
      {
        path: '/rooms/:id',
        name: 'room-detail',
        component: () => import('../../features/rooms/pages/RoomView.vue'),
        meta: { title: '一起学', workspaceTab: 'rooms' },
      },
      {
        path: '/posts',
        name: 'posts',
        component: () => import('../../features/community/pages/PostsView.vue'),
        meta: { title: '动态', workspaceTab: 'posts' },
      },
      {
        path: '/posts/:id',
        name: 'post-detail',
        component: () => import('../../features/community/pages/PostDetailView.vue'),
        meta: { title: '动态详情', workspaceTab: 'posts', hideTabbar: true },
      },
      {
        path: '/resources',
        name: 'resources',
        component: () => import('../../features/community/pages/ResourcesView.vue'),
        meta: { title: '资料库', workspaceTab: 'resources' },
      },
      {
        path: '/resources/edit',
        name: 'resource-new',
        component: () => import('../../features/community/pages/ResourceEditView.vue'),
        meta: { title: '发布资料', workspaceTab: 'resources', hideTabbar: true },
      },
      {
        path: '/resources/edit/:id',
        name: 'resource-edit',
        component: () => import('../../features/community/pages/ResourceEditView.vue'),
        meta: { title: '编辑资料', workspaceTab: 'resources', hideTabbar: true },
      },
      {
        path: '/resources/:id',
        name: 'resource-detail',
        component: () => import('../../features/community/pages/ResourceDetailView.vue'),
        meta: { title: '资料详情', workspaceTab: 'resources', hideTabbar: true },
      },
    ],
  },

  // 登录 / 注册 / 找回（无底部导航）
  {
    path: '/login',
    name: 'login',
    component: () => import('../../features/account/pages/AuthView.vue'),
    meta: { title: '登录', hideTabbar: true },
  },
  // 后台管理（仅管理员，页面内二次校验）
  ...(adminAiView
    ? [
        {
          path: '/admin/ai',
          name: 'admin-ai',
          component: adminAiView,
          meta: { title: 'AI 管理', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
        },
      ]
    : []),
  {
    path: '/admin',
    name: 'admin',
    component: () => import('../../admin/overview/AdminView.vue'),
    meta: { title: '后台管理', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/email-jobs',
    name: 'email-jobs',
    component: () => import('../../admin/notifications/EmailJobsView.vue'),
    meta: { title: '通知邮件任务', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },

  // 二级页（隐藏底部导航）
  {
    path: '/subjects',
    name: 'subjects',
    component: () => import('../../features/study/pages/SubjectManageView.vue'),
    meta: { title: '科目管理', hideTabbar: true, navigation: 'focus' },
  },
  {
    path: '/settings/learning',
    name: 'learning-settings',
    component: () => import('../../features/study/pages/LearningSettingsView.vue'),
    meta: { title: '专注与休息设置', hideTabbar: true, navigation: 'focus' },
  },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior(_to, _from, savedPosition) {
    return savedPosition || { top: 0 }
  },
})

// 默认业务页需登录。游客使用单独开放的本机入口。
router.beforeEach(async (to) => {
  const auth = useAuthStore()
  const result = authorizeRoute(to, auth)
  if (result !== true || to.path !== GUEST_TASK_PATH) return result
  await afterLogout()
  return authorizeRoute(to, auth)
})

export default router
