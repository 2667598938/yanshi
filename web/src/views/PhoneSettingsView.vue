<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { authApi, publicApi } from '../api'
import { useAuthStore } from '../stores/auth'
import { useToast } from '../composables/useToast'
const router = useRouter()
const auth = useAuthStore()
const { toast } = useToast()
const enabled = ref(false),
  loaded = ref(false),
  phone = ref(''),
  code = ref(''),
  busy = ref(false)
onMounted(async () => {
  try {
    enabled.value = (await publicApi.config()).enabled_auth_channels.includes('phone')
  } catch (e) {
    toast(e.message)
  } finally {
    loaded.value = true
  }
})
async function send() {
  busy.value = true
  try {
    await authApi.bindPhoneCode(phone.value.trim())
    toast('验证码已发送，60秒后可再次发送')
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}
async function save() {
  busy.value = true
  try {
    auth.setUser(await authApi.bindPhone(phone.value.trim(), code.value))
    code.value = ''
    toast('手机号已绑定')
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <div class="ub-page ub-page--narrow c-shell c-phone">
    <button class="ub-btn ub-btn--secondary ub-btn--sm" @click="router.back()">返回</button>
    <h2 class="ub-title c-phone-title">绑定手机号</h2>
    <p class="ub-text-sub">当前：{{ auth.user?.phone || '未绑定' }}</p>
    <p v-if="!loaded" class="ub-loading"><span class="ub-spinner"></span>读取中…</p>
    <p v-else-if="!enabled" class="ub-alert ub-alert--warning">
      手机号绑定暂未开放，当前请使用邮箱账号和密码登录。
    </p>
    <div v-else class="ub-card ub-card--lg ub-arrive c-phone-card">
      <label class="ub-field"
        ><span class="ub-label">新手机号</span
        ><input
          v-model="phone"
          class="ub-input mt8"
          inputmode="tel"
          maxlength="11"
          placeholder="11位手机号"
      /></label>
      <button class="ub-btn ub-btn--secondary mt8" :disabled="busy" @click="send">
        发送验证码
      </button>
      <label class="ub-field mt16"
        ><span class="ub-label">验证码</span
        ><input v-model="code" class="ub-input mt8" inputmode="numeric" maxlength="6"
      /></label>
      <button class="ub-btn ub-btn--primary-grad mt16" :disabled="busy" @click="save">
        确认绑定
      </button>
    </div>
  </div>
</template>

<style scoped>
/* Unbound C 组：页面骨架（规范 §7） */
.c-shell {
  padding-bottom: calc(var(--tabbar-h) + 42px + env(safe-area-inset-bottom));
}
.c-nav {
  justify-content: flex-start;
}
.c-nav-title {
  font-size: clamp(20px, 2.6vw, 26px);
  font-weight: 650;
  letter-spacing: -0.02em;
  line-height: 1.25;
  color: var(--ub-ink);
}
.c-nav .c-nav-sub {
  margin-top: 2px;
  font-size: var(--ub-text-sm);
}
.c-shell :is(button, a, input, select, textarea, [tabindex]):focus-visible {
  outline: 2px solid var(--ub-focus);
  outline-offset: 3px;
}
@media (prefers-reduced-motion: reduce) {
  .c-shell :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}

.c-phone {
  max-width: 560px;
}
.c-phone-title {
  margin: 20px 0 8px;
  font-size: clamp(24px, 3.4vw, 32px);
}
.c-phone .ub-alert {
  margin-top: 16px;
}
.c-phone-card {
  display: grid;
  gap: 4px;
  margin-top: 20px;
}
.c-phone-card .ub-btn {
  justify-self: start;
}
</style>
