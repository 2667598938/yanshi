<template>
  <div class="page cloze-page unbound-r2">
    <header class="page-head">
      <h1>挖空背诵</h1>
      <p class="sub">把要背的句子挖空，逐张揭示答案，自己考自己。</p>
    </header>

    <section class="glass-card form-card">
      <h2>新增卡片</h2>
      <label class="field">
        <span>挖空文本</span>
        <textarea
          v-model="form.front"
          rows="3"
          maxlength="5000"
          placeholder="例如：____ 是马克思主义中国化时代化的最新成果（答案处留空或写 ____）"
        ></textarea>
      </label>
      <label class="field">
        <span>答案</span>
        <input
          v-model="form.answer"
          type="text"
          maxlength="500"
          placeholder="例如：习近平新时代中国特色社会主义思想"
        />
      </label>
      <label class="field">
        <span>科目（可选）</span>
        <input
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
        <button class="btn-primary" :disabled="!canSubmit || busy" @click="addCard">
          新增卡片
        </button>
      </div>
      <p v-if="error" class="error">{{ error }}</p>
    </section>
    <BlankEditor ref="blankEditor" :subject="form.subject" @saved="receiveCard" />

    <section class="glass-card list-card">
      <div class="list-head">
        <h2>我的卡片（{{ cards.length }} 张）</h2>
        <div class="list-tools">
          <select v-model="filterSubject" :disabled="busy" aria-label="按科目筛选">
            <option value="">全部科目</option>
            <option v-for="name in subjectNames" :key="name" :value="name">{{ name }}</option>
          </select>
          <button class="btn-ghost" :disabled="busy || !filtered.length" @click="revealAll">全部揭示</button>
          <button v-if="revealed.size" :disabled="busy" class="btn-ghost" @click="hideAll">全部隐藏</button>
        </div>
      </div>

      <p v-if="revealError" role="alert" class="error">{{ revealError }}</p>
      <p v-if="filtered.length" class="empty">揭示答案或查看版本会将已到期卡片的所有空位记为辅助回忆。全部揭示只处理当前筛选。</p>
      <div v-if="!loading && filtered.length" class="ub-memory-progress">
        <div><span>当前科目筛选 · 已揭示 {{ filtered.filter(card => revealed.has(card.id)).length }} / {{ filtered.length }} 张</span><small>揭示不等于掌握</small></div>
        <div class="ub-memory-track" role="progressbar" aria-label="当前筛选卡片已揭示比例" :aria-valuenow="filtered.filter(card => revealed.has(card.id)).length" aria-valuemin="0" :aria-valuemax="filtered.length"><i :style="{ width: (filtered.filter(card => revealed.has(card.id)).length / filtered.length * 100) + '%' }"></i></div>
      </div>
      <p v-if="loading" class="empty">加载中…</p>
      <p v-else-if="!filtered.length" class="empty">{{ cards.length ? '当前科目没有卡片，可切换科目查看。' : '还没有挖空卡片，先新增一张开始背诵。' }}</p>
      <ul v-else class="cloze-list">
        <li v-for="card in filtered" :key="card.id" class="cloze-item">
          <div class="cloze-front">{{ card.front }}</div>
          <div class="cloze-meta">
            <span v-if="card.subject" class="tag">{{ card.subject }}</span>
            <span :key="revealed.has(card.id) ? 'revealed' : 'hidden'" class="answer" :class="{ hidden: !revealed.has(card.id) }" aria-live="polite">
              {{ revealed.has(card.id) ? card.answer : '答案已隐藏，点击揭示查看' }}
            </span>
          </div>
          <div class="cloze-actions">
            <button
              v-if="card.version"
              class="btn-ghost"
              :aria-expanded="practicing === card.id"
              @click="practicing = practicing === card.id ? null : card.id"
            >
              {{ practicing === card.id ? '收起自评' : '逐项作答' }}
            </button>
            <button class="btn-ghost" :disabled="busy" :aria-expanded="revealed.has(card.id)" @click="toggleReveal(card)">
              {{ revealed.has(card.id) ? '隐藏答案' : '揭示答案' }}
            </button>
            <button v-if="card.version" class="btn-ghost" :disabled="busy" @click="showVersion(card)">查看版本 · {{ card.version }}</button>
            <button class="btn-danger" :disabled="busy" @click="removeCard(card)">删除</button>
          </div>
          <CardPractice
            v-if="practicing === card.id"
            :key="card.id + ':' + card.version"
            :card="card"
            :seen="seen.has(card.id)"
            @occurrence="syncOccurrence(card, $event)"
          />
        </li>
      </ul>
    </section>
  </div>
