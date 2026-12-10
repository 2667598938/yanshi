<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, Ticket, Check, ShieldCheck, Sparkles, Crown } from 'lucide-vue-next'
import { useAuthStore } from '../stores/auth'
import { vipApi } from '../api'
import { useToast } from '../composables/useToast'

const router = useRouter()
const auth = useAuthStore()
const { toast } = useToast()

const code = ref('')
const submitting = ref(false)

const benefits = [
  'AI 问答权限，按每日预算与服务商额度使用',
  '功能申请免人工审批，以站点开放状态为准',
  '个人中心 VIP 专属标识',
  '发布网盘资料、查看资料完整链接',
]

async function activate() {
  const value = code.value.trim().toUpperCase()
  if (!value) return toast('请输入邀请码')
  submitting.value = true
  try {
    const data = await vipApi.redeem(value)
    if (auth.user) {
      auth.setUser({
        ...auth.user,
        is_vip: data.is_vip,
        vip_until: data.vip_until,
        vip_permanent: !!data.vip_permanent,
      })
    }
    toast(`已开通 ${data.granted_days} 天 VIP`)
    router.replace('/vip')
  } catch (e) {
    toast(e.message)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="ub-page ub-page--narrow c-shell">
    <div class="ub-page-head c-nav">
      <button class="ub-icon-btn" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div class="c-nav-title">开通 VIP</div>
    </div>

    <div class="c-body ub-arrive">
      <div class="hero">
        <h1>输入邀请码<br />立即解锁全部功能</h1>
        <p>邀请码由管理员发放，一次性核销</p>
      </div>

      <div class="ub-card form-card">
        <input
          v-model="code"
          class="ub-input code-input ub-num"
          maxlength="32"
          placeholder="XXXX-XXXX"
          @keyup.enter="activate"
        />
        <p class="ub-field-hint hint">不区分大小写，已使用的邀请码不能再次核销</p>
        <button
          class="ub-btn ub-btn--primary-grad ub-btn--block"
          :disabled="submitting"
          @click="activate"
        >
          <Ticket :size="18" />{{ submitting ? '激活中…' : '立即激活' }}
        </button>
      </div>

      <div class="ub-card rights">
        <div class="rights-title">VIP 权益</div>
        <div v-for="(b, i) in benefits" :key="b" class="right-row">
          <span class="right-ic">
            <component :is="[Sparkles, ShieldCheck, Crown, Ticket][i]" :size="16" />
          </span>
          <span>{{ b }}</span>
          <Check :size="15" class="right-check" />
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.hero {
  padding: 14px 4px 6px;
}
.hero h1 {
  margin: 0;
  font-size: clamp(26px, 4vw, 34px);
  line-height: 1.3;
  font-weight: 650;
  letter-spacing: -0.03em;
  color: var(--ub-ink);
}
.hero p {
  margin: 9px 0 0;
  font-size: 14px;
  color: var(--ub-sub);
}
.form-card {
  margin-top: 22px;
}
.code-input {
  height: 56px;
  padding: 0 16px;
  font-size: 20px;
  font-weight: 650;
  letter-spacing: 4px;
  text-align: center;
  text-transform: uppercase;
}

.code-input::placeholder {
  color: var(--ub-faint);
  letter-spacing: 4px;
}
.hint {
  margin: 9px 2px 16px;
  font-size: 12px;
  color: var(--ub-faint);
}
.rights {
  margin-top: 14px;
  padding: 16px 16px 6px;
}
.rights-title {
  font-size: 14px;
  font-weight: 700;
  margin-bottom: 6px;
}
.right-row {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 11px 0;
  border-bottom: 1px solid var(--ub-hairline);
  font-size: 14px;
  color: var(--ub-ink);
}
.right-row:last-child {
  border-bottom: none;
}
.right-ic {
  width: 32px;
  height: 32px;
  border-radius: 10px;
  background: var(--ub-warning-soft);
  color: var(--ub-warning);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.right-check {
  margin-left: auto;
  color: var(--ub-success);
  flex-shrink: 0;
}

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
.c-shell .c-nav,
.c-shell .c-body {
  width: 100%;
  max-width: 720px;
  margin-inline: auto;
}

.hero {
  padding: 8px 0 4px;
}
.hero p {
  color: var(--ub-sub);
  font-size: 15px;
}
.form-card {
  margin-top: 20px;
}
.hint {
  margin: 9px 2px 16px;
}
.rights {
  margin-top: 16px;
  padding: 20px 20px 8px;
}
.rights-title {
  font-size: 16px;
  font-weight: 650;
  color: var(--ub-ink);
}
.right-row {
  min-height: 56px;
  border-bottom-color: var(--ub-hairline);
  color: var(--ub-ink);
  font-size: 15px;
}
.right-ic {
  background: var(--ub-blue-soft);
  color: var(--ub-link);
}
.right-check {
  color: var(--ub-success);
}
</style>
