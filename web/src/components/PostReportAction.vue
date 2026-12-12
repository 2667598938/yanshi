<script setup>
import { ref } from 'vue'
import { postApi } from '../api'
const props = defineProps({ postId: Number, intake: Object })
const opened = ref(false),
  busy = ref(false),
  message = ref(''),
  reason = ref(''),
  receipt = ref(props.intake.receipt)
async function submit() {
  if (!reason.value || busy.value || receipt.value) return
  busy.value = true
  message.value = ''
  try {
    receipt.value = (await postApi.report(props.postId, reason.value)).receipt
    opened.value = false
  } catch {
    message.value = '未能确认受理结果，可重试。'
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <div class="report-control">
    <p v-if="receipt" role="status">举报已受理 · 回执 #{{ receipt }} · 待审</p>
    <button v-else-if="!opened" @click="opened = true">举报这条动态</button>
    <form v-else @submit.prevent="submit">
      <label
        >举报原因
        <select v-model="reason" required>
          <option value="" disabled>请选择</option>
          <option value="spam">垃圾信息</option>
          <option value="harassment">骚扰</option>
          <option value="privacy">隐私问题</option>
          <option value="other">其他</option>
        </select></label
      >
      <button type="submit" :disabled="!reason || busy">
        {{ busy ? '正在提交…' : '提交举报' }}
      </button>
      <button type="button" :disabled="busy" @click="opened = false">取消</button>
      <p v-if="message" role="status">{{ message }}</p>
    </form>
  </div>
</template>
<style scoped>
.report-control {
  margin-top: 12px;
}
.report-control :is(button, select) {
  min-height: 44px;
}
.report-control form {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
}
</style>
