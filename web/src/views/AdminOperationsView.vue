<script setup>
import './admin-unbound.css'
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { adminApi } from '../api'
import { useToast } from '../composables/useToast'
import { mdWeekLabel } from '../utils/date'
const router = useRouter(),
  { toast } = useToast(),
  config = ref(null),
  logs = ref([]),
  diagnostics = ref(null),
  busy = ref(false),
  revision = ref(0)
const logAction = ref(''),
  logActor = ref(''),
  moreLogs = ref(true)
const passwordOnly = ref(true)
function clampStep(target, key, delta, min, max) {
  target[key] = Math.max(min, Math.min(max, (Number(target[key]) || 0) + delta))
}
const examDateLabel = computed(() => {
  if (!config.value?.exam_date) return ''
  try {
    return mdWeekLabel(config.value.exam_date)
  } catch {
    return ''
  }
})
async function loadLogs(append = false) {
  try {
    const rows = await adminApi.auditLogs(100, {
      action: logAction.value,
      ...(logActor.value ? { actor_id: Number(logActor.value) } : {}),
      ...(append && logs.value.length ? { before_id: logs.value.at(-1).id } : {}),
    })
    logs.value = append ? [...logs.value, ...rows] : rows
    moreLogs.value = rows.length === 100
  } catch (e) {
    toast(e.message)
  }
}
const batch = ref({ count: 5, remark: '', expires_days: 7, vip_days: 30 }),
  codes = ref([])
