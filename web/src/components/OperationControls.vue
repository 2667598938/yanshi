<script setup>
import { computed, onMounted, ref } from 'vue'
import { ChevronDown, Headset, Mail, ReceiptText, Undo2 } from 'lucide-vue-next'
import { adminApi } from '../api'

const emit = defineEmits(['saved'])
const state = ref(null),
  draft = ref({}),
  active = ref(''),
  busy = ref(false),
  message = ref(''),
  conflict = ref(false)
const groups = [
  { key: 'support', label: '客服接单', icon: Headset },
  { key: 'mail', label: '通知邮件', icon: Mail },
  { key: 'checks', label: '自动对账', icon: ReceiptText },
]
const fields = {
  first_minutes: ['新工单多久内要回复', 1, 10080, '分钟', [15, 30, 60]],
  resolution_minutes: ['多久内要解决', 1, 43200, '分钟', [240, 720, 1440]],
  mail_batch: ['每次最多发', 1, 100, '封', [5, 20, 50]],
  check_days: ['回查最近', 1, 31, '天', [1, 7, 30]],
  check_batch: ['每次最多查', 1, 20, '笔', [2, 4, 10]],
  check_interval_minutes: ['两次至少间隔', 1, 1440, '分钟', [1, 15, 60]],
}
const toggles = {
  auto_dispatch: ['自动分配新工单', '手动分配', '自动分配'],
  alerts: ['提醒客服处理即将到期和超时的工单', '关闭提醒', '开启提醒'],
  mail_paused: ['暂停发送通知邮件', '正常发送', '暂停发送'],
  checks_paused: ['暂停自动对账', '按计划查询', '暂停查询'],
}
const options = {
  support: ['auto_dispatch', 'alerts', 'first_minutes', 'resolution_minutes'],
  mail: ['mail_paused', 'mail_batch'],
  checks: ['checks_paused', 'check_days', 'check_batch', 'check_interval_minutes'],
}
const minutes = (n) =>
  n % 1440 === 0 ? n / 1440 + ' 天' : n % 60 === 0 ? n / 60 + ' 小时' : n + ' 分钟'
function describe(k, v) {
  if (toggles[k]) return toggles[k][v ? 2 : 1]
  return fields[k][3] === '分钟' ? minutes(v) : v + ' ' + fields[k][3]
}
function summary(k, v) {
  if (k === 'support')
    return [
      describe('auto_dispatch', v.auto_dispatch),
      minutes(v.first_minutes) + '内回复',
      minutes(v.resolution_minutes) + '内解决',
    ].join(' · ')
  if (k === 'mail')
    return v.mail_paused ? '已暂停，待发邮件保留' : '每次最多发送 ' + v.mail_batch + ' 封'
  if (!state.value.checks_enabled) return '支付渠道尚未允许查单'
  return v.checks_paused
    ? '已暂停自动查询'
    : '回查最近 ' + v.check_days + ' 天 · 每次最多 ' + v.check_batch + ' 笔'
}
const changes = computed(() =>
  state.value
    ? Object.keys(draft.value)
        .filter((k) => state.value.values[k] !== draft.value[k])
        .map((k) => {
          const name = (fields[k] || toggles[k])[0]
          return (
            name +
            '，从“' +
            describe(k, state.value.values[k]) +
            '”改为“' +
            describe(k, draft.value[k]) +
            '”'
          )
        })
    : [],
)
const problem = computed(() => {
  if (!state.value) return ''
  for (const [k, [name, min, max, unit]] of Object.entries(fields)) {
    const v = draft.value[k]
    if (!Number.isInteger(v) || v < min || v > max)
      return name + '请填 ' + min + ' 到 ' + max + ' 之间的整数，单位为' + unit
  }
  if (draft.value.first_minutes > draft.value.resolution_minutes)
    return '解决问题的时间不能早于首次回复时间'
  return ''
})
function reset(data) {
  state.value = data
  draft.value = { ...data.values }
  active.value = ''
  conflict.value = false
}
async function load() {
  busy.value = true
  message.value = ''
  try {
    reset(await adminApi.operationPolicy())
  } catch {
    message.value = '暂时读不到运营设置，请稍后重试。'
  } finally {
    busy.value = false
  }
}
async function save() {
  if (busy.value || conflict.value || problem.value || !changes.value.length) return
  busy.value = true
  try {
    reset(
      await adminApi.saveOperationPolicy({
        values: { ...draft.value },
        expected_revision: state.value.revision,
        reason: changes.value.join('。').slice(0, 180),
      }),
    )
    message.value = '已保存，新的设置已生效。'
    emit('saved')
  } catch (e) {
    conflict.value = e.status === 409
    message.value = conflict.value
      ? '其他人刚改过设置。你的选择还在，请先核对，再重新读取。'
      : e.message
  } finally {
    busy.value = false
  }
}
function restore() {
  draft.value = { ...state.value.previous }
  message.value = ''
}
function toggle(key) {
  active.value = active.value === key ? '' : key
  if (!conflict) message.value = ''
}
onMounted(load)
</script>

