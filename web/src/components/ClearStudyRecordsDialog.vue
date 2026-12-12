<script setup>
import { nextTick, onMounted, onBeforeUnmount, ref, useId } from 'vue'
const emit = defineEmits(['cancel', 'confirm'])
const title = useId(),
  panel = ref(null),
  cancel = ref(null),
  cloud = ref(false),
  reviewing = ref(false)
let returned = false,
  opener
onMounted(() => {
  opener = document.activeElement
  panel.value.showModal()
  cancel.value.focus({ preventScroll: true })
})
onBeforeUnmount(() => {
  if (panel.value.open) panel.value.close()
  if (opener?.isConnected) opener.focus({ preventScroll: true })
})
function backdrop(event) {
  if (event.target !== panel.value) return
  const r = panel.value.getBoundingClientRect()
  if (
    event.clientX < r.left ||
    event.clientX > r.right ||
    event.clientY < r.top ||
    event.clientY > r.bottom
  )
    dismiss()
}
function dismiss() {
  if (returned) return
  returned = true
  emit('cancel')
}
async function proceed() {
  if (returned) return
  if (cloud.value && !reviewing.value) {
    reviewing.value = true
    await nextTick()
    cancel.value?.focus({ preventScroll: true })
    return
  }
  returned = true
  emit('confirm', cloud.value)
}
</script>
<template>
  <dialog
    ref="panel"
    class="clear-records"
    :aria-labelledby="title"
    @cancel.prevent="dismiss"
    @click="backdrop"
  >
    <h2 :id="title">{{ reviewing ? '确认同步删除这些记录？' : '清空本地记录？' }}</h2>
    <p v-if="reviewing">
      {{ '将删除本机已有的专注、任务和错题。同步成功后，云端和其他设备也会移除这些记录。' }}
    </p>
    <template v-else>
      <p>
        {{
          '此处只处理本机已有的专注、任务和错题。默认仅清除已同步缓存，未同步记录或冲突记录会保留。'
        }}
      </p>
      <label
        ><input v-model="cloud" type="checkbox" />
        同时将这些记录的删除同步到云端，其他设备同步后也会移除。请先备份。</label
      >
    </template>
    <div class="clear-actions">
      <button ref="cancel" type="button" class="btn btn-outline" autofocus @click="dismiss">
        {{ '取消' }}
      </button>
      <button type="button" class="btn btn-danger" @click="proceed">
        {{ reviewing ? '确认同步删除' : cloud ? '下一步：核对云端删除' : '仅清除本机已同步缓存' }}
      </button>
    </div>
  </dialog>
</template>
<style scoped>
.clear-records {
  box-sizing: border-box;
  margin: auto;
  width: min(27rem, calc(100% - 2rem));
  max-height: calc(100dvh - 2rem);
  overflow: auto;
  padding: 1.2rem;
  color: var(--text);
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 16px;
}
.clear-records::backdrop {
  background: rgb(0 0 0 / 45%);
}
.clear-records h2 {
  font-size: 1.2rem;
}
.clear-records p,
.clear-records label {
  display: block;
  margin: 0.8rem 0;
  line-height: 1.6;
}
.clear-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
}
.clear-actions button {
  min-height: 44px;
}
</style>
