<template>
  <div class="ub-page ub-page--narrow ub-arrive cloze-page">
    <header class="ub-page-head page-head-block">
      <h1 class="ub-title">挖空背诵</h1>
      <p class="ub-subtitle">把要背的句子挖空，逐张揭示答案，自己考自己。</p>
    </header>

    <section class="ub-card form-card">
      <h2>新增卡片</h2>
      <label class="ub-field">
        <span>挖空文本</span>
        <textarea class="ub-textarea"
          v-model="form.front"
          rows="3"
          maxlength="5000"
          placeholder="例如：____ 是马克思主义中国化时代化的最新成果（答案处留空或写 ____）"
        ></textarea>
      </label>
      <label class="ub-field">
        <span>答案</span>
        <input class="ub-input"
          v-model="form.answer"
          type="text"
          maxlength="500"
          placeholder="例如：习近平新时代中国特色社会主义思想"
        />
      </label>
      <label class="ub-field">
        <span>科目（可选）</span>
        <input class="ub-input"
          v-model="form.subject"
          type="text"
          list="cloze-subjects"
          maxlength="100"
          placeholder="例如：政治"
        />
        <datalist id="cloze-subjects">
          <option v-for="name in subjectNames" :key="name" :value="name" />
        </datalist>
      </label>
      <div class="form-actions">
        <button class="ub-btn ub-btn--primary" :disabled="!canSubmit || busy" @click="addCard">
          新增卡片
        </button>
      </div>
      <p v-if="error" class="ub-alert ub-alert--danger form-error">{{ error }}</p>
    </section>

    <section class="ub-card list-card">
      <div class="list-head">
        <h2>我的卡片（{{ cards.length }} 张）</h2>
        <div class="list-tools">
          <select class="ub-select" v-model="filterSubject" aria-label="按科目筛选">
            <option value="">全部科目</option>
            <option v-for="name in subjectNames" :key="name" :value="name">{{ name }}</option>
          </select>
          <button class="ub-btn ub-btn--ghost" :disabled="!cards.length" @click="revealAll">全部揭示</button>
          <button v-if="revealed.size" class="ub-btn ub-btn--ghost" @click="hideAll">全部隐藏</button>
        </div>
      </div>

      <div v-if="!loading && filtered.length" class="memory-progress">
        <div><span>当前科目筛选 · 已揭示 {{ filtered.filter(card => revealed.has(card.id)).length }} / {{ filtered.length }} 张</span><small>揭示不等于掌握</small></div>
        <div class="ub-progress" role="progressbar" aria-label="当前筛选卡片已揭示比例" :aria-valuenow="filtered.filter(card => revealed.has(card.id)).length" aria-valuemin="0" :aria-valuemax="filtered.length"><i :style="{ width: (filtered.filter(card => revealed.has(card.id)).length / filtered.length * 100) + '%' }"></i></div>
      </div>
      <p v-if="loading" class="ub-empty"><span class="ub-spinner" aria-hidden="true"></span>加载中…</p>
      <p v-else-if="!filtered.length" class="ub-empty">{{ cards.length ? '当前科目没有卡片，可切换科目查看。' : '还没有挖空卡片，先新增一张开始背诵。' }}</p>
      <ul v-else class="cloze-list">
        <li v-for="card in filtered" :key="card.id" class="cloze-item">
          <div class="cloze-front">{{ card.front }}</div>
          <div class="cloze-meta">
            <span v-if="card.subject" class="ub-tag">{{ card.subject }}</span>
            <span :key="revealed.has(card.id) ? 'revealed' : 'hidden'" class="answer" :class="{ hidden: !revealed.has(card.id) }" aria-live="polite">
              {{ revealed.has(card.id) ? card.answer : '答案已隐藏，点击揭示查看' }}
            </span>
          </div>
          <div class="cloze-actions">
            <button class="ub-btn ub-btn--ghost" :aria-expanded="revealed.has(card.id)" @click="toggleReveal(card.id)">
              {{ revealed.has(card.id) ? '隐藏答案' : '揭示答案' }}
            </button>
            <button class="ub-btn ub-btn--danger-ghost" :disabled="busy" @click="removeCard(card)">删除</button>
          </div>
        </li>
      </ul>
    </section>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { http } from '../api/http'
import { useToast } from '../composables/useToast'
import { DEFAULT_SUBJECTS } from '../data/subjects'

const { toast } = useToast()
const subjectNames = DEFAULT_SUBJECTS.map((s) => s.name)

