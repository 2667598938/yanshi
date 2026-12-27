<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { http } from '../../../platform/http/client'
import { localAccountScope } from '../../../platform/db'
import { askConfirm } from '../../../shared/composables/useConfirm'

const props = defineProps({ row: { type: Object, required: true } })
const scope = localAccountScope()
const paper = props.row
const api = '/v3/strict-exams/' + encodeURIComponent(paper.attempt_id) + '/scores'
let mounted = true
onBeforeUnmount(() => {
  mounted = false
})
const current = () => mounted && scope.isCurrent() && paper === props.row
const history = ref(null),
  pending = ref(null),
  busy = ref(false),
  error = ref('')
const headings = Array.from(paper.answer.matchAll(/^【第([1-9]\d{0,2})题】(?:\r?\n|$)/gm))
const rows = ref(
  headings.map((heading, i) => {
    const text = paper.answer
      .slice(heading.index + heading[0].length, headings[i + 1]?.index)
      .trim()
    return {
      number: Number(heading[1]),
      blank: !text,
      answer: /^[a-zA-Z]$/.test(text) ? text.toUpperCase() : '',
      rule: 'manual_v1',
      key: '',
      earned: '',
      possible: '',
    }
  }),
)
const duplicate = new Set(rows.value.map((r) => r.number)).size !== rows.value.length

