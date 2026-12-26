<script setup>
import { useRouter } from 'vue-router'
import { ref } from 'vue'
import { Search } from 'lucide-vue-next'
import { authApi } from '../../api'
import { useAuthStore } from '../../features/account/stores/auth'
import { useAppearanceStore } from '../../features/operations/stores/appearance'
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
      class="btn btn-outline btn-sm"
      type="button"
      aria-haspopup="dialog"
      @click="$emit('search', $event.currentTarget)"
    >
      <Search :size="17" aria-hidden="true" /> 页面搜索
    </button>
    <button class="btn btn-outline btn-sm" @click="changing = true">修改密码</button>
    <button class="btn btn-danger btn-sm" @click="logout">退出登录</button>
    <div v-if="changing" class="admin-password-mask">
      <form class="card" @submit.prevent="changePassword">
        <h2>修改主管理员密码</h2>
        <label
          >原密码<input
            v-model="oldPassword"
            type="password"
            autocomplete="current-password"
            required /></label
        ><label
          >新密码<input
            v-model="newPassword"
            type="password"
            autocomplete="new-password"
            minlength="8"
            maxlength="64"
            required /></label
        ><label
          >确认新密码<input
            v-model="confirmPassword"
            type="password"
            autocomplete="new-password"
            minlength="8"
            maxlength="64"
            required
        /></label>
        <p v-if="error" role="alert">{{ error }}</p>
        <button class="btn btn-primary" :disabled="busy">保存</button
        ><button type="button" class="btn btn-outline" @click="cancelPasswordChange">取消</button>
      </form>
    </div>
  </header>
</template>
<style scoped>
.admin-navigation {
  padding: 16px;
  background: var(--card);
  border-bottom: 1px solid var(--line);
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
}
.admin-password-mask {
  position: fixed;
  inset: 0;
  background: #0007;
  z-index: 500;
  display: grid;
  place-items: center;
  padding: 16px;
}
.admin-password-mask form {
  width: min(100%, 440px);
}
.admin-password-mask h2 {
  font-size: 20px;
}
.admin-password-mask label {
  display: grid;
  margin: 12px 0;
  font-size: 14px;
}
.admin-password-mask input {
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 8px;
  font-size: 14px;
}
.admin-password-mask button {
  margin-right: 8px;
}
.admin-brand {
  font-weight: 800;
  color: var(--primary);
  font-size: 20px;
  text-decoration: none;
}
nav {
  display: flex;
  gap: 8px;
  flex: 1;
  flex-wrap: wrap;
}
nav a {
  padding: 8px;
  color: var(--sub);
  text-decoration: none;
  border-radius: 8px;
  font-size: 14px;
}
nav a.router-link-exact-active {
  background: var(--primary);
  color: white;
}
@media (max-width: 640px) {
  nav {
    order: 3;
    flex-basis: 100%;
  }
  .admin-navigation > .btn {
    margin-left: auto;
  }
}
</style>
