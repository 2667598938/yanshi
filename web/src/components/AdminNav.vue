<script setup>
import { useRouter } from 'vue-router'
import { computed, ref } from 'vue'
import {
  Search,
  LayoutDashboard,
  Gauge,
  Users,
  Library,
  School,
  Palette,
  Megaphone,
  Bell,
  Contact,
  Receipt,
  Banknote,
  Headphones,
  CircleHelp,
  Mail,
  Settings,
  Bot,
  Menu,
  X,
  KeyRound,
  LogOut,
} from 'lucide-vue-next'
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
const expanded = ref(false)
const toggle = ref(null)
function closeMenu() {
  if (!expanded.value) return
  expanded.value = false
  toggle.value?.focus()
}
const activePath = computed(() => {
  const { name, path } = router.currentRoute.value
  return name === 'admin-manual-order' ? '/admin/manual-orders' : path
})
const groups = [
  [
    '工作台',
    [
      ['/admin', '管理概览', LayoutDashboard],
      ['/admin/operations', '日常运营', Settings],
      ['/admin/cockpit', '运营概况', Gauge],
      ['/admin/segments', '用户分群', Users],
    ],
  ],
  [
    '内容与运营',
    [
      ['/admin/resources', '资料审核', Library],
      ['/admin/schools', '院校管理', School],
      ['/admin/marketing', '办活动', Megaphone],
      ['/admin/notices', '发公告', Bell],
      ['/admin/contacts', '运营联系方式', Contact],
      ['/admin/help', '帮助中心管理', CircleHelp],
    ],
  ],
  [
    '交易与服务',
    [
      ['/admin/commerce', '商品与收款', Banknote],
      ['/admin/manual-orders', '人工订单', Receipt],
      ['/admin/support', '客服工单', Headphones],
    ],
  ],
  [
    '系统',
    [
      ['/admin/appearance', '网站装修', Palette],
      ['/admin/email-jobs', '邮件任务', Mail],
    ],
  ],
]
const aiRoute = '/admin/ai'
const hasAiRoute = () =>
  router.getRoutes().some(({ path, meta }) => path === aiRoute && meta.requiresAdmin)
async function logout() {
  if ((await auth.logout()) !== false) await router.replace('/login')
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
  <header class="admin-navigation" @keydown.esc="closeMenu">
    <router-link to="/admin" class="admin-brand" @click="expanded = false"
      >{{ appearance.config.brand_name }} <small>管理后台</small></router-link
    >
    <button
      type="button"
      class="admin-search"
      aria-label="页面搜索"
      aria-haspopup="dialog"
      @click="$emit('search', $event.currentTarget)"
    >
      <Search :size="17" aria-hidden="true" /><span>页面搜索</span>
    </button>
    <button
      ref="toggle"
      class="admin-toggle"
      type="button"
      :aria-expanded="expanded"
      aria-controls="admin-index"
      aria-label="后台导航"
      @click="expanded = !expanded"
    >
      <component :is="expanded ? X : Menu" :size="21" />
    </button>
    <div id="admin-index" :class="{ expanded }">
      <nav class="unbound-admin-links" aria-label="主管理员后台导航">
        <template v-for="[title, links] of groups" :key="title">
          <strong>{{ title }}</strong>
          <router-link
            v-for="[to, label, icon] in links"
            :key="to"
            :to="to"
            :aria-current="activePath === to ? 'page' : undefined"
            @click="expanded = false"
            ><component :is="icon" :size="17" />{{ label }}</router-link
          >
        </template>
        <router-link v-if="hasAiRoute()" :to="aiRoute" @click="expanded = false"
          ><Bot :size="17" />AI 管理</router-link
        >
      </nav>
      <div class="admin-actions">
        <button type="button" @click="changing = true"><KeyRound :size="16" />修改密码</button>
        <button type="button" @click="logout"><LogOut :size="16" />退出登录</button>
      </div>
    </div>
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

.admin-navigation {
  padding: 18px 14px 8px;
  background: #103f35;
  color: #fff;
  display: flex;
  gap: 12px;
  flex-direction: column;
  z-index: 230;
}
.admin-brand {
  font-weight: 800;
  display: flex;
  align-items: center;
  gap: 9px;
  font-size: 19px;
  padding-inline: 6px;
  overflow-wrap: anywhere;
}
.admin-brand small {
  font-size: 12px;
  font-weight: 500;
  color: #dbebe0;
  white-space: nowrap;
}
.admin-navigation :is(a, button) {
  color: inherit;
  text-decoration: none;
  cursor: pointer;
}
.admin-navigation :is(.admin-toggle, .admin-search, .admin-actions button) {
  font-size: 13px;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 10px;
  border-radius: 10px;
  background: #ffffff12;
  border: 0;
}
.admin-navigation button.admin-toggle {
  display: none;
}
#admin-index {
  display: flex;
  min-height: 0;
  flex: 1;
  flex-direction: column;
}
#admin-index .unbound-admin-links {
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex: 1;
  overflow-y: auto;
  overflow-x: hidden;
  scrollbar-width: thin;
  flex-wrap: nowrap;
  align-items: stretch;
  justify-content: start;
  text-align: left;
}
#admin-index strong {
  color: #9fbeb5;
  font-size: 11px;
  margin: 10px 12px 4px;
}
#admin-index a {
  display: flex;
  gap: 10px;
  align-items: center;
  padding: 9px 12px;
  line-height: 1.5;
  border-radius: 10px;
  font-size: 14px;
  flex-shrink: 0;
}
#admin-index a:hover,
.admin-navigation button:hover {
  background-color: #ffffff16;
}
#admin-index a[aria-current='page'] {
  background: var(--sun);
  color: #17382e;
  font-weight: 700;
}
.admin-navigation .admin-actions {
  display: flex;
  justify-content: space-between;
  padding-top: 8px;
  border-top: 1px solid #ffffff23;
}
.admin-navigation .admin-actions button {
  padding: 9px 7px;
  background: none;
}
.admin-navigation .admin-password-mask {
  color: var(--ink);
}
@media (min-width: 1080px) {
  .admin-navigation {
    position: fixed;
    inset: 0 auto 0 0;
    width: var(--admin-width);
  }
}
@media (max-width: 1079px) {
  .admin-navigation {
    flex-flow: row wrap;
    align-items: center;
    padding: 10px 14px;
    gap: 8px;
  }
  .admin-brand {
    min-width: 0;
    flex: 1;
    font-size: 17px;
  }
  .admin-navigation button.admin-toggle {
    display: flex;
  }
  .admin-search span {
    display: none;
  }
  #admin-index {
    flex: 1 1 100%;
    max-height: 72dvh;
  }
  #admin-index:not(.expanded) {
    display: none;
  }
  #admin-index .unbound-admin-links {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 145px), 1fr));
  }
  #admin-index strong {
    grid-column: 1/-1;
  }
  #admin-index a {
    font-size: 13px;
    padding: 9px;
    gap: 6px;
  }
}
</style>
