<script setup>
import { expiryCopyFields, productBenefit } from '../utils/productBenefit'
import { computed, ref, nextTick } from 'vue'
import { Crown, Sparkles, Plus, ArrowLeft, Undo2 } from 'lucide-vue-next'
import { adminCommerceApi as api } from '../api'
import { askConfirm } from '../composables/useConfirm'
import { useToast } from '../composables/useToast'
import ProductCard from './ProductCard.vue'

const items = defineModel({ type: Array, required: true })
const { toast } = useToast()
const search = ref('')
const scope = ref('全部')
const edit = ref(null)
const original = ref(null)
const history = ref(null)
const busy = ref(false)
const conflict = ref(false)
const heading = ref(null)
const audiences = { all: '所有人', new_user: '新用户', existing_user: '老用户' }
const review = computed(() => items.value.filter((p) => expiryCopyFields(p).length))
const reviewOnly = ref(false)
function toggleReview() {
  reviewOnly.value = !reviewOnly.value
  scope.value = '全部'
  search.value = ''
}
function reviewHint(p) {
  const fields = expiryCopyFields(p)
  return fields.length
    ? fields.join('、') + '含期限字样。请核对新购额度无固定到期日，赠送期限需单独说明。'
    : ''
}
const rows = computed(() =>
  (reviewOnly.value ? review.value : items.value).filter(
    (p) =>
      (scope.value === '全部' || p.active === (scope.value === '在售')) &&
      (p.title + ' ' + p.sku).toLowerCase().includes(search.value.trim().toLowerCase()),
  ),
)
const cash = (cents) => '¥' + (cents / 100).toFixed(2)
function describe(p) {
  return p.kind === 'membership' ? p.days + ' 天会员' : productBenefit(p)
}
function settings(p) {
  return {
    title: p.title.trim(),
    description: p.description.trim(),
    badge: p.badge.trim(),
    perks: p.lines
      .split('\n')
      .map((x) => x.trim())
      .filter(Boolean),
    featured: p.featured,
    audience: p.audience,
    purchase_limit_per_user: p.limited ? Number(p.limit) : 0,
  }
}
function cents(text) {
  const raw = String(text).trim()
  if (!/^\d+(\.\d{1,2})?$/.test(raw)) return null
  const result = Math.round(Number(raw) * 100)
  return result <= 100000000 ? result : null
}
const preview = computed(() => {
  const p = edit.value
  if (!p) return null
  return {
    ...p,
    ...settings(p),
    title: p.title.trim() || '商品名称',
    price_cny: cents(p.price) == null ? '—' : (cents(p.price) / 100).toFixed(2),
    original_price_cny: cents(p.before) ? (cents(p.before) / 100).toFixed(2) : '',
  }
})
function open(p = null) {
  original.value = p
  conflict.value = false
  edit.value = p
    ? {
        ...p,
        lines: p.perks.join('\n'),
        limited: p.purchase_limit_per_user > 0,
        limit: p.purchase_limit_per_user || 1,
        price: p.price_cny,
        before: p.original_price_cny,
      }
    : {
        kind: 'membership',
        sku: '',
        title: '',
        description: '',
        price: '',
        before: '',
        days: 30,
        token_units: '',
        token_valid_days: null,
        gift_valid_days: 365,
        badge: '',
        lines: '',
        featured: false,
        limited: false,
        limit: 1,
        audience: 'all',
      }
  nextTick(() => heading.value?.focus())
}
function replaceProduct(row) {
  items.value = [...items.value.filter((x) => x.id !== row.id), row].sort(
    (a, b) => Number(b.featured) - Number(a.featured) || a.sort_order - b.sort_order || a.id - b.id,
  )
}
async function patch(row, fields) {
  if (busy.value) return
  busy.value = true
  try {
    const saved = await api.patchProduct(row.sku, { ...fields, expected_version: row.version })
    replaceProduct(saved)
    history.value = {
      saved,
      prior: Object.fromEntries(Object.keys(fields).map((k) => [k, row[k]])),
    }
    edit.value = null
    toast(saved.active ? '在售商品已更新' : '已保存，用户暂时看不到这件商品')
  } catch (e) {
    if (e.status === 409) {
      history.value = null
      conflict.value = true
      try {
        items.value = await api.products()
      } catch {
        toast('未能读取最新商品，请刷新页面')
      }
    }
    toast(e.message)
  } finally {
    busy.value = false
  }
}
async function toggle(p) {
  const action = p.active ? '下架' : '上架'
  if (
    !(await askConfirm(
      action +
        '「' +
        p.title +
        '」？' +
        (p.active
          ? '用户将不能再下单，原订单不变。'
          : describe(p) +
            '，售价 ' +
            cash(p.price_cents) +
            '，面向' +
            audiences[p.audience] +
            '。购买入口仍由收款设置控制。' +
            reviewHint(p)),
      { confirmLabel: '确认' + action, danger: p.active },
    ))
  )
    return
  await patch(p, { active: !p.active })
}
async function undo() {
  const { saved, prior } = history.value
  if (
    await askConfirm('恢复「' + saved.title + '」上次修改前的设置？已创建的订单不受影响。', {
      confirmLabel: '恢复',
    })
  ) {
    await patch(saved, prior)
    history.value = null
  }
}
async function save() {
  if (busy.value || conflict.value) return
  const p = edit.value
  const fields = settings(p)
  if (!fields.title) return toast('请填写商品名称')
  if (fields.perks.length > 20) return toast('亮点最多写 20 条')
  if (
    p.limited &&
    (!Number.isInteger(fields.purchase_limit_per_user) ||
      fields.purchase_limit_per_user < 1 ||
      fields.purchase_limit_per_user > 1000)
  )
    return toast('限购次数请填 1 到 1000 的整数')
  if (original.value) {
    const row = original.value
    const changed = Object.fromEntries(
      Object.entries(fields).filter(
        ([key, value]) => JSON.stringify(row[key]) !== JSON.stringify(value),
      ),
    )
    if (!Object.keys(changed).length) {
      edit.value = null
      return
    }
    if (
      row.active &&
      !(await askConfirm(
        '更新后，' +
          audiences[fields.audience] +
          '会看到上方预览的内容。已创建的订单保持原样。' +
          reviewHint(preview.value),
        { confirmLabel: '确认更新' },
      ))
    )
      return
    return patch(row, changed)
  }
  const price = cents(p.price)
  const before = p.before === '' ? 0 : cents(p.before)
  if (price == null || before == null || (before && before <= price))
    return toast('价格最多两位小数。如填写原价，应高于售价')
  const membership = p.kind === 'membership'
  const duration = Number(membership ? p.days : p.gift_valid_days)
  if (!Number.isInteger(duration) || duration < 1 || duration > 3650)
    return toast((membership ? '会员天数' : '赠送有效天数') + '请填 1 到 3650 的整数')
  if (
    !membership &&
    (!Number.isInteger(Number(p.token_units)) || p.token_units < 1 || p.token_units > 10000000)
  )
    return toast('额度请填 1 到 10000000 的整数')
  if (p.sku.trim() && !/^[\w-]{2,48}$/.test(p.sku.trim()))
    return toast('编号请用 2 到 48 位字母、数字、下划线或短横线')
  busy.value = true
  try {
    if (!p.sku.trim())
      p.sku = 'item_' + (globalThis.crypto?.randomUUID?.() || Date.now().toString(36))
    const saved = await api.createProduct({
      ...fields,
      sku: p.sku.trim(),
      kind: p.kind,
      price_cents: price,
      original_price_cents: before,
      days: membership ? duration : 0,
      token_units: membership ? 0 : Number(p.token_units),
      ...(!membership && { token_valid_days: duration }),
      active: false,
    })
    replaceProduct(saved)
    edit.value = null
    history.value = null
    reviewOnly.value = false
    scope.value = '未上架'
    search.value = ''
    toast('已保存。确认上架后用户才能看到')
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="card shelf">
    <template v-if="!edit">
      <header>
        <strong>商品管理</strong
        ><button class="primary" :disabled="busy" @click="open()">
          <Plus :size="16" />新增商品
        </button>
      </header>
      <div class="tools">
        <div class="choices">
          <button
            v-for="tab in ['全部', '在售', '未上架']"
            :key="tab"
            :aria-pressed="scope === tab"
            @click="scope = tab"
          >
            {{ tab }}
          </button>
        </div>
        <input v-model="search" aria-label="搜索商品" type="search" placeholder="搜索名称或编号" />
      </div>
      <div v-if="review.length || reviewOnly" class="review-bar">
        <button :aria-pressed="reviewOnly" @click="toggleReview">
          {{ reviewOnly ? '返回全部商品' : '核对文案（' + review.length + '）' }}
        </button>
        <span>仅筛查额度包的期限字样，请逐项确认。</span>
      </div>
      <button class="undo" v-if="history" :disabled="busy" @click="undo">
        <Undo2 :size="15" />撤销刚才的修改 · {{ history.saved.title }}
      </button>
      <p v-if="reviewOnly && !review.length">当前额度包未检出待核对的期限字样。</p>
      <p v-else-if="!rows.length">没有符合条件的商品</p>
      <article v-for="row in rows" :key="row.id" class="entry">
        <div class="intro">
          <span class="icon"
            ><Crown v-if="row.kind === 'membership'" :size="18" /><Sparkles v-else :size="18"
          /></span>
          <div>
            <strong>{{ row.title }}</strong> <small v-if="row.featured">推荐</small>
            <p>
              {{ describe(row) }} · {{ audiences[row.audience]
              }}{{
                row.purchase_limit_per_user
                  ? ' · 每人限购 ' + row.purchase_limit_per_user + ' 次'
                  : ''
              }}
            </p>
            <p v-if="reviewHint(row)" class="copy-alert">{{ reviewHint(row) }}</p>
          </div>
        </div>
        <div class="actions">
          <b>{{ cash(row.price_cents) }}</b><button :disabled="busy" @click="open(row)">
            调整展示</button
          ><button :disabled="busy" @click="toggle(row)">{{ row.active ? '下架' : '上架' }}</button>
        </div>
      </article>
    </template>
    <template v-else>
      <header>
        <button :disabled="busy" @click="edit = null"><ArrowLeft :size="16" />返回</button
        ><strong ref="heading" tabindex="-1">{{ original ? '调整展示' : '新增商品' }}</strong>
      </header>
      <div class="layout">
        <aside>
          <strong>用户看到的样子</strong>
          <ProductCard :p="preview" />
          <p v-if="reviewHint(preview)" class="copy-alert" role="status">
            {{ reviewHint(preview) }}
          </p>
          <p>{{ original ? '售价和实际权益保持不变。' : '先保存，核对后再上架。' }}</p>
        </aside>
        <fieldset :disabled="busy">
          <div v-if="!original" class="choices">
            <button :aria-pressed="edit.kind === 'membership'" @click="edit.kind = 'membership'">
              会员套餐
            </button>
            <button :aria-pressed="edit.kind === 'token'" @click="edit.kind = 'token'">
              AI 额度包
            </button>
          </div>
          <label
            >商品名称<input v-model="edit.title" maxlength="80" placeholder="例如 春季月卡"
          /></label>
          <div v-if="!original" class="pair">
            <label
              >售价（元）<input v-model="edit.price" inputmode="decimal" placeholder="请填写"
            /></label>
            <label v-if="edit.kind === 'membership'"
              >会员天数<input v-model="edit.days" type="number" min="1"
            /></label>
            <label v-else>发放点数<input v-model="edit.token_units" type="number" min="1" /></label>
          </div>
          <details v-if="edit.kind === 'token' && !original">
            <summary>仅后台赠送时有效 {{ edit.gift_valid_days }} 天</summary>
            <label
              >赠送有效天数<input v-model="edit.gift_valid_days" type="number" min="1" max="3650"
            /></label>
            <p>从后台赠送当天起算。用户自行购买的额度无固定到期日。</p>
          </details>
          <label
            >一句介绍<textarea
              rows="2"
              v-model="edit.description"
              maxlength="500"
              placeholder="选填，写给用户看"
            />
          </label>
          <label class="toggle"
            ><input type="checkbox" v-model="edit.featured" />推荐这件商品，排在前面</label
          >
          <details>
            <summary>
              谁能买 · {{ audiences[edit.audience]
              }}{{ edit.limited ? '，每人限购 ' + edit.limit + ' 次' : '' }}
            </summary>
            <div class="choices">
              <button
                v-for="(name, key) in audiences"
                :key="key"
                :aria-pressed="edit.audience === key"
                @click="edit.audience = key"
              >
                {{ name }}
              </button>
            </div>
            <p>注册还未满 8 天算新用户，满 8 天算老用户。</p>
            <label class="toggle"
              ><input v-model="edit.limited" type="checkbox" />限制每人购买次数</label
            >
            <label v-if="edit.limited"
              >每人限购次数<input v-model="edit.limit" type="number" min="1" max="1000"
            /></label>
          </details>
          <details>
            <summary>标签、亮点与商品编号</summary>
            <label
              >标签<input v-model="edit.badge" maxlength="40" placeholder="例如 新人专享"
            /></label>
            <label
              >商品亮点，每行一条<textarea
                rows="3"
                v-model="edit.lines"
                placeholder="只填写已提供的权益"
              />
            </label>
            <p v-if="original">商品编号 {{ original.sku }}</p>
            <template v-else>
              <label
                >商品编号<input v-model="edit.sku" maxlength="48" placeholder="不填会自动生成"
              /></label>
              <label
                >原价（元）<input
                  v-model="edit.before"
                  inputmode="decimal"
                  placeholder="仅在有真实原价时填写"
              /></label>
            </template>
          </details>
          <template v-if="conflict">
            <p role="alert">商品已更新。请先保存好你写的内容，再查看最新版本。</p>
            <button @click="open(items.find((r) => r.id === original.id) || original)">
              查看最新版本
            </button>
          </template>
          <button v-else class="primary" @click="save">
            {{ busy ? '保存中…' : original?.active ? '更新展示' : '保存到未上架' }}
          </button>
        </fieldset>
      </div>
    </template>
  </section>
</template>
<style scoped>
.review-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  font-size: 13px;
}
.shelf .copy-alert {
  color: var(--text);
  border-left: 3px solid #d18a24;
  padding: 4px 8px;
  line-height: 1.55;
  font-size: 13px;
}

.shelf {
  display: grid;
  gap: 14px;
  min-width: 0;
  overflow-wrap: anywhere;
}
header,
.entry,
.tools,
.actions,
.intro,
.choices,
button,
.toggle {
  display: flex;
  align-items: center;
  gap: 9px;
}
header,
.entry,
.tools {
  justify-content: space-between;
}
.entry,
.tools,
.choices,
.actions {
  flex-wrap: wrap;
}
.entry {
  padding: 13px 0;
  border-top: 1px solid var(--line);
}
.entry strong {
  font-size: 15px;
}
.intro {
  flex: 1 1 220px;
  min-width: 0;
}
.actions {
  flex: 1 0 auto;
  justify-content: flex-end;
  max-width: 100%;
}
.actions b {
  margin-right: auto;
  font-size: 15px;
}
.icon {
  background: #fff4dc;
  color: #9c590e;
  display: grid;
  place-items: center;
  flex: none;
  width: 36px;
  height: 36px;
  border-radius: 12px;
}
small {
  color: var(--primary);
  font-weight: 700;
}
button,
input,
textarea {
  font: inherit;
  font-size: 14px;
  color: var(--text);
  border: 1px solid var(--line);
  border-radius: 11px;
  min-height: 42px;
  padding: 9px 12px;
  background: var(--card, #fff);
}
button,
summary {
  cursor: pointer;
  font-weight: 650;
}
button {
  justify-content: center;
}
button:disabled {
  opacity: 0.6;
}
button.primary {
  color: white;
  background: var(--primary);
  border-color: transparent;
}
button[aria-pressed='true'],
.undo {
  background: color-mix(in srgb, var(--primary) 9%, transparent);
  color: var(--primary);
  border-color: transparent;
}
p {
  font-size: 13px;
  color: var(--sub);
  line-height: 1.65;
  margin: 5px 0;
}
input,
textarea {
  box-sizing: border-box;
  width: 100%;
  min-width: 0;
}
.tools input {
  flex: 1 1 170px;
}
fieldset,
label,
.layout {
  display: grid;
  gap: 12px;
  min-width: 0;
  margin: 0;
  padding: 0;
  border: none;
}
label,
summary {
  font-size: 14px;
  gap: 5px;
}
.toggle input {
  width: 18px;
  min-height: 18px;
  accent-color: var(--primary);
}
.pair {
  display: grid;
  gap: 10px;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
details {
  border-top: 1px solid var(--line);
  padding: 4px 0;
}
details > * + * {
  margin-top: 10px;
}
summary {
  padding: 9px 0;
}
aside {
  padding: 14px;
  background: var(--bg);
  border-radius: 14px;
  align-self: start;
}
aside strong {
  font-size: 13px;
}
@media (min-width: 780px) {
  .layout {
    grid-template-columns: 1fr 1fr;
    align-items: start;
  }
  aside {
    order: 2;
    position: sticky;
    top: 22px;
  }
}
@media (max-width: 500px) {
  input,
  textarea {
    font-size: 16px;
  }
  button {
    padding: 8px 10px;
  }
  .choices {
    gap: 5px;
  }
}
</style>
