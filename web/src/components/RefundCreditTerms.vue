<script setup>
import { computed, ref, watch } from 'vue'
import { needsManualReview } from '../utils/refund'
import { bucketDeadline } from '../utils/creditTerms'

const props = defineProps({
  record: { type: Object, required: true },
  preview: Boolean,
})
const emit = defineEmits(['elapsed'])
const now = ref(Date.now())
const credit = computed(() => props.record.credit ?? {})
const expires = computed(() => Date.parse(credit.value.expires_at))
const expired = computed(() => credit.value.expired || expires.value <= now.value)
const needsReview = computed(() =>
  props.preview ? expired.value : needsManualReview(props.record, expired.value),
)

// A preview may stay open past the cutoff. Never keep showing the earlier balance.
watch(
  expires,
  (limit, _, onCleanup) => {
    let timer
    function refresh() {
      now.value = Date.now()
      const wait = limit - now.value
      if (wait > 0) timer = setTimeout(refresh, Math.min(wait, 2147483647))
      else if (timer && !credit.value.expired) emit('elapsed')
    }
    refresh()
    onCleanup(() => clearTimeout(timer))
  },
  { immediate: true },
)
</script>

<template>
  <div class="refund-terms">
    <div>
      原购买包{{ bucketDeadline(credit, now)
      }}<template v-if="Number.isFinite(expires)">（本地时间）</template>
    </div>
    <div v-if="preview">
      试算可用 {{ expired ? 0 : (record.available_units ?? '待核') }} 点。实际可用数量以审核时为准。
    </div>
    <div v-if="needsReview">已过期的额度无法新冻结，涉及收回点数的退款请联系人工核对。</div>
    <template v-else-if="preview || record.held_units">
      <div v-if="preview">审核通过后只冻结本包的约定点数，渠道确认退款成功后收回。</div>
      <div v-if="credit.expires_at === null">退款失败后，冻结点数退回原购买包。</div>
      <div v-else>退款失败时只退回仍有效的冻结点数，过期额度不会退回。</div>
    </template>
  </div>
</template>

<style scoped>
.refund-terms {
  font-size: 0.87rem;
  line-height: 1.6;
  overflow-wrap: anywhere;
  margin: 0.45rem 0;
}
</style>