</template>

<script setup>
import CardPractice from '../components/CardPractice.vue'
import BlankEditor from '../components/BlankEditor.vue'
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { localAccountScope } from '../../../platform/db'
import { http } from '../../../platform/http/client'
import { useToast } from '../../../shared/composables/useToast'
import { useSubjectsStore } from '../stores/subjects'

const scope = localAccountScope()
let live = true
onBeforeUnmount(() => {
  live = false
})
const { toast } = useToast()
const subjects = useSubjectsStore()
const subjectNames = computed(() =>
  [...new Set([...subjects.active.map((s) => s.name), ...cards.value.map((c) => c.subject).filter(Boolean)])],
)

const blankEditor = ref(null)
const practicing = ref(null)
const seen = ref(new Set())
const cards = ref([])
function receiveCard(row) {
  cards.value = [row, ...cards.value.filter((c) => c.id !== row.id)]
  practicing.value = null
  seen.value.delete(row.id)
  revealed.value.delete(row.id)
  filterSubject.value = ''
  toast('卡片已保存')
}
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
    seen.value.delete(card.id)
    if (practicing.value === card.id) practicing.value = null
    revealed.value.delete(card.id)
    toast('卡片已删除')
  } catch (e) {
    error.value = e.message || '删除失败'
  } finally {
    busy.value = false
  }
}

function syncOccurrence(card, occurrence) {
  if ((card.practice_occurrence ?? null) === occurrence) return
  card.practice_occurrence = occurrence
  seen.value.delete(card.id)
  revealed.value.delete(card.id)
}

const revealError = ref('')
async function expose(rows, viewVersion = false) {
  if (busy.value || !live || !scope.isCurrent() || !rows.length) return
  busy.value = true
  revealError.value = ''
  try {
    const stamped = rows
      .filter((card) => card.version)
      .map(({ id, version, created_at, practice_occurrence }) => ({
        id,
        version,
        created_at,
        // 新建或换版回执可能省略轮次。显式传空，防止异端刚开始的首轮被当作旧端揭示。
        practice_occurrence: practice_occurrence ?? null,
      }))
    if (stamped.length) {
      const response = await http.post('/v3/cloze-cards/reveal', { cards: stamped })
      if (!live || !scope.isCurrent()) return
      const currentRows = new Map(rows.map((row) => [row.id, row]))
      if (
        response?.confirmed?.length !== stamped.length ||
        stamped.some(
          ({ id, practice_occurrence }, index) =>
            response.confirmed[index] !== id ||
            (currentRows.get(id)?.practice_occurrence ?? null) !== practice_occurrence,
        ) ||
        rows.some((row) => !cards.value.includes(row))
      ) throw new Error('卡片已变化或确认不完整')
    }
    for (const row of rows) {
      seen.value.add(row.id)
      if (!viewVersion) revealed.value.add(row.id)
    }
    if (viewVersion) await blankEditor.value.load(rows[0])
  } catch (e) {
    if (live && scope.isCurrent()) {
      revealError.value = (e.message || '未能确认辅助记录') + '，请刷新核对后再试。'
    }
  } finally {
    busy.value = false
  }
}

