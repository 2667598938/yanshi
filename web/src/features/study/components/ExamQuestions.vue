<script setup>
import { computed, ref, watch } from 'vue'

const props = defineProps({
  answer: { type: String, required: true },
  editable: Boolean,
})
const emit = defineEmits(['append', 'jump'])
const number = ref('')
const notice = ref('')
// 只识别独占一行的题号。索引按文本位置生成，永不重排、覆盖或自动修改原稿。
const sections = computed(() => {
  const matches = Array.from(props.answer.matchAll(/^【第([1-9]\d{0,2})题】(?:\r?\n|$)/gm))
  return matches.map((match, index) => {
    const start = match.index + match[0].length
    const text = props.answer.slice(start, matches[index + 1]?.index)
    return { number: match[1], start, blank: !text.trim() }
  })
})
const blankCount = computed(() => sections.value.filter((item) => item.blank).length)
const duplicate = computed(
  () => new Set(sections.value.map((s) => s.number)).size !== sections.value.length,
)
watch(
  () => props.answer,
  () => {
    notice.value = ''
  },
)

function append() {
  if (!props.editable) return
  const n = number.value.trim()
  if (!/^[1-9]\d{0,2}$/.test(n)) {
    notice.value = '请输入 1 至 999 的整数题号'
    return
  }
  if (sections.value.some((item) => item.number === n)) {
    notice.value = '题号已存在，请点选题号继续作答'
    return
  }
  const separator = props.answer && !props.answer.endsWith('\n') ? '\n' : ''
  const next = props.answer + separator + '【第' + n + '题】\n'
  if (next.length > 10000) {
    notice.value = '答题稿空间不足，未添加题号'
    return
  }
  number.value = notice.value = ''
  emit('append', next)
}
</script>

<template>
  <section v-if="editable || sections.length" class="question-index" aria-label="答题区导航">
    <div v-if="editable" class="tools">
      <input
        v-model="number"
        aria-label="题号"
        inputmode="numeric"
        placeholder="题号"
        maxlength="3"
        @keydown.enter.prevent="append"
      />
      <button type="button" class="btn btn-outline" @click="append">添加答题区</button>
      <small>题号会另起一行，点选可定位。</small>
    </div>
    <p v-if="notice" role="alert">{{ notice }}</p>
    <p v-if="sections.length" role="status">
      已填写 {{ sections.length - blankCount }} 题 · 空白 {{ blankCount }} 题
      <span v-if="duplicate"> · 题号重复，请核对原稿</span>
    </p>
    <div v-if="sections.length" class="tools jumps">
      <button
        v-for="item in sections"
        :key="item.start"
        type="button"
        class="answer-jump btn btn-outline"
        @click="emit('jump', item.start)"
      >
        第{{ item.number }}题{{ item.blank ? ' · 空白' : '' }}
      </button>
    </div>
  </section>
</template>

<style scoped>
.question-index {
  margin: 12px 0;
  font-size: 14px;
}
.tools {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.tools input {
  width: 5em;
  padding: 10px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--card);
  color: inherit;
}
.tools button {
  min-height: 44px;
}
.jumps {
  max-height: 160px;
  overflow: auto;
}
</style>