async function load() {
  try {
    const [c, l, d] = await Promise.all([
      adminApi.config(),
      adminApi.auditLogs(100),
      adminApi.diagnostics(),
    ])
    config.value = c.values
    passwordOnly.value = c.auth_password_only !== false
    revision.value = c.revision
    logs.value = l
    diagnostics.value = d
  } catch (e) {
    toast(e.message)
  }
}
async function save() {
  busy.value = true
  try {
    const body = { ...config.value, expected_revision: revision.value }
    if (passwordOnly.value) delete body.registration_open
    const result = await adminApi.updateConfig(body)
    revision.value = result.revision
    toast('配置已保存')
  } catch (e) {
    toast(e.message)
    if (e.status === 409) toast('你的输入仍保留，请复制后重新载入比较')
  } finally {
    busy.value = false
  }
}
async function generate() {
  busy.value = true
  try {
    codes.value = await adminApi.batchInvites(batch.value)
    toast(`已生成${codes.value.length}个，可导出CSV`)
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}
function exportCodes() {
  const cell = (v) =>
    '"' +
    String(v ?? '')
      .replace(/^[=+@-]/, "'" + '$&')
      .replaceAll('"', '""') +
    '"'
  const text = [
    '邀请码,备注,VIP天数,到期日',
    ...codes.value.map((row) =>
      [row.code, row.remark, row.vip_days, row.expires_at].map(cell).join(','),
    ),
  ].join('\r\n')
  const url = URL.createObjectURL(new Blob(['\uFEFF' + text], { type: 'text/csv;charset=utf-8' })),
    a = document.createElement('a')
  a.href = url
  a.download = 'yanshi-invites.csv'
  a.click()
  URL.revokeObjectURL(url)
}
onMounted(load)
</script>
<template>
  <div class="page ub-studio ub-page ub-admin">
    <button class="ub-btn ub-btn--secondary" @click="router.back()">返回后台</button>
    <h2>设置、日志与运行状态</h2>
    <div v-if="config" class="ub-card">
      <h3>站点配置 · 版本{{ revision }}</h3>
      <p class="card-desc">改完点保存配置，新注册的账号会按这里来。</p>
      <label class="field ub-field"
        ><span class="f-label ub-label">站名</span
        ><input v-model="config.site_name" class="ub-input" maxlength="60"
      /></label>
      <div class="switch-row">
        <span class="switch-copy"
          ><strong>开放注册</strong
          ><small>{{
            passwordOnly ? '内测仅账号密码，账号由管理员创建' : '仍受部署账号上限约束'
          }}</small></span
        ><button
          type="button"
          class="switch"
          role="switch"
          :aria-checked="!passwordOnly && config.registration_open"
          :class="{ on: !passwordOnly && config.registration_open }"
          :disabled="passwordOnly"
          @click="config.registration_open = !config.registration_open"
        >
          <i></i>
        </button>
      </div>
      <div class="field ub-field">
        <span class="f-label ub-label">新账号默认年份</span>
        <div class="stepper">
          <button
            type="button"
            aria-label="减一年"
            @click="config.exam_year = (Number(config.exam_year) || 2028) - 1"
          >
            −</button
          ><span class="tnum">{{ config.exam_year }}</span
          ><button
            type="button"
            aria-label="加一年"
            @click="config.exam_year = (Number(config.exam_year) || 2028) + 1"
          >
            ＋
          </button>
        </div>
      </div>
      <label class="field ub-field"
        ><span class="f-label ub-label">新成员初试示例日期</span
        ><input v-model="config.exam_date" type="date" class="ub-input" /><span
          v-if="examDateLabel"
          class="date-hint"
          >{{ examDateLabel }}</span
        ></label
      >
      <p>
        仅用于新账号资料及首次初始化的节点示例；出分示例为次年2月20日，都不是官方日期。已经初始化的个人节点不受影响。
      </p>
      <div class="btn-row">
        <button class="ub-btn ub-btn--primary" :disabled="busy" @click="save">保存配置</button
        ><button class="ub-btn ub-btn--secondary" :disabled="busy" @click="load">重新载入</button>
      </div>
    </div>
    <div class="ub-card mt16">
      <h3>批量邀请码</h3>
      <p class="card-desc">一次生成一批邀请码，生成后可以导出 CSV 发出去。</p>
      <div class="field ub-field">
        <span class="f-label ub-label">数量（1–100）</span>
        <div class="stepper">
          <button type="button" aria-label="减少" @click="clampStep(batch, 'count', -1, 1, 100)">
            −</button
          ><span class="tnum">{{ batch.count }}</span
          ><button type="button" aria-label="增加" @click="clampStep(batch, 'count', 1, 1, 100)">
            ＋
          </button>
        </div>
      </div>
      <label class="field ub-field"
        ><span class="f-label ub-label">备注</span
        ><input v-model="batch.remark" class="ub-input" maxlength="200"
      /></label>
      <div class="field ub-field">
        <span class="f-label ub-label">邀请码有效天数</span>
        <div class="stepper">
          <button
            type="button"
            aria-label="减少"
            @click="clampStep(batch, 'expires_days', -1, 1, 365)"
          >
            −</button
          ><span class="tnum">{{ batch.expires_days }} 天</span
          ><button
            type="button"
            aria-label="增加"
            @click="clampStep(batch, 'expires_days', 1, 1, 365)"
          >
            ＋
          </button>
        </div>
      </div>
      <div class="field ub-field">
        <span class="f-label ub-label">附赠VIP天数（0＝仅注册，不授予VIP）</span>
        <div class="stepper">
          <button
            type="button"
            aria-label="减少"
            @click="clampStep(batch, 'vip_days', -1, 0, 3650)"
          >
            −</button
          ><span class="tnum">{{ batch.vip_days }} 天</span
          ><button
            type="button"
            aria-label="增加"
            @click="clampStep(batch, 'vip_days', 1, 0, 3650)"
          >
            ＋
          </button>
        </div>
      </div>
      <div class="btn-row">
        <button class="ub-btn ub-btn--primary" :disabled="busy" @click="generate">生成</button
        ><button class="ub-btn ub-btn--secondary" :disabled="!codes.length" @click="exportCodes">
          导出本批CSV
        </button>
      </div>
      <p v-if="!codes.length" class="ub-empty">还没生成过邀请码</p>
      <div v-for="code in codes" :key="code.id" class="code-row">
        <span class="code tnum">{{ code.code }}</span><span>{{
          code.vip_days ? 'VIP ' + code.vip_days + '天' : '仅注册，不赠VIP'
        }}</span>
      </div>
    </div>
    <div v-if="diagnostics" class="ub-card mt16">
      <h3>运行诊断</h3>
      <div class="diag-row">
        <span>数据库</span
        ><span class="ub-tag" :class="diagnostics.database_ready ? 'ok' : 'bad'">{{
          diagnostics.database_ready ? '就绪' : '未就绪'
        }}</span>
      </div>
      <div class="diag-row">
        <span>图片存储</span><span>{{ diagnostics.image_storage }}</span>
      </div>
      <div class="diag-row">
        <span>SMTP 邮件</span
        ><span class="ub-tag" :class="diagnostics.smtp_configured ? 'ok' : 'bad'">{{
          diagnostics.smtp_configured ? '已配置' : '未配置'
        }}</span>
      </div>
      <div class="diag-row">
        <span>七牛</span
        ><span class="ub-tag" :class="diagnostics.qiniu_configured ? 'ok' : 'bad'">{{
          diagnostics.qiniu_configured ? '已配置' : '未配置'
        }}</span>
      </div>
      <div class="diag-row">
        <span>账号上限</span><span>{{ diagnostics.account_max_users }}</span>
      </div>
      <div class="diag-row">
        <span>登录渠道</span><span>{{ diagnostics.auth_channels?.join('、') }}</span>
      </div>
      <p>配置就绪不等于真实联调通过。</p>
    </div>
    <div class="ub-card mt16">
      <h3>操作日志</h3>
      <div class="log-tools">
        <input v-model="logAction" class="ub-input" placeholder="操作名称筛选" /><input
          v-model="logActor"
          class="ub-input"
          type="number"
          placeholder="操作人ID（可选）"
        /><button class="ub-btn ub-btn--secondary" @click="loadLogs(false)">查询</button>
      </div>
      <div v-if="!logs.length" class="ub-empty">还没有操作日志，管理员的操作会记在这里</div>
      <div v-for="row in logs" :key="row.id" class="log-row">
        <div class="log-head">
          {{ row.created_at }} · 操作人{{ row.actor_id ?? '历史未记录' }} · 目标{{
            row.user_id ?? '平台'
          }}
          · {{ row.action }}
        </div>
        <div v-if="row.detail" class="detail">{{ row.detail }}</div>
      </div>
      <button v-if="moreLogs && logs.length" class="ub-btn ub-btn--secondary" @click="loadLogs(true)">
        加载更早日志
      </button>
    </div>
  </div>
</template>
<style scoped>
.ub-card h3 {
  margin: 0 0 4px;
}
.card-desc {
  font-size: 13px;
  color: var(--ub-sub);
  margin: 0 0 12px;
}
.field {
  display: block;
  margin: 12px 0;
}
.f-label {
  display: block;
  font-size: 14px;
  font-weight: var(--ub-weight-heading);
  margin-bottom: 6px;
}
.date-hint {
  display: block;
  font-size: 13px;
  color: var(--ub-blue);
  margin-top: 6px;
}
.switch-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 0;
  border-top: 1px solid var(--ub-border);
  border-bottom: 1px solid var(--ub-border);
  margin: 12px 0;
}
.switch-copy {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.switch-copy strong {
  font-size: 14px;
}
.switch-copy small {
  font-size: 12px;
  color: var(--ub-faint);
}
.switch {
  width: 48px;
  height: 28px;
  border-radius: 999px;
  border: none;
  background: rgba(148, 163, 184, 0.4);
  position: relative;
  cursor: pointer;
  flex-shrink: 0;
  padding: 0;
}
.switch i {
  position: absolute;
  top: 3px;
  left: 3px;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  background: var(--ub-surface);
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.2);
  transition: left 0.18s ease;
}
.switch.on {
  background: linear-gradient(115deg, var(--ub-blue-deep), var(--ub-blue-bright));
}
.switch.on i {
  left: 23px;
}
.switch:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}
.stepper {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1.5px solid var(--ub-border);
  border-radius: 12px;
  padding: 4px;
  background: var(--ub-surface);
}
.stepper button {
  width: 34px;
  height: 34px;
  border: none;
  border-radius: 9px;
  background: var(--ub-blue-soft);
  color: var(--ub-blue);
  font-size: 17px;
  font-weight: var(--ub-weight-heading);
  cursor: pointer;
}
.stepper span {
  min-width: 64px;
  text-align: center;
  font-size: 15px;
  font-weight: var(--ub-weight-heading);
}
.btn-row {
  display: flex;
  gap: 8px;
  margin-top: 12px;
}
.btn-row .ub-btn {
  flex: 1;
}
.code-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 0;
  border-top: 1px solid var(--ub-border);
  font-size: 14px;
}
.code-row .code {
  font-weight: var(--ub-weight-heading);
  letter-spacing: 1px;
}
.diag-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 9px 0;
  border-top: 1px solid var(--ub-border);
  font-size: 14px;
}
.diag-row:first-of-type {
  border-top: none;
}
.ub-tag {
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 999px;
  font-weight: var(--ub-weight-heading);
}
.ub-tag.ok {
  background: var(--ub-success-soft);
  color: var(--ub-success);
}
.ub-tag.bad {
  background: var(--ub-danger-soft);
  color: var(--ub-danger);
}
.log-tools {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 6px;
}
.log-tools .ub-input {
  flex: 1;
  min-width: 140px;
}
.log-row {
  padding: 10px 0;
  border-top: 1px solid var(--ub-border);
}
.log-head {
  font-size: 13px;
  font-weight: var(--ub-weight-heading);
  line-height: 1.5;
}
.detail {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-size: 13px;
  color: var(--ub-sub);
  line-height: 1.6;
  margin-top: 4px;
}
p {
  font-size: 14px;
  line-height: 1.6;
}
.ub-empty {
  text-align: center;
  color: var(--ub-faint);
  font-size: 14px;
  padding: 18px 0;
}
</style>