function showVersion(card) {
  return expose([card], true)
}
function toggleReveal(card) {
  if (revealed.value.has(card.id)) revealed.value.delete(card.id)
  else return expose([card])
}
function revealAll() {
  return expose(filtered.value.filter((card) => !revealed.value.has(card.id)))
}
function hideAll() {
  revealed.value = new Set()
}

onMounted(load)
</script>

<style scoped>
.page {
  max-width: 860px;
  margin: 0 auto;
  padding: 20px 16px 80px;
}
.page-head h1 {
  font-size: 22px;
  margin: 0 0 4px;
  color: #1e1b4b;
}
.page-head .sub {
  margin: 0 0 16px;
  color: #64748b;
  font-size: 14px;
}
.glass-card {
  background: rgba(255, 255, 255, 0.72);
  backdrop-filter: blur(12px);
  border: 1px solid rgba(79, 70, 229, 0.16);
  border-radius: 16px;
  padding: 18px;
  margin-bottom: 16px;
  box-shadow: 0 8px 24px rgba(79, 70, 229, 0.08);
}
.glass-card h2 {
  font-size: 16px;
  margin: 0 0 12px;
  color: #312e81;
}
.field {
  display: block;
  margin-bottom: 12px;
}
.field > span {
  display: block;
  font-size: 13px;
  color: #475569;
  margin-bottom: 4px;
}
.field input,
.field textarea,
.list-tools select {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid #c7d2fe;
  border-radius: 10px;
  padding: 9px 12px;
  font-size: 14px;
  background: #fff;
  color: #1e293b;
}
.field input:focus,
.field textarea:focus,
.list-tools select:focus {
  outline: 2px solid #4f46e5;
  outline-offset: 0;
  border-color: #4f46e5;
}
.form-actions {
  display: flex;
  justify-content: flex-end;
}
.btn-primary {
  background: linear-gradient(135deg, #4f46e5, #8b5cf6);
  color: #fff;
  border: none;
  border-radius: 10px;
  padding: 9px 20px;
  font-size: 14px;
  cursor: pointer;
}
.btn-primary:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.btn-ghost {
  background: #eef2ff;
  color: #4f46e5;
  border: 1px solid #c7d2fe;
  border-radius: 8px;
  padding: 6px 12px;
  font-size: 13px;
  cursor: pointer;
}
.btn-ghost:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.btn-danger {
  background: #fff;
  color: #dc2626;
  border: 1px solid #fecaca;
  border-radius: 8px;
  padding: 6px 12px;
  font-size: 13px;
  cursor: pointer;
}
.error {
  color: #dc2626;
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
.empty {
  color: #94a3b8;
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
  border: 1px solid #e0e7ff;
  border-radius: 12px;
  padding: 14px;
  background: #fff;
}
.cloze-front {
  font-size: 15px;
  line-height: 1.7;
  color: #1e293b;
  white-space: pre-wrap;
}
.cloze-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-top: 10px;
}
.tag {
  background: #eef2ff;
  color: #4f46e5;
  border-radius: 999px;
  padding: 2px 10px;
  font-size: 12px;
}
.answer {
  font-size: 14px;
  color: #0f766e;
  font-weight: 600;
}
.answer.hidden {
  color: #94a3b8;
  font-weight: 400;
}
.cloze-actions {
  display: flex;
  gap: 8px;
  margin-top: 10px;
}
</style>

<style scoped>
/* Unbound R2: local presentation only; existing data/store contracts remain authoritative. */
@keyframes ub-r2-rise { from { opacity:0; transform:translateY(5px); } to { opacity:1; transform:none; } }
@keyframes ub-r2-grow-x { from { transform:scaleX(0); } to { transform:scaleX(1); } }
@keyframes ub-r2-grow-y { from { transform:scaleY(0); } to { transform:scaleY(1); } }
@media(prefers-reduced-motion:reduce) {
  .unbound-r2 :where(*, *::before, *::after) { animation:none!important; transition:none!important; }
}
.unbound-r2 { --ub-panel:var(--card,#fff); --ub-stroke:var(--line,#e2e8f0); --ub-blue:var(--primary,#2866d2); --ub-muted:var(--sub,#64748b); min-width:0; }
.unbound-r2 :is(button,a,input,select,textarea,[tabindex]):focus-visible { outline:2px solid var(--ub-blue); outline-offset:3px; }
.unbound-r2 .glass-card { background:var(--ub-panel); border:1px solid var(--ub-stroke); border-radius:18px; box-shadow:0 4px 20px #243a5e08; backdrop-filter:none; }
.unbound-r2 .page-head h1 { color:var(--ink); font-size:clamp(24px,3vw,32px); letter-spacing:-.035em; font-weight:650; }
.unbound-r2 .page-head .sub { color:var(--ub-muted); line-height:1.65; }
.unbound-r2 .glass-card h2 { color:var(--ink); font-weight:650; }
.unbound-r2 .summary-row { display:grid; grid-template-columns:repeat(auto-fit,minmax(132px,1fr)); gap:10px; }
.unbound-r2 .summary-item { min-width:0; padding:14px; border:1px solid var(--ub-stroke); border-radius:12px; }
.unbound-r2 .summary-item strong { font-size:clamp(18px,2.5vw,26px); color:var(--ink); font-variant-numeric:tabular-nums; overflow-wrap:anywhere; }
.unbound-r2 .summary-label,.unbound-r2 .hint { color:var(--ub-muted); }
.unbound-r2 .field :is(input,select,textarea),.unbound-r2 .list-head select { background:var(--ub-panel); color:var(--ink); border-color:var(--ub-stroke); min-height:44px; }
.unbound-r2 :is(.btn-primary,.btn-ghost,.btn-danger) { min-height:40px; }
.unbound-r2 .btn-primary { background:var(--ub-blue); }
.unbound-r2 .empty { padding:30px 12px; color:var(--ub-muted); }
@media(max-width:520px) { .unbound-r2 .summary-row {grid-template-columns:repeat(2,minmax(0,1fr));} .unbound-r2 .summary-item{padding:11px;} .unbound-r2 .glass-card{padding:14px;} .unbound-r2 .field :is(input,textarea,select){font-size:16px;} }
.unbound-r2 .cloze-item{border:1px solid var(--ub-stroke);border-radius:15px;background:var(--ub-panel);padding:16px;}
.unbound-r2 .cloze-front{font-size:16px;line-height:1.85;color:var(--ink);overflow-wrap:anywhere;}
.unbound-r2 .cloze-meta{display:flex;align-items:flex-start;flex-wrap:wrap;gap:8px;}
.unbound-r2 .answer{display:block;padding:10px 12px;border-radius:9px;background:#269b8210;color:var(--ink);border-inline-start:3px solid #269b82;animation:ub-r2-rise .24s both;overflow-wrap:anywhere;}
.unbound-r2 .answer.hidden{color:var(--ub-muted);background:transparent;border:1px dashed var(--ub-stroke);}
.unbound-r2 .cloze-actions{gap:8px;flex-wrap:wrap;}
</style>

<style scoped>
.ub-memory-progress { display:grid; gap:8px; margin:12px 0 16px; color:var(--sub); font-size:12px; }
.ub-memory-progress>div:first-child { display:flex; justify-content:space-between; flex-wrap:wrap; gap:5px; }
.ub-memory-track { height:7px; background:var(--line); border-radius:99px; overflow:hidden; }
.ub-memory-track i { display:block; height:100%; border-radius:inherit; background:linear-gradient(90deg,#4b8ded,#62bda9); transition:width .4s cubic-bezier(.2,.8,.2,1); }
@media(prefers-reduced-motion:reduce){.ub-memory-track i{transition:none}}
</style>
