<script setup>
import { ref } from 'vue'
import { adminSupportApi as api } from '../api'
import { useToast } from '../composables/useToast'
defineProps({ agents: { type: Array, required: true } })
const { toast } = useToast()
const windowStart = ref(new Date().toISOString().slice(0, 10))
const start = ref(''),
  end = ref(''),
  agentId = ref(''),
  data = ref(null),
  busy = ref(false),
  cancelId = ref(null)
const fmt = (s) =>
  new Date(s).toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
async function reload(change) {
  if (busy.value || !windowStart.value) return
  busy.value = true
  try {
    if (change) await change()
    cancelId.value = null
    data.value = await api.schedules(windowStart.value)
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}
function add() {
  const from = new Date(start.value),
    to = new Date(end.value)
  if (!agentId.value || !(from < to) || to - from > 86400000) {
    toast('请选择客服及不超过 24 小时的有效班次')
    return
  }
  reload(async () => {
    await api.schedule({
      admin_id: agentId.value,
      starts_at: from.toISOString(),
      ends_at: to.toISOString(),
    })
    windowStart.value = from.toISOString().slice(0, 10)
    start.value = ''
    end.value = ''
    toast('已添加班次')
  })
}
function changeWindow() {
  data.value = null
  reload()
}
function toggle(event) {
  if (event.target.open) reload()
}
</script>
<template>
  <details class="card schedule" @toggle="toggle">
    <summary>客服排班</summary>
    <fieldset :disabled="busy">
      <p>按 UTC 起始日查看七天。班次按本机时区录入和显示，工时以实际打卡为准。</p>
      <div class="controls">
        <label>起始日 <input type="date" v-model="windowStart" @change="changeWindow" /></label
        ><button type="button" @click="reload()">刷新</button>
      </div>
      <template v-if="data">
        <p>
          自动派单{{ data.auto_dispatch ? '已开启，优先当班人员' : '未开启' }} · 时限提醒与升级{{
            data.alerts ? '已开启' : '未开启'
          }}
        </p>
        <form @submit.prevent="add" class="controls">
          <select aria-label="排班客服" required v-model.number="agentId">
            <option disabled value="">选择客服</option>
            <option v-for="a in agents" :key="a.id" :value="a.id">
              {{ a.nickname }} #{{ a.id }}
            </option>
          </select>
          <label>开始 <input type="datetime-local" v-model="start" required /></label>
          <label>结束 <input type="datetime-local" v-model="end" required /></label>
          <button type="submit">添加班次</button>
        </form>
        <p v-if="!data.items.length">这七天没有排班。</p>
        <div v-for="item in data.items" :key="item.id" class="shift controls">
          <b>{{ agents.find((a) => a.id === item.admin_id)?.nickname || '#' + item.admin_id }}</b>
          <span>{{ fmt(item.starts_at) }} 至 {{ fmt(item.ends_at) }}</span>
          <strong v-if="item.on_duty">当班中</strong>
          <template v-if="new Date(item.ends_at) > new Date()">
            <template v-if="cancelId === item.id">
              <button @click="reload(() => api.cancelSchedule(item.id))">确认取消班次</button>
              <button @click="cancelId = null">保留</button></template
            >
            <button v-else @click="cancelId = item.id">取消班次</button>
          </template>
        </div>
      </template>
    </fieldset>
  </details>
</template>
<style scoped>
.schedule {
  margin-block: 0.6rem;
  padding: 0.9rem;
  overflow-wrap: anywhere;
}
summary {
  font-weight: 600;
  cursor: pointer;
}
fieldset {
  border: 0;
  margin: 0;
  padding: 0;
  min-width: 0;
}
.controls {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  flex-wrap: wrap;
}
input,
select,
button {
  font: inherit;
  font-size: 0.9rem;
  max-width: 100%;
  color: inherit;
  border: 1px solid var(--line, #ccc);
  border-radius: 0.5rem;
  background: transparent;
  padding: 0.5rem;
}
button {
  cursor: pointer;
  color: var(--primary, #2866d2);
}
label {
  min-width: 0;
}
p,
.shift {
  font-size: 0.85rem;
}
.shift {
  border-top: 1px solid var(--line, #ddd);
  padding: 0.65rem 0;
  margin-top: 0.5rem;
}
strong {
  color: var(--primary, #2866d2);
}
</style>
