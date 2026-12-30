<script setup>
import { ref } from 'vue'
import { roomApi } from '../api'
import { roomAccessDenied } from '../utils/roomSharing'
import { useRoomSession } from '../composables/useRoomSession'

const props = defineProps({ room: { type: Object, required: true } })
const emit = defineEmits(['changed'])
const { toast, isCurrent } = useRoomSession()
const original = props.room.sharing
const fields = ref([...original.fields])
const first = ref(original.history_from || '')
const last = ref(original.history_to || '')
const days = ref(1)
const saving = ref(false)
const labels = {
  subject: '当前科目',
  task: '当前任务标题',
  clock: '精确专注计时',
  today: '今日个人时长',
  week: '本周个人时长',
  streak: '连续学习天数',
  history: '所选日期内的个人总时长',
  ranking: '参加本房排行（只计授权后已核实的在房专注）',
}
async function save(revoke) {
  if (saving.value || original.expired) return
  saving.value = true
  const selected = revoke ? [] : fields.value
  try {
    await roomApi.updateSharing(props.room.id, {
      revision: original.revision,
      fields: selected,
      days: selected.length ? days.value : 1,
      ...(selected.includes('history')
        ? { history_from: first.value, history_to: last.value }
        : {}),
    })
    if (!isCurrent()) return
    toast(selected.length ? '已更新本房共享' : '已撤销全部额外共享')
    emit('changed', original.revision)
  } catch (error) {
    if (!isCurrent()) return
    const status = error?.status
    // A failed transport cannot tell us whether the server committed the write.
    // Only retry the read. Keep correctable input on a definite validation failure.
    if ([400, 422, 429].includes(status)) {
      toast(error.message || '未能保存，请检查设置后重试')
      return
    }
    if (roomAccessDenied(status)) {
      toast('房间访问权限已变化，正在重新确认')
    } else if (status === 409) {
      toast(error.message || '共享设置已改变，请核对后重新选择')
    } else {
      toast('暂时无法确认保存结果，请核对最新共享设置')
    }
    emit('changed', original.revision, status)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <details class="card sharing-options">
    <summary>
      本房共享设置 ·
      {{ original.fields.length ? original.fields.length + ' 项额外授权' : '仅状态' }}
    </summary>
    <p>
      仅本房已确认的成员可见。个人统计包含授权前的学习，按北京时间计算。不会共享任务清单和记录原文。
    </p>
    <p v-if="original.until">
      当前授权到 {{ new Date(original.until).toLocaleString() }}，保存后重新计时。
    </p>
    <p v-if="original.expired" role="status">额外授权已到期。刷新共享设置后可重新选择。</p>
    <form v-else @submit.prevent="save(false)">
      <label v-for="(label, key) in labels" :key="key">
        <input v-model="fields" type="checkbox" :value="key" /> {{ label }}
      </label>
      <template v-if="fields.includes('history')">
        <label>开始日期 <input v-model="first" type="date" required /></label>
        <label>结束日期 <input v-model="last" type="date" :min="first" required /></label>
      </template>
      <label v-if="fields.length"
        >有效天数 <input v-model.number="days" type="number" min="1" max="365" required
      /></label>
      <button class="btn btn-primary" :disabled="saving" type="submit">保存共享设置</button>
      <button
        v-if="original.fields.length"
        type="button"
        class="btn btn-outline"
        :disabled="saving"
        @click="save(true)"
      >
        撤销全部额外共享
      </button>
    </form>
  </details>
</template>

<style scoped>
.sharing-options {
  margin-block: 12px;
  padding: 14px;
}
summary {
  cursor: pointer;
  font-weight: 600;
}
p {
  font-size: 13px;
  margin: 10px 0;
}
label {
  display: flex;
  gap: 8px;
  align-items: center;
  min-height: 40px;
}
input {
  width: auto;
  accent-color: var(--primary);
}
button {
  margin: 8px 8px 0 0;
}
</style>
