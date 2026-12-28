<script setup>
import { ref, onMounted, onBeforeUnmount, watch } from 'vue'
import { Gift, ChevronRight } from 'lucide-vue-next'
import { marketingApi } from '../api'
import { campaignTerms } from '../utils/creditTerms'
import { useLiveEventsStore } from '../stores/liveEvents'

const props = defineProps({ placement: { type: String, required: true } })
const live = useLiveEventsStore()
const rows = ref([])
let sequence = 0
let timer
async function refresh() {
  if (document.hidden) return
  const request = ++sequence
  try {
    const current = await marketingApi.campaigns(props.placement)
    if (request === sequence) rows.value = current.filter((item) => item.eligible)
  } catch {
    if (request === sequence) rows.value = []
  }
}
function record(id) {
  marketingApi.event(id, 'click').catch(() => {})
}
onMounted(() => {
  refresh()
  timer = setInterval(refresh, 60000)
  document.addEventListener('visibilitychange', refresh)
})
onBeforeUnmount(() => {
  ++sequence
  clearInterval(timer)
  document.removeEventListener('visibilitychange', refresh)
})
watch(
  () => props.placement,
  () => {
    rows.value = []
    refresh()
  },
)
watch(() => live.noticesSeq, refresh)
</script>
<template>
  <section v-if="rows.length" class="offers" aria-label="可以参加的活动">
    <router-link
      v-for="item in rows"
      :key="item.id"
      :to="{ path: '/activities', query: { campaign: item.id } }"
      class="offer"
      @click="record(item.id)"
    >
      <Gift :size="19" aria-hidden="true" />
      <span
        ><strong>{{ item.title }}</strong
        ><small v-if="item.subtitle">{{ item.subtitle }}</small
        ><small v-if="campaignTerms(item)" class="terms">{{ campaignTerms(item) }}</small></span
      >
      <span>看活动</span><ChevronRight :size="16" aria-hidden="true" />
    </router-link>
  </section>
</template>
<style scoped>
.offers {
  display: flex;
  overflow-x: auto;
  scroll-snap-type: x mandatory;
  gap: 10px;
  margin: 10px 0 14px;
  min-width: 0;
  max-width: 100%;
}
.offer {
  scroll-snap-align: start;
  display: flex;
  align-items: center;
  gap: 0.45rem;
  flex: 1 0 86%;
  min-width: 0;
  color: var(--primary);
  border-radius: 14px;
  border: 1px solid var(--line);
  background: var(--card);
  padding: 0.9rem;
  font-size: 0.85rem;
  text-decoration: none;
}
.offer:only-child {
  flex-basis: 100%;
}
.offer span:first-of-type {
  flex: 1;
  min-width: 0;
}
.offer small,
.offer strong {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--text);
}
.offer small {
  margin-top: 0.15rem;
  color: var(--muted);
}
.offer small.terms {
  white-space: normal;
  line-height: 1.5;
  color: var(--text);
}
@media (min-width: 750px) {
  .offer {
    flex-basis: 45%;
  }
}
</style>