<style scoped>
.ub-studio{min-width:0;}.ub-studio .ub-card{border:1px solid var(--ub-border);border-radius:15px;}.ub-studio :is(button,input,select,textarea,a):focus-visible{outline:2px solid var(--ub-blue);outline-offset:3px;}.ub-studio :is(.primary,.ghost,.danger,.ub-btn--primary,.ub-btn--secondary){min-height:38px;transition:background-color .18s,border-color .18s;}.ub-studio :is(.actions,.end,.row-actions){gap:8px;flex-wrap:wrap;}.ub-studio :is(.form,.field-group,.grid,.grid2)>*{min-width:0;}@media(max-width:520px){.ub-studio :is(input:not([type=checkbox]):not([type=radio]):not([type=color]):not([type=range]),select,textarea){font-size:16px;max-width:100%;}.ub-studio .ub-card{padding-inline:12px;}}@media(prefers-reduced-motion:reduce){.ub-studio :where(*,*::before,*::after){animation:none!important;transition:none!important;}}
.ub-studio .switch-row{padding-block:12px;border-bottom:1px solid var(--ub-border);}.ub-studio .switch-copy{min-width:0;}.ub-studio .diag-row,.ub-studio .log-row{gap:10px;padding-block:12px;}.ub-studio .log-head{flex-wrap:wrap;gap:8px;}.ub-studio .detail,.ub-studio .code{overflow-wrap:anywhere;}.ub-studio .code{font-variant-numeric:tabular-nums;}.ub-studio :is(.btn-row,.log-tools){flex-wrap:wrap;gap:8px;}
</style>