const cards = ref([])
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const revealed = ref(new Set())
const filterSubject = ref('')
const form = ref({ front: '', answer: '', subject: '' })

const canSubmit = computed(() => form.value.front.trim() && form.value.answer.trim())
const filtered = computed(() =>
  filterSubject.value ? cards.value.filter((c) => c.subject === filterSubject.value) : cards.value,
)

async function load() {
  loading.value = true
  try {
    cards.value = await http.get('/v3/cloze-cards')
  } catch (e) {
    error.value = e.message || '加载失败'
  } finally {
    loading.value = false
  }
}

async function addCard() {
  if (!canSubmit.value || busy.value) return
  busy.value = true
  error.value = ''
  try {
    const row = await http.post('/v3/cloze-cards', {
      front: form.value.front.trim(),
      answer: form.value.answer.trim(),
      subject: form.value.subject.trim() || null,
    })
    cards.value.unshift(row)
    form.value = { front: '', answer: '', subject: '' }
    toast('卡片已新增')
  } catch (e) {
    error.value = e.message || '新增失败'
  } finally {
    busy.value = false
  }
}

async function removeCard(card) {
  busy.value = true
  try {
    await http.del(`/v3/cloze-cards/${card.id}`)
    cards.value = cards.value.filter((c) => c.id !== card.id)
    revealed.value.delete(card.id)
    toast('卡片已删除')
  } catch (e) {
    error.value = e.message || '删除失败'
  } finally {
    busy.value = false
  }
}

function toggleReveal(id) {
  const next = new Set(revealed.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  revealed.value = next
}
function revealAll() {
  revealed.value = new Set(cards.value.map((c) => c.id))
}
function hideAll() {
  revealed.value = new Set()
}

onMounted(load)
</script>

<style scoped>
.cloze-page {
  max-width: 860px;
  margin: 0 auto;
  padding: 20px 16px 80px;
}
.page-head-block h1 {
  font-size: 22px;
  margin: 0 0 4px;
  color: var(--ub-ink);
}
.page-head-block .sub {
  margin: 0 0 16px;
  color: var(--ub-sub);
  font-size: 14px;
}
.ub-card {
  background: var(--ub-surface);
  border: 1px solid var(--ub-blue-soft);
  border-radius: 16px;
  padding: 18px;
  margin-bottom: 16px;
  box-shadow: 0 8px 24px var(--ub-blue-soft);
}
.ub-card h2 {
  font-size: 16px;
  margin: 0 0 12px;
  color: var(--ub-link);
}
.ub-field {
  display: block;
  margin-bottom: 12px;
}
.ub-field > span {
  display: block;
  font-size: 13px;
  color: var(--ub-sub);
  margin-bottom: 4px;
}
.ub-field input,
.ub-field textarea,
.list-tools select {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid var(--ub-border);
  border-radius: 10px;
  padding: 9px 12px;
  font-size: 14px;
  background: var(--ub-surface);
  color: var(--ub-ink);
}
.ub-field input:focus,
.ub-field textarea:focus,
.list-tools select:focus {
  outline: 2px solid var(--ub-blue);
  outline-offset: 0;
  border-color: var(--ub-blue);
}
.form-actions {
  display: flex;
  justify-content: flex-end;
}
.ub-btn--primary {
  background: linear-gradient(135deg, var(--ub-blue), var(--ub-blue));
  color: var(--ub-surface);
  border: none;
  border-radius: 10px;
  padding: 9px 20px;
  font-size: 14px;
  cursor: pointer;
}
.ub-btn--primary:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.ub-btn--ghost {
  background: var(--ub-surface);
  color: var(--ub-blue);
  border: 1px solid var(--ub-border);
  border-radius: 8px;
  padding: 6px 12px;
  font-size: 13px;
  cursor: pointer;
}
.ub-btn--ghost:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.ub-btn--danger-ghost {
  background: var(--ub-surface);
  color: var(--ub-danger);
  border: 1px solid var(--ub-danger);
  border-radius: 8px;
  padding: 6px 12px;
  font-size: 13px;
  cursor: pointer;
}
.form-error {
  color: var(--ub-danger);
  font-size: 13px;
  margin: 8px 0 0;
}
.list-head {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  justify-content: space-between;
}
.list-head h2 {
  margin: 0;
}
.list-tools {
  display: flex;
  gap: 8px;
  align-items: center;
}
.list-tools select {
  width: auto;
  padding: 6px 10px;
}
.ub-empty {
  color: var(--ub-faint);
  font-size: 14px;
  text-align: center;
  padding: 24px 0;
  margin: 0;
}
.cloze-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 12px;
}
.cloze-item {
  border: 1px solid var(--ub-blue-soft);
  border-radius: 12px;
  padding: 14px;
  background: var(--ub-surface);
}
.cloze-front {
  font-size: 15px;
  line-height: 1.7;
  color: var(--ub-ink);
  white-space: pre-wrap;
}
.cloze-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-top: 10px;
}
.ub-tag {
  background: var(--ub-surface);
  color: var(--ub-blue);
  border-radius: 999px;
  padding: 2px 10px;
  font-size: 12px;
}
.answer {
  font-size: 14px;
  color: var(--ub-link);
  font-weight: 600;
}
.answer.hidden {
  color: var(--ub-faint);
  font-weight: 400;
}
.cloze-actions {
  display: flex;
  gap: 8px;
  margin-top: 10px;
}</style>