<template>
  <section class="controls card" aria-label="常用操作">
    <div class="heading">
      <h3>常用操作</h3>
      <button v-if="state?.previous" class="restore" :disabled="busy || conflict" @click="restore">
        <Undo2 :size="15" />恢复上次设置
      </button>
    </div>
    <template v-if="state">
      <div v-for="g in groups" :key="g.key" class="topic">
        <button class="topic-entry" :aria-expanded="active === g.key" @click="toggle(g.key)">
          <component :is="g.icon" :size="21" aria-hidden="true" />
          <span
            ><b>{{ g.label }}</b
            ><small>{{ summary(g.key, state.values) }}</small></span
          >
          <ChevronDown :size="18" aria-hidden="true" />
        </button>
        <fieldset v-if="active === g.key" :disabled="busy">
          <p v-if="g.key === 'support'">
            时限只对新工单生效，已有工单的约定不变。有排班时优先交给当班客服。
          </p>
          <p v-else-if="g.key === 'mail'">
            暂停后不再领取下一批。已排队的邮件保留，验证码和找回密码照常发送。
          </p>
          <p v-else>
            只查询支付和退款记录，不会扣款或退款。{{
              state.checks_enabled ? '' : '支付渠道尚未允许查单，可以先保存计划。'
            }}
          </p>
          <template v-for="k in options[g.key]" :key="k">
            <label v-if="toggles[k]" class="choice">
              <input
                type="checkbox"
                v-model="draft[k]"
                :disabled="k === 'alerts' && !state.alerts_enabled"
              />
              {{ k === 'alerts' && !state.alerts_enabled ? '系统暂未开放工单提醒' : toggles[k][0] }}
            </label>
            <div v-else class="setting">
              <span>{{ fields[k][0] }}</span>
              <div class="choices">
                <button
                  v-for="v in fields[k][4]"
                  :key="v"
                  :aria-pressed="draft[k] === v"
                  @click="draft[k] = v"
                >
                  {{ describe(k, v) }}
                </button>
                <details :open="!fields[k][4].includes(draft[k])">
                  <summary>自定</summary>
                  <label
                    ><input
                      type="number"
                      v-model.number="draft[k]"
                      :aria-label="fields[k][0]"
                      :min="fields[k][1]"
                      :max="fields[k][2]"
                    />
                    {{ fields[k][3] }}</label
                  >
                </details>
              </div>
            </div>
          </template>
        </fieldset>
      </div>
      <div v-if="changes.length" class="preview">
        <b>确认这次修改</b>
        <p v-if="problem" role="alert">{{ problem }}</p>
        <ul v-else>
          <li v-for="item in changes" :key="item">{{ item }}</li>
        </ul>
        <button class="btn btn-primary" :disabled="busy || !!problem || conflict" @click="save">
          确认保存
        </button>
        <button class="btn btn-ghost" :disabled="busy" @click="draft = { ...state.values }">
          放弃修改
        </button>
      </div>
    </template>
    <p v-if="message" role="status">{{ message }}</p>
    <button v-if="!state || conflict" class="btn btn-outline" @click="load" :disabled="busy">
      {{ busy ? '正在读取…' : '重新读取' }}
    </button>
  </section>
</template>
<style scoped>
.controls {
  padding: 1.2rem;
  margin: 1rem 0;
  line-height: 1.55;
}
.heading,
.topic-entry,
.restore,
.choices,
.choice,
.setting {
  display: flex;
  align-items: center;
  gap: 0.65rem;
}
.heading,
.setting {
  justify-content: space-between;
  flex-wrap: wrap;
}
h3 {
  margin: 0;
}
.heading {
  padding-bottom: 0.7rem;
}
.topic {
  border-top: 1px solid var(--line, #e1e7e4);
}
.topic-entry,
.restore,
.choices button {
  font: inherit;
  border: 0;
  background: none;
  color: inherit;
  cursor: pointer;
}
.restore,
.choices button,
summary {
  font-size: 0.86rem;
}
.topic-entry {
  width: 100%;
  text-align: left;
  padding: 0.9rem 0;
}
.topic-entry span {
  flex: 1;
}
.topic-entry[aria-expanded='true'] svg:last-child {
  transform: rotate(180deg);
}
.topic-entry svg:first-child,
.restore {
  color: var(--primary, #27654f);
}
small,
p {
  display: block;
  font-size: 0.86rem;
  color: var(--muted, #52645e);
}
fieldset {
  border: 0;
  margin: 0;
  padding: 0 0 0.9rem;
  min-width: 0;
}
fieldset p {
  margin: 0 0 0.6rem;
}
.choice,
.setting {
  padding: 0.5rem 0;
  font-size: 0.93rem;
}
.choice input {
  width: 18px;
  height: 18px;
  accent-color: #256047;
}
.choices {
  flex-wrap: wrap;
  gap: 0.4rem;
}
.choices button,
summary,
input[type='number'] {
  border: 1px solid var(--line, #d6e1db);
  padding: 0.45rem 0.75rem;
  border-radius: 9px;
  cursor: pointer;
}
.choices button[aria-pressed='true'] {
  color: white;
  background: #246246;
  border-color: #246246;
}
input[type='number'] {
  width: 6rem;
  color: inherit;
  background: none;
  cursor: text;
}
details[open] {
  flex-basis: 100%;
}
details[open] summary {
  border: 0;
  padding-left: 0;
}
.preview {
  padding: 1rem;
  background: var(--bg, #f5f8f5);
  border-radius: 12px;
  font-size: 0.9rem;
}
.preview ul {
  padding-left: 1rem;
}
@media (max-width: 520px) {
  .setting {
    align-items: flex-start;
    flex-direction: column;
  }
  .choices button,
  summary {
    padding: 0.5rem;
  }
}
</style>
