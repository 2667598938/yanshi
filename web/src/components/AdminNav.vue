<script setup>
import { useRouter } from 'vue-router'
import { ref } from 'vue'
import { Search } from 'lucide-vue-next'
import { authApi } from '../api'
import { useAuthStore } from '../stores/auth'
import { useAppearanceStore } from '../stores/appearance'
defineEmits(['search'])
const router = useRouter(),
  auth = useAuthStore()
const appearance = useAppearanceStore()
const changing = ref(false),
  oldPassword = ref(''),
  newPassword = ref(''),
  confirmPassword = ref(''),
  error = ref(''),
  busy = ref(false)
const links = [
  ['/admin', '管理概览'],
  ['/admin/cockpit', '运营驾驶舱'],
  ['/admin/segments', '用户分群'],
  ['/admin/resources', '资料审核'],
  ['/admin/schools', '院校管理'],
  ['/admin/appearance', '网站装修'],
  ['/admin/marketing', '营销活动'],
  ['/admin/notices', '定向公告'],
  ['/admin/contacts', '运营联系方式'],
  ['/admin/commerce', '商业化与财务'],
  ['/admin/manual-orders', '人工订单'],
  ['/admin/support', '客服工单'],
  ['/admin/help', '帮助中心管理'],
  ['/admin/email-jobs', '邮件任务'],
  ['/admin/operations', '设置与日志'],
]
const aiRoute = '/admin/ai'
const hasAiRoute = () =>
  router.getRoutes().some(({ path, meta }) => path === aiRoute && meta.requiresAdmin)
async function logout() {
  await auth.logout()
  await router.replace('/login')
}
async function changePassword() {
  if (busy.value) return
  if (newPassword.value !== confirmPassword.value) {
    error.value = '两次新密码不一致'
    return
  }
  busy.value = true
  error.value = ''
  try {
    const result = await authApi.changePassword(oldPassword.value, newPassword.value)
    await auth.acceptSession(result)
    oldPassword.value = ''
    newPassword.value = ''
    confirmPassword.value = ''
    changing.value = false
  } catch (e) {
    error.value = e.message || '密码修改失败'
  } finally {
    busy.value = false
  }
}
function cancelPasswordChange() {
  changing.value = false
  oldPassword.value = ''
  newPassword.value = ''
  confirmPassword.value = ''
}
</script>
<template>
  <header class="admin-navigation">
    <router-link to="/admin" class="admin-brand"
      >{{ appearance.config.brand_name }} · 管理后台</router-link
    >
    <nav class="unbound-admin-links" aria-label="主管理员后台导航">
      <router-link v-for="[to, label] in links" :key="to" :to="to">{{ label }}</router-link>
      <router-link v-if="hasAiRoute()" :to="aiRoute">AI 管理</router-link>
    </nav>
    <button
      class="ub-btn ub-btn--secondary ub-btn--sm"
      type="button"
      aria-haspopup="dialog"
      @click="$emit('search', $event.currentTarget)"
    >
      <Search :size="17" aria-hidden="true" /> 页面搜索
    </button>
    <button class="ub-btn ub-btn--secondary ub-btn--sm" @click="changing = true">修改密码</button>
    <button class="ub-btn ub-btn--danger-ghost ub-btn--sm" @click="logout">退出登录</button>
    <div v-if="changing" class="admin-password-mask">
      <form class="ub-card ub-card--raised" @submit.prevent="changePassword">
        <h2>修改主管理员密码</h2>
        <label
          >原密码<input
            v-model="oldPassword"
            type="password"
            autocomplete="current-password"
            class="ub-input"
            required /></label
        ><label
          >新密码<input
            v-model="newPassword"
            type="password"
            autocomplete="new-password"
            class="ub-input"
            minlength="8"
            maxlength="64"
            required /></label
        ><label
          >确认新密码<input
            v-model="confirmPassword"
            type="password"
            autocomplete="new-password"
            class="ub-input"
            minlength="8"
            maxlength="64"
            required
        /></label>
        <p v-if="error" role="alert">{{ error }}</p>
        <button class="ub-btn ub-btn--primary" :disabled="busy">保存</button
        ><button type="button" class="ub-btn ub-btn--secondary" @click="cancelPasswordChange">
          取消
        </button>
      </form>
    </div>
  </header>
</template>
<style scoped>
.admin-navigation {
  padding: 12px 16px;
  background: var(--ub-surface);
  color: var(--ub-ink);
  border-bottom: 1px solid var(--ub-hairline);
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.admin-password-mask {
  position: fixed;
  inset: 0;
  background: rgba(16, 24, 40, 0.45);
  z-index: 500;
  display: grid;
  place-items: center;
  padding: 16px;
}
.admin-password-mask form {
  width: min(100%, 440px);
  animation: admin-dialog-in 220ms var(--ub-ease-control) both;
}
@keyframes admin-dialog-in {
  from {
    opacity: 0;
    transform: translateY(8px);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
.admin-password-mask h2 {
  margin: 0 0 4px;
  font-size: var(--ub-text-xl);
  font-weight: var(--ub-weight-heading);
  letter-spacing: var(--ub-tracking-tight);
  color: var(--ub-ink);
}
.admin-password-mask label {
  display: grid;
  gap: 5px;
  margin: 12px 0;
  font-size: var(--ub-text-sm);
  font-weight: var(--ub-weight-semibold);
  color: var(--ub-ink);
}
.admin-password-mask p[role='alert'] {
  color: var(--ub-danger);
  font-size: var(--ub-text-sm);
}
.admin-password-mask .ub-btn {
  margin: 8px 8px 0 0;
}
.admin-brand {
  font-weight: var(--ub-weight-heading);
  letter-spacing: var(--ub-tracking-tight);
  color: var(--ub-ink);
  font-size: 18px;
  text-decoration: none;
  white-space: nowrap;
}
nav {
  display: flex;
  gap: 4px;
  flex: 1;
  flex-wrap: wrap;
}
nav a {
  display: inline-flex;
  align-items: center;
  min-height: var(--ub-touch-min);
  padding: 0 10px;
  color: var(--ub-sub);
  text-decoration: none;
  border-radius: var(--ub-radius-sm);
  font-size: var(--ub-text-sm);
  transition:
    background-color 160ms ease,
    color 160ms ease;
}
nav a:hover {
  background: var(--ub-blue-soft);
  color: var(--ub-link);
}
nav a.router-link-exact-active {
  background: var(--ub-blue);
  color: #fff;
  font-weight: var(--ub-weight-semibold);
}
@media (prefers-color-scheme: dark) {
  nav a.router-link-exact-active {
    background: var(--ub-blue-deep);
  }
}
@media (prefers-reduced-motion: reduce) {
  .admin-password-mask form {
    animation: none;
  }
  nav a {
    transition: none;
  }
}
@media (max-width: 640px) {
  nav {
    order: 3;
    flex-basis: 100%;
  }
  .admin-navigation > .ub-btn {
    margin-left: auto;
  }
}
</style>