<style scoped>
.list-tools .ub-select {
  width: auto;
  flex: 0 1 200px;
}
.memory-progress { display:grid; gap:8px; margin:12px 0 16px; color:var(--ub-sub); font-size:12px; }
.memory-progress>div:first-child { display:flex; justify-content:space-between; flex-wrap:wrap; gap:5px; }
.ub-progress { height:7px; background:var(--ub-border); border-radius:99px; overflow:hidden; }
.ub-progress i { display:block; height:100%; border-radius:inherit; background:linear-gradient(90deg,var(--ub-blue),var(--ub-success)); transition:width .4s cubic-bezier(.2,.8,.2,1); }
@media(prefers-reduced-motion:reduce){.ub-progress i{transition:none}}
/* ===== Unbound 全站补齐（A 组学习类）：与批准页同一套令牌/共享类 =====
   页面骨架、标题层级、焦点、触控、弹层与减少动态在此收口；
   颜色一律 var(--ub-*)，深色随令牌切换，不写页面级深色色值。 */
.ub-page {
  min-height: calc(100dvh - var(--tabbar-h, 0px));
}
.ub-page-head {
  justify-content: flex-start;
  align-items: flex-start;
}
.ub-page-head > div {
  flex: 1;
  min-width: 0;
}
.ub-title {
  font-size: clamp(24px, 3vw, 32px);
}
.ub-page-head .ub-icon-btn {
  width: var(--ub-touch-min);
  height: var(--ub-touch-min);
  flex: none;
}
.ub-subtitle {
  margin-top: var(--ub-space-1);
  font-size: var(--ub-text-sm);
  line-height: var(--ub-leading-snug);
}
.ub-label {
  display: block;
  margin: var(--ub-space-4) 0 var(--ub-space-2);
}
.ub-field > .ub-label,
.ub-field > span {
  margin: 0;
}
:where(button, a, input, select, textarea, summary, [tabindex]):focus-visible {
  outline: 2px solid var(--ub-focus);
  outline-offset: 3px;
}
input[type='checkbox'],
input[type='radio'],
input[type='range'] {
  accent-color: var(--ub-blue);
}
.sheet {
  background: var(--ub-surface);
  color: var(--ub-ink);
  border: 1px solid var(--ub-border);
  box-shadow: var(--ub-shadow-raised);
}
.sheet-title {
  font-size: var(--ub-text-xl);
  font-weight: var(--ub-weight-heading);
  letter-spacing: var(--ub-tracking-tight);
  color: var(--ub-ink);
}
.mask {
  background: rgba(15, 23, 42, 0.42);
}
@media (prefers-reduced-motion: reduce) {
  :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}

.cloze-page {
  max-width: 860px;
}
.page-head-block {
  display: block;
}
.page-head-block .ub-title {
  font-size: var(--ub-text-display);
}
.memory-progress {
  display: grid;
  gap: var(--ub-space-2);
  margin: var(--ub-space-3) 0 var(--ub-space-4);
  color: var(--ub-sub);
  font-size: var(--ub-text-caption);
}
.memory-progress > div:first-child {
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--ub-space-1);
}
.answer {
  background: var(--ub-success-soft);
  border-inline-start: 3px solid var(--ub-success);
  color: var(--ub-ink);
}
.answer.hidden {
  background: transparent;
  border: 1px dashed var(--ub-border);
  color: var(--ub-faint);
}
.list-tools {
  flex-wrap: wrap;
}
.list-tools .ub-btn {
  white-space: nowrap;
}
</style>