function units(raw) {
  const value = raw.trim()
  if (!/^\d{1,4}(?:\.\d{1,2})?$/.test(value)) return null
  const [integer, fraction = ''] = value.split('.')
  return Number(integer) * 100 + Number(fraction.padEnd(2, '0'))
}
function singleKey(row) {
  return /^[a-zA-Z]$/.test(row.key) ? row.key.toUpperCase() : ''
}
function score(row) {
  if (row.rule === 'manual_v1') return units(row.earned)
  const key = singleKey(row)
  if (!row.answer || !key) return null
  return key === row.answer ? units(row.possible) : 0
}
const proposal = computed(() => {
  const items = []
  let earned = 0,
    possible = 0
  for (const r of rows.value) {
    const points = score(r),
      max = units(r.possible)
    if (!max || points === null || points > max || (r.blank && points)) return null
    const mark = { number: r.number, earned: points, possible: max }
    if (r.rule === 'single_exact_v1') Object.assign(mark, { rule: r.rule, key: singleKey(r) })
    items.push(mark)
    earned += points
    possible += max
  }
  const rule = items.some((item) => item.rule) ? 'mixed_v1' : 'manual_v1'
  return items.length && possible <= 100000 ? { items, earned, possible, rule } : null
})
function fill(receipt) {
  for (const [index, r] of rows.value.entries()) {
    const item = receipt.items[index]
    r.rule = item.rule || 'manual_v1'
    r.key = item.key || ''
    r.earned = item.rule ? '' : String(item.earned / 100)
    r.possible = String(item.possible / 100)
  }
}
function matches(record) {
  return (
    record.attempt_id === paper.attempt_id &&
    record.revision === paper.revision &&
    record.sealed_at === paper.sealed_at &&
    (record.rule === 'manual_v1' || record.rule === 'mixed_v1') &&
    record.scale === 100 &&
    record.source === 'self' &&
    record.items?.length === rows.value.length &&
    record.items.every((item, i) => {
      const row = rows.value[i]
      if (item.number !== row.number) return false
      if (item.rule === undefined) return true
      return (
        record.rule === 'mixed_v1' &&
        item.rule === 'single_exact_v1' &&
        row.answer &&
        item.answer === row.answer &&
        /^[A-Z]$/.test(item.key) &&
        item.earned === (item.key === row.answer ? item.possible : 0)
      )
    })
  )
}
async function load() {
  if (busy.value || !current()) return
  busy.value = true
  error.value = ''
  try {
    const data = await http.get(api)
    if (!current()) return
    if (!Array.isArray(data) || !data.every(matches)) throw new Error('自评与当前封卷不一致')
    if (pending.value) {
      const prior = data.find((r) => r.command_id === pending.value.command_id)
      if (prior) pending.value = null
      else if ((data[0]?.version || 0) !== pending.value.previous_version) {
        error.value = '已有新版自评。请先核对当前填写的分数再决定是否重新确认。'
        pending.value = null
      } else error.value = '尚未查到这次确认。可安全重试同一次确认。'
    } else if (!history.value && data.length) fill(data[0])
    history.value = data
  } catch (e) {
    if (current()) error.value = e.message || '未能读取自评，请回查。'
  } finally {
    busy.value = false
  }
}
async function save() {
  if (busy.value || !current() || !history.value || !proposal.value) return
  busy.value = true
  error.value = ''
  try {
    if (!pending.value) {
      const summary = proposal.value
      const version = history.value[0]?.version || 0
      if (
        !(await askConfirm(
          (summary.rule === 'mixed_v1'
            ? '请确认单选题的题型、本人提供的答案键和全对计分规则。'
            : '') +
            '确认将分项小计 ' +
            summary.earned / 100 +
            ' / ' +
            summary.possible / 100 +
            ' 保存为本人自评第 ' +
            (version + 1) +
            ' 版？不修改封卷或套卷成绩。',
          { confirmLabel: '确认自评' },
        )) ||
        !current()
      )
        return
      pending.value = {
        command_id: crypto.randomUUID(),
        previous_version: version,
        revision: paper.revision,
        sealed_at: paper.sealed_at,
        confirmed: true,
        rule: summary.rule,
        items: summary.items,
      }
    }
    const result = await http.post(api, pending.value)
    if (!current()) return
    if (
      !matches(result) ||
      result.command_id !== pending.value.command_id ||
      result.version !== pending.value.previous_version + 1
    )
      throw new Error('未核实对应的确认回执')
    history.value = [result, ...history.value].slice(0, 20)
    pending.value = null
  } catch (e) {
    if (current()) {
      error.value = (e.message || '自评未确认') + '，请回查自评。'
      if (e.status === 400) pending.value = null
    }
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="self-scores" aria-label="封卷逐题自评">
    <button class="btn btn-outline" :disabled="busy" @click="load">
      {{ history ? '回查自评' : '逐题自评' }}
    </button>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-if="history">
      <p>本人手动自评 · 非官方。只合计封卷中标有题号的部分，不写入套卷成绩。</p>
      <p v-if="!rows.length">封卷无独立题号，无法逐题核分。</p>
      <p v-else-if="duplicate">封卷题号重复，无法唯一对应作答。</p>
      <template v-else>
        <details v-for="record in history" :key="record.version">
          <summary>
            自评第 {{ record.version }} 版 · {{ record.earned / 100 }} / {{ record.possible / 100 }}
          </summary>
          <p>
            按封卷第 {{ record.revision }} 版核对 ·
            {{ new Date(record.confirmed_at).toLocaleString() }}
          </p>
          <p v-for="item in record.items" :key="item.number">
            第 {{ item.number }} 题 · {{ item.earned / 100 }} / {{ item.possible / 100 }}
            <span v-if="item.rule === 'single_exact_v1'">
              · 单选全对计分 v1 · 作答 {{ item.answer }} · 本人提供的答案键 {{ item.key }}
            </span>
            <span v-else> · 手动自评</span>
          </p>
        </details>
        <p v-if="history.length">上方保留最近 20 版。再次确认将新增一版自评。</p>
        <p>每题满分须大于零，分数最多两位小数。空白题请核对后填 0，满分合计上限为 1000。</p>
        <fieldset v-for="item in rows" :key="item.number" :disabled="busy || !!pending">
          <legend>第 {{ item.number }} 题{{ item.blank ? ' · 空白' : '' }}</legend>
          <label v-if="item.answer" class="rule">
            评分方式
            <select v-model="item.rule" :aria-label="'第 ' + item.number + ' 题评分方式'">
              <option value="manual_v1">手动自评</option>
              <option value="single_exact_v1">单选 · 全对计分</option>
            </select>
          </label>
          <label
            >满分<input
              v-model="item.possible"
              inputmode="decimal"
              maxlength="7"
              :aria-label="'第 ' + item.number + ' 题满分'"
          /></label>
          <label v-if="item.rule === 'manual_v1'"
            >自评分<input
              v-model="item.earned"
              inputmode="decimal"
              maxlength="7"
              :aria-label="'第 ' + item.number + ' 题自评分'"
          /></label>
          <template v-else>
            <label
              >本人提供的答案键
              <input
                v-model="item.key"
                placeholder="A 至 Z"
                autocomplete="off"
                :aria-label="'第 ' + item.number + ' 题答案键'"
              />
            </label>
            <p class="rule">
              封卷作答 {{ item.answer }}。请填写一个英文字母。与答案键相同得满分，不同得 0
              分，忽略大小写。
              <strong v-if="score(item) !== null && units(item.possible)"
                >本题 {{ score(item) / 100 }} 分</strong
              >
            </p>
          </template>
        </fieldset>
        <p v-if="proposal" role="status">
          分项小计 {{ proposal.earned / 100 }} / {{ proposal.possible / 100 }}
        </p>
        <p v-else>请核对满分、自评分和所选单选题的答案键。自评分不能超过满分。</p>
        <button class="btn-primary" :disabled="busy || !proposal" @click="save">
          {{ pending ? '重试同一次确认' : '确认保存自评' }}
        </button>
      </template>
    </template>
  </section>
</template>

<style scoped>
.self-scores {
  display: grid;
  gap: 10px;
  margin-top: 12px;
  overflow-wrap: anywhere;
}
.self-scores p {
  margin: 0;
  line-height: 1.6;
}
fieldset {
  min-width: 0;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  border: 1px solid #b9c3d5;
  border-radius: 12px;
}
label {
  display: grid;
  gap: 4px;
  min-width: 0;
}
.rule {
  grid-column: 1 / -1;
}
select,
input {
  width: 100%;
  min-width: 0;
  padding: 8px;
  border-radius: 8px;
  border: 1px solid #a2afc8;
  font-size: 16px;
}
summary {
  cursor: pointer;
  font-weight: 600;
}
</style>
