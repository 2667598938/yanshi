<script setup>
import { ref, watch } from 'vue'
import { Star, X } from 'lucide-vue-next'

const props = defineProps({
  open: { type: Boolean, default: false },
  session: { type: Object, default: null },
  submitting: { type: Boolean, default: false },
})
const emit = defineEmits(['submit', 'skip'])

const rating = ref(0)
const note = ref('')

watch(
  () => props.open,
  (open) => {
    if (open) {
      rating.value = 0
      note.value = ''
    }
  },
)

function submit() {
  if (!rating.value || props.submitting) return
  emit('submit', { rating: rating.value, note: note.value.trim() })
}
</script>

<template>
  <div v-if="open" class="mask" @click.self="emit('skip')">
    <div class="sheet review-sheet" role="dialog" aria-label="10 秒专注复盘">
      <button class="review-close" aria-label="跳过复盘" @click="emit('skip')">
        <X :size="18" />
      </button>
      <div class="sheet-title">10 秒专注复盘</div>
      <div class="sheet-sub">
        <template v-if="session?.actualSec">
          这次专注了
          <b class="tnum"
            >{{ Math.floor(session.actualSec / 60) }} 分 {{ session.actualSec % 60 }} 秒</b
          >，拒绝假努力
        </template>
        <template v-else>这次专注结束了，拒绝假努力</template>
      </div>
      <div class="rating-row" role="radiogroup" aria-label="专注评分">
        <button
          v-for="n in 5"
          :key="n"
          type="button"
          class="star-btn"
          :class="{ active: n <= rating }"
          :aria-label="`${n} 星`"
          :aria-checked="rating === n"
          role="radio"
          @click="rating = n"
        >
          <Star :size="30" :fill="n <= rating ? '#f59e0b' : 'none'" color="#f59e0b" />
        </button>
      </div>
      <div class="rating-hint">{{ rating ? `${rating} / 5 星` : '点一颗星，给这次专注打分' }}</div>
      <input
        v-model="note"
        class="input review-note"
        type="text"
        maxlength="500"
        placeholder="一句话卡点或高光（可选）"
        aria-label="一句话卡点或高光"
      />
      <button
        class="btn btn-primary btn-block mt12"
        :disabled="!rating || submitting"
        @click="submit"
      >
        {{ submitting ? '提交中…' : '提交复盘' }}
      </button>
      <button class="btn btn-ghost btn-block mt8" @click="emit('skip')">跳过</button>
    </div>
  </div>
</template>

<style scoped>
.mask {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.45);
  display: flex;
  align-items: flex-end;
  justify-content: center;
  z-index: 160;
}
.sheet {
  width: 100%;
  max-width: 520px;
  background: #fff;
  border-radius: 22px 22px 0 0;
  padding: 22px 18px calc(22px + env(safe-area-inset-bottom));
}
.review-sheet {
  position: relative;
}
.review-close {
  position: absolute;
  top: 14px;
  right: 14px;
  width: 32px;
  height: 32px;
  border-radius: 50%;
  border: 1px solid var(--line);
  background: #fff;
  color: var(--sub);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
.sheet-title {
  font-size: 16px;
  font-weight: 800;
  text-align: center;
}
.sheet-sub {
  text-align: center;
  color: var(--sub);
  font-size: 14px;
  margin: 8px 0 14px;
}
.rating-row {
  display: flex;
  justify-content: center;
  gap: 6px;
}
.star-btn {
  border: none;
  background: none;
  padding: 4px;
  cursor: pointer;
  line-height: 0;
}
.rating-hint {
  text-align: center;
  color: var(--faint);
  font-size: 13px;
  margin: 8px 0 14px;
}
.review-note {
  width: 100%;
}
</style>
