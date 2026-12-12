import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { afterLogout } from '../sync/account'
import { authorizeRoute, GUEST_TASK_PATH } from './access'

// 管理后台视图由独立分支交付，集成后注册同一管理入口。
const adminAiView = import.meta.glob('../views/AdminAIView.vue')['../views/AdminAIView.vue']

export const routes = [
  { path: '/group/admission', redirect: '/rooms' },
  { path: '/admin/group', redirect: '/admin' },
  { path: '/group', redirect: '/rooms' },
  {
    path: '/schools/manage',
    component: () => import('../views/SchoolAdminView.vue'),
    meta: { requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/settings/time-nodes',
    component: () => import('../views/TimeNodesView.vue'),
    meta: { requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/admin/operations',
    component: () => import('../views/AdminOperationsView.vue'),
    meta: { requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/appearance',
    name: 'admin-appearance',
    component: () => import('../views/AdminAppearanceView.vue'),
    meta: { title: '网站装修', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/segments',
    name: 'admin-segments',
    component: () => import('../views/AdminSegmentsView.vue'),
    meta: { title: '用户分群', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/cockpit',
    name: 'admin-cockpit',
    component: () => import('../views/AdminCockpitView.vue'),
    meta: { title: '运营驾驶舱', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/support',
    name: 'admin-support',
    component: () => import('../views/AdminSupportView.vue'),
    meta: { title: '客服工单', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/commerce',
    name: 'admin-commerce',
    component: () => import('../views/AdminCommerceView.vue'),
    meta: { title: '商业化与财务', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/marketing',
    name: 'admin-marketing',
    component: () => import('../views/AdminMarketingView.vue'),
    meta: { title: '营销活动', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/help',
    name: 'admin-help',
    component: () => import('../views/AdminHelpView.vue'),
    meta: { title: '帮助中心管理', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/notices',
    name: 'admin-notices',
    component: () => import('../views/AdminNoticesView.vue'),
    meta: { title: '定向公告', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/contacts',
    name: 'admin-contacts',
    component: () => import('../views/AdminContactsView.vue'),
    meta: { title: '运营联系方式', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/manual-orders',
    name: 'admin-manual-orders',
    component: () => import('../views/AdminManualOrdersView.vue'),
    meta: { title: '人工订单', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/manual-orders/:orderNo',
    name: 'admin-manual-order',
    component: () => import('../views/AdminManualOrdersView.vue'),
    meta: { title: '人工订单', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/resources',
    component: () => import('../views/ResourceReviewView.vue'),
    meta: { requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/schools',
    name: 'school-admin',
    component: () => import('../views/SchoolAdminView.vue'),
    meta: { title: '院校与校园图片', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/me/phone',
    name: 'phone-settings',
    component: () => import('../views/PhoneSettingsView.vue'),
    meta: { title: '绑定手机号', requiresAuth: true, hideTabbar: true },
  },
  {
    path: '/',
    name: 'home',
    component: () => import('../views/HomeView.vue'),
    meta: { title: '今日首页' },
  },
  {
    path: '/spaces',
    name: 'spaces',
    component: () => import('../views/StudySpacesView.vue'),
    meta: { title: '学习空间', requiresAuth: true, hideTabbar: true, navigation: 'home' },
  },
  {
    path: '/focus',
    name: 'focus',
    component: () => import('../views/FocusView.vue'),
    meta: { title: '专注与模考' },
  },
  {
    path: '/ai',
    name: 'ai',
    component: () => import('../views/AiView.vue'),
    meta: { title: 'AI', requiresAuth: true },
  },
  {
    path: '/overview',
    name: 'overview',
    component: () => import('../views/OverviewBoardView.vue'),
    meta: { title: '全功能总览板', requiresAuth: true, navigation: 'home' },
  },
  {
    path: '/me/:category(learning|content|account|group|data)',
    name: 'settings-category',
    component: () => import('../views/SettingsCategoryView.vue'),
    meta: { title: '我的设置', requiresAuth: true, hideTabbar: true },
  },
  {
    path: '/me',
    name: 'me',
    component: () => import('../views/MeView.vue'),
    meta: { title: '我的与复试调剂工作台', requiresAuth: true },
  },
  {
    path: '/activities',
    name: 'activities',
    component: () => import('../views/ActivitiesView.vue'),
    meta: { title: '活动中心', requiresAuth: true, navigation: 'me' },
  },
  {
    path: '/rewards',
    name: 'rewards',
    component: () => import('../views/RewardsView.vue'),
    meta: { title: '星光奖励商店', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/admission',
    name: 'admission',
    component: () => import('../views/AdmissionView.vue'),
    meta: { title: '复试与调剂工作台', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },

  // 会员 / 功能申请（隐藏底部导航）
  {
    path: '/vip',
    name: 'vip',
    component: () => import('../views/VipView.vue'),
    meta: { title: '会员中心', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/help',
    name: 'help',
    component: () => import('../views/HelpCenterView.vue'),
    meta: { title: '帮助中心', requiresAuth: true, hideTabbar: true },
  },
  {
    path: '/support',
    name: 'support',
    component: () => import('../views/SupportView.vue'),
    meta: { title: '联系客服', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/support/:ticketNo',
    name: 'support-ticket',
    component: () => import('../views/SupportView.vue'),
    meta: { title: '工单详情', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/orders',
    name: 'orders',
    component: () => import('../views/OrdersView.vue'),
    meta: { title: '我的订单', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/orders/:orderNo',
    name: 'order-detail',
    component: () => import('../views/OrdersView.vue'),
    meta: { title: '订单详情', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/manual-orders',
    name: 'manual-orders',
    component: () => import('../views/ManualOrdersView.vue'),
    meta: { title: '人工订单', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/manual-orders/:orderNo',
    name: 'manual-order-detail',
    component: () => import('../views/ManualOrderDetailView.vue'),
    meta: { title: '人工订单详情', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/vip/redeem',
    name: 'vip-redeem',
    component: () => import('../views/VipRedeemView.vue'),
    meta: { title: '开通 VIP', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/requests',
    name: 'requests',
    component: () => import('../views/RequestsView.vue'),
    meta: { title: '功能申请', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/error-types',
    name: 'error-types',
    component: () => import('../views/ErrorTypesView.vue'),
    meta: { title: '错误类型', requiresAuth: true, hideTabbar: true },
  },
  {
    path: '/disclaimer',
    name: 'disclaimer',
    component: () => import('../views/DisclaimerView.vue'),
    meta: { title: '免责声明', hideTabbar: true },
  },
  {
    path: GUEST_TASK_PATH,
    name: 'guest-tasks',
    component: () => import('../views/TasksView.vue'),
    props: { guest: true },
    meta: { title: '游客任务', hideTabbar: true },
  },
  { path: '/ai/settings', name: 'ai-settings', redirect: '/ai' },

  {
    path: '/messages',
    name: 'messages',
    component: () => import('../views/MessagesView.vue'),
    meta: { title: '消息中心', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/dream-wall',
    name: 'dream-wall',
    component: () => import('../views/DreamWallView.vue'),
    meta: { title: '梦校墙', requiresAuth: true, hideTabbar: true, navigation: 'me' },
  },
  {
    path: '/onboarding',
    name: 'onboarding',
    component: () => import('../views/OnboardingView.vue'),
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
        component: () => import('../views/StatsView.vue'),
        meta: { title: '统计', workspaceTab: 'stats' },
      },
      {
        path: '/tasks',
        name: 'tasks',
        component: () => import('../views/TasksView.vue'),
        meta: { title: '任务计划', workspaceTab: 'tasks' },
      },
      {
        path: '/mistakes',
        name: 'mistakes',
        component: () => import('../views/MistakesView.vue'),
        meta: { title: '错题本', workspaceTab: 'mistakes' },
      },
      {
        path: '/cloze',
        name: 'cloze',
        component: () => import('../views/ClozeView.vue'),
        meta: { title: '挖空背诵', workspaceTab: 'cloze' },
      },
      {
        path: '/papers',
        name: 'papers',
        component: () => import('../views/PapersView.vue'),
        meta: { title: '真题套卷', workspaceTab: 'papers' },
      },
      {
        path: '/retest',
        name: 'retest',
        component: () => import('../views/RetestView.vue'),
        meta: { title: '二刷重测', workspaceTab: 'retest' },
      },
      {
        path: '/mistake/edit',
        name: 'mistake-edit',
        component: () => import('../views/MistakeEditView.vue'),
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
        component: () => import('../views/RoomView.vue'),
        meta: { title: '一起学', workspaceTab: 'rooms' },
      },
      {
        path: '/rooms',
        name: 'rooms',
        component: () => import('../views/RoomsView.vue'),
        meta: { title: '一起学', workspaceTab: 'rooms' },
      },
      {
        path: '/rooms/:id',
        name: 'room-detail',
        component: () => import('../views/RoomView.vue'),
        meta: { title: '一起学', workspaceTab: 'rooms' },
      },
      {
        path: '/posts',
        name: 'posts',
        component: () => import('../views/PostsView.vue'),
        meta: { title: '动态', workspaceTab: 'posts' },
      },
      {
        path: '/posts/:id',
        name: 'post-detail',
        component: () => import('../views/PostDetailView.vue'),
        meta: { title: '动态详情', workspaceTab: 'posts', hideTabbar: true },
      },
      {
        path: '/resources',
        name: 'resources',
        component: () => import('../views/ResourcesView.vue'),
        meta: { title: '资料库', workspaceTab: 'resources' },
      },
      {
        path: '/resources/edit',
        name: 'resource-new',
        component: () => import('../views/ResourceEditView.vue'),
        meta: { title: '发布资料', workspaceTab: 'resources', hideTabbar: true },
      },
      {
        path: '/resources/edit/:id',
        name: 'resource-edit',
        component: () => import('../views/ResourceEditView.vue'),
        meta: { title: '编辑资料', workspaceTab: 'resources', hideTabbar: true },
      },
      {
        path: '/resources/:id',
        name: 'resource-detail',
        component: () => import('../views/ResourceDetailView.vue'),
        meta: { title: '资料详情', workspaceTab: 'resources', hideTabbar: true },
      },
    ],
  },

  // 登录 / 注册 / 找回（无底部导航）
  {
    path: '/login',
    name: 'login',
    component: () => import('../views/auth/AuthView.vue'),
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
    component: () => import('../views/AdminView.vue'),
    meta: { title: '后台管理', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },
  {
    path: '/admin/email-jobs',
    name: 'email-jobs',
    component: () => import('../views/EmailJobsView.vue'),
    meta: { title: '通知邮件任务', requiresAuth: true, requiresAdmin: true, hideTabbar: true },
  },

  // 二级页（隐藏底部导航）
  {
    path: '/subjects',
    name: 'subjects',
    component: () => import('../views/SubjectManageView.vue'),
    meta: { title: '科目管理', hideTabbar: true, navigation: 'focus' },
  },
  {
    path: '/settings/learning',
    name: 'learning-settings',
    component: () => import('../views/LearningSettingsView.vue'),
    meta: { title: '专注与休息设置', hideTabbar: true, navigation: 'focus' },
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('../views/NotFoundView.vue'),
    meta: { title: '找不到这个页面', hideTabbar: true },
  },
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
