<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { useRouter } from 'vue-router'
import { http } from '../../../platform/http/client'
import { localAccountScope } from '../../../platform/db'
import { useMistakesStore } from '../stores/mistakes'

const props = defineProps({ records: { type: Array, required: true } })
const scores = computed(() => new Map(props.records.map((row) => [row.id, row])))
const router = useRouter()
const mistakes = useMistakesStore()
const pageSize = 5
const point = ref(null)
const chapter = ref(0)
const total = ref(0)
const start = ref(0)
const opened = ref(false)
const busy = ref(false)
const error = ref('')
let active = true
onBeforeUnmount(() => {
  active = false
})

async function load(offset = 0, evidenceOffset = 0, sameChapter = false) {
  if (busy.value) return
  const scope = localAccountScope()
  busy.value = true
  opened.value = true
  error.value = ''
  try {
    const data = await http.get('/v3/study-analysis', {
      query: { offset, limit: 1, evidence_offset: evidenceOffset, evidence_limit: pageSize },
    })
    if (!active || !scope.isCurrent()) return
    const next = data.weak_points[0]
    if (
      (sameChapter &&
        (!next ||
          next.subject_id !== point.value.subject_id ||
          next.chapter !== point.value.chapter)) ||
      (!next && data.weak_points_total)
    ) {
      throw new Error('章节顺序已变化，请重新核对')
    }
    point.value = next || null
    total.value = data.weak_points_total
    chapter.value = offset
    start.value = evidenceOffset
  } catch (e) {
    point.value = null
    error.value = e.message || '暂时无法读取薄弱章节，请重试'
  } finally {
    busy.value = false
  }
}

async function openMistake(id) {
  const scope = localAccountScope()
  busy.value = true
  try {
    await mistakes.load(true)
    if (!active || !scope.isCurrent()) return
    if (!mistakes.list.some((row) => row.id === id)) throw new Error('本机未找到这道错题，请先同步')
    await router.push({ path: '/mistake/edit', query: { id } })
  } catch (e) {
    error.value = e.message || '无法打开错题'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="glass-card weak-review">
    <button class="btn btn-outline" aria-label="核对薄弱章节" :disabled="busy" @click="load()">
      {{ busy ? '读取中…' : opened ? '重新核对薄弱章节' : '核对薄弱章节' }}
    </button>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-else-if="point">
      <h3>{{ point.subject || '未匹配科目' }} · {{ point.chapter }}</h3>
      <p>
        {{ point.action }}。未掌握 {{ point.open }} 道，到期 {{ point.due }} 道，上次未记住
        {{ point.forgotten }} 道。
      </p>
      <p>涉及 {{ point.paper_count }} 次套卷记录。以下依据来自已同步数据。</p>
      <div class="actions">
        <button
          v-for="(item, index) in point.evidence.mistakes"
          :key="item.id"
          class="btn btn-outline"
          :disabled="busy"
          @click="openMistake(item.id)"
        >
          查看错题 {{ start + index + 1 }}{{ item.due ? ' · 已到期' : ''
          }}{{ item.forgotten ? ' · 上次未记住' : '' }}
        </button>
      </div>
      <p v-for="id in point.evidence.paper_ids" :key="id">
        <template v-if="scores.has(id)">
          {{ scores.get(id).year }} 年 · 第 {{ scores.get(id).attempt }} 刷 ·
          {{ scores.get(id).score }} 分
        </template>
        <template v-else>套卷列表已变化，请刷新页面核对。</template>
      </p>
      <div
        v-if="start || point.evidence.mistakes_has_more || point.evidence.papers_has_more"
        class="actions"
      >
        <button
          class="btn btn-outline"
          :disabled="busy || !start"
          @click="load(chapter, start - pageSize, true)"
        >
          上一页依据
        </button>
        <button
          class="btn btn-outline"
          aria-label="下一页依据"
          :disabled="busy || !(point.evidence.mistakes_has_more || point.evidence.papers_has_more)"
          @click="load(chapter, start + pageSize, true)"
        >
          下一页依据
        </button>
      </div>
      <div v-if="total > 1" class="actions">
        <button class="btn btn-outline" :disabled="busy || !chapter" @click="load(chapter - 1)">
          上一章
        </button>
        <span>{{ chapter + 1 }} / {{ total }}</span>
        <button
          class="btn btn-outline"
          :disabled="busy || chapter + 1 >= total"
          @click="load(chapter + 1)"
        >
          下一章
        </button>
      </div>
    </template>
    <p v-else-if="opened && !busy">已同步记录中暂无薄弱章节。</p>
  </section>
</template>

<style scoped>
.weak-review {
  overflow-wrap: anywhere;
  line-height: 1.6;
}
.actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
  margin-top: 10px;
}
.weak-review p {
  margin: 8px 0;
}
</style>
