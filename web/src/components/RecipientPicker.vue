<script setup>
import { computed, onMounted, ref } from 'vue'
import { adminApi, adminSegmentApi } from '../api'

const props = defineProps({
  audience: { type: String, required: true },
  modelValue: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue'])
const people = props.audience === 'user'
const options = ref([]),
  query = ref(''),
  busy = ref(false),
  failed = ref(false)
const selected = computed(() => new Set(props.modelValue.split(',').filter(Boolean)))
const labels = computed(() => new Map(options.value.map((x) => [x.key, x.label])))
const matching = computed(() => {
  const search = query.value.trim().toLowerCase()
  return options.value.filter((x) => !selected.value.has(x.key) && x.search.includes(search))
})
async function load() {
  busy.value = true
  failed.value = false
  try {
    options.value = people
      ? (await adminApi.members())
          .filter((u) => u.role === 'member' && u.status === 'active')
          .map((u) => ({
            key: String(u.id),
            label: u.nickname + ' · ' + u.id,
            search: [u.nickname, u.email, u.id].join(' ').toLowerCase(),
          }))
      : (await adminSegmentApi.list())
          .filter((g) => g.enabled)
          .map((g) => ({ key: g.code, label: g.name, search: g.name.toLowerCase() }))
  } catch {
    failed.value = true
  } finally {
    busy.value = false
  }
}
function toggle(key) {
  const ids = new Set(selected.value)
  if (!ids.delete(key)) {
    ids.add(key)
    query.value = ''
  }
  emit('update:modelValue', [...ids].join(','))
}
onMounted(load)
</script>
<template>
  <div class="recipient">
    <label
      >{{ people ? '选收件人' : '选用户组' }}（已选 {{ selected.size }}）
      <input
        type="search"
        :placeholder="people ? '搜昵称、邮箱或编号' : '搜用户组名称'"
        v-model="query"
      />
    </label>
    <div v-if="selected.size" class="choices">
      <button class="selected" v-for="key in selected" :key="key" @click="toggle(key)">
        {{ labels.get(key) || '请核对原选择 ' + key }} ×
      </button>
    </div>
    <small v-if="busy">正在读取…</small>
    <button v-else-if="failed" @click="load">暂时读不到名单，点此重试</button>
    <div v-else class="choices">
      <button v-for="opt in matching.slice(0, 8)" :key="opt.key" @click="toggle(opt.key)">
        ＋ {{ opt.label }}
      </button>
      <small v-if="matching.length > 8">还有 {{ matching.length - 8 }} 项，可搜索后选择</small>
      <small v-if="!matching.length">{{
        selected.size ? '没有其他匹配项' : '没有找到，请换个关键词'
      }}</small>
    </div>
  </div>
</template>
<style scoped>
label {
  display: grid;
  gap: 0.45rem;
  color: var(--muted);
  font-size: 0.85rem;
}
input[type='search'] {
  width: 100%;
  min-width: 0;
  padding: 0.65rem 0.75rem;
  color: var(--text);
  background: var(--card);
  border-radius: 10px;
  border: 1px solid var(--line);
  font: inherit;
  font-size: 1rem;
}
input[type='search']:focus-visible {
  outline: 2px solid var(--primary);
  outline-offset: 2px;
}

.choices {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.45rem;
  margin-top: 0.6rem;
}
button {
  background: none;
  cursor: pointer;
  color: inherit;
  border: 1px solid var(--line);
  border-radius: 10px;
  min-height: 38px;
  padding: 0.45rem 0.6rem;
  overflow-wrap: anywhere;
}
.selected {
  background: var(--primary);
  color: white;
}
small {
  color: var(--muted);
  font-size: 0.84rem;
}
</style>
