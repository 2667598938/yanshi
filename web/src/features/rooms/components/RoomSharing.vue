<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { roomApi } from '../../../api'
import { askConfirm } from '../../../shared/composables/useConfirm'
import { sharingFields } from '../utils/roomSharing'

const props = defineProps({ room: { type: Object, required: true }, privateMode: Boolean })
const emit = defineEmits(['saved'])
const open = ref(false),
  busy = ref(false),
  error = ref(''),
  notice = ref('')
const revision = ref(''),
  fields = ref([]),
  history = ref(false),
  from = ref(''),
  to = ref(''),
  expires = ref('')
const choices = ref([]),
  mistakes = ref([]),
  more = ref(''),
  loadingChoices = ref(false)
let alive = true
onBeforeUnmount(() => {
  alive = false
})

function local(value) {
  if (!value) return ''
  const d = new Date(value)
  return new Date(+d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}
function fill(data) {
  revision.value = data.revision
  fields.value = [...data.fields]
  history.value = !!data.history_from
  from.value = local(data.history_from)
  to.value = local(data.history_to)
  expires.value = local(data.expires_at)
  choices.value = data.mistakes.map((c) => ({ ...c }))
}
async function load() {
  busy.value = true
  open.value = true
  revision.value = ''
  error.value = notice.value = ''
  mistakes.value = []
  more.value = ''
  try {
    fill(await roomApi.sharing(props.room.id))
  } catch (e) {
    error.value = e.message || '读取失败，请重试'
  } finally {
    busy.value = false
  }
}
async function listQuestions() {
  loadingChoices.value = true
  try {
    const data = await roomApi.sharingMistakes(props.room.id, more.value)
    mistakes.value.push(...data.items)
    more.value = data.next
  } catch (e) {
    error.value = e.message
  } finally {
    loadingChoices.value = false
  }
}
function selectQuestion(row, checked) {
  choices.value = choices.value.filter((c) => c.id !== row.id)
  if (checked) choices.value.push({ id: row.id, revision: row.revision, images: false })
}
const preview = computed(() =>
  [
    ...fields.value.map((f) => sharingFields[f]),
    ...choices.value.map((c) => `错题 ${c.id} 第 ${c.revision} 版${c.images ? '（含图片）' : ''}`),
  ].join('、'),
)
async function save(revoke = false) {
  if (busy.value) return
  error.value = notice.value = ''
  if (!revoke && history.value && (!from.value || !to.value || from.value >= to.value)) {
    error.value = '请填写有效的历史起止时间'
    return
  }
  const rid = props.room.id
  busy.value = true
  try {
    const data = {
      revision: revision.value,
      confirmed: true,
      fields: revoke ? [] : fields.value,
      mistakes: revoke ? [] : choices.value,
    }
    if (!revoke && history.value) {
      data.history_from = new Date(from.value).toISOString()
      data.history_to = new Date(to.value).toISOString()
    }
    if (!revoke && expires.value) data.expires_at = new Date(expires.value).toISOString()
    const question = revoke
      ? '撤回本房间全部学习详情和历史授权？已下载的副本无法召回。'
      : `向「${props.room.name}」当前及后续获准成员共享${preview.value}。\n${history.value ? `另含历史 ${from.value} 至 ${to.value}（不含结束时刻）。` : '不含历史时段。'}有效至${expires.value || '撤回或离开房间'}。确认保存？`
    if (!(await askConfirm(question)) || !alive) return
    const result = await roomApi.saveSharing(rid, data)
    if (!alive) return
    fill(result)
    notice.value = revoke ? '已撤回本房间的学习详情授权' : '已保存本房间的共享设置'
    emit('saved')
  } catch (e) {
    if (e.status === 409) revision.value = ''
    error.value = e.message || '保存结果未确认，请重新读取'
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <section class="card room-sharing" aria-label="学习数据共享">
    <div class="actions">
      <button
        class="btn btn-outline"
        :disabled="busy"
        :aria-expanded="open"
        @click="open ? (open = false) : load()"
      >
        {{ open ? '收起设置' : '我的共享设置' }}
      </button>
      <router-link :to="{ path: '/rooms/learning', query: { room: room.id } }"
        >查看成员授权的学习记录</router-link
      >
    </div>
    <template v-if="open">
      <p>
        本房间当前及后续获准成员可见基本状态。默认不共享学习详情。开启隐私模式后隐藏状态和详情，关闭后恢复有效授权。
      </p>
      <p v-if="privateMode">隐私模式已开启</p>
      <p v-if="busy" role="status">正在处理…</p>
      <p v-if="error" role="alert">{{ error }}</p>
      <p v-if="notice" role="status">{{ notice }}</p>
      <button v-if="!revision && !busy" class="btn btn-outline" @click="load">重新读取</button>
      <fieldset v-if="revision" :disabled="busy">
        <legend>允许本房间查看</legend>
        <div class="choices">
          <label v-for="(name, key) in sharingFields" :key="key"
            ><input v-model="fields" type="checkbox" :value="key" />{{ name }}</label
          >
        </div>
        <p>
          保存后从本次授权和对方加入两者中较晚的时间开始。重新保存会更新起点。历史需单独勾选，时间不明的旧记录保持私密。
        </p>
        <label><input v-model="history" type="checkbox" />另行共享指定时段的历史记录</label>
        <div v-if="history" class="choices">
          <label>从（本地时间）<input v-model="from" type="datetime-local" /></label>
          <label>至（不含）<input v-model="to" type="datetime-local" /></label>
        </div>
        <label
          >授权到期时间（留空至撤回或离房）<input v-model="expires" type="datetime-local"
        /></label>
        <details>
          <summary>逐题选择错题与图片（{{ choices.length }}）</summary>
          <p>
            仅限指定版本的题干、解析、思路、错因、章节和标签，修改后失效。图片须单独同意。最多选择
            50 题。
          </p>
          <div v-for="choice in choices" :key="choice.id" class="actions">
            <span>{{ choice.id }} · 第 {{ choice.revision }} 版</span>
            <label><input v-model="choice.images" type="checkbox" />包括题图和解析图</label>
            <button class="btn btn-outline" @click="selectQuestion(choice, false)">移除</button>
          </div>
          <label v-for="m in mistakes" :key="m.id"
            ><input
              type="checkbox"
              :checked="choices.some((c) => c.id === m.id && c.revision === m.revision)"
              @change="selectQuestion(m, $event.target.checked)"
            />{{ m.title }} · {{ m.id }} · 第 {{ m.revision }} 版</label
          >
          <button
            v-if="!mistakes.length || more"
            class="btn btn-outline"
            :disabled="loadingChoices"
            @click="listQuestions"
          >
            {{ mistakes.length ? '加载更多' : '读取我已同步的错题' }}
          </button>
          <p v-if="!mistakes.length && more === null">暂无已同步的错题</p>
        </details>
        <p>共享预览 · {{ preview || '仅基本状态' }}</p>
        <div class="actions">
          <button class="btn btn-primary" :disabled="!preview" @click="save()">确认共享范围</button>
          <button class="btn btn-outline" @click="save(true)">撤回全部详情</button>
          <button class="btn btn-outline" @click="open = false">取消</button>
        </div>
      </fieldset>
    </template>
  </section>
</template>
<style scoped>
.room-sharing {
  min-width: 0;
  overflow-wrap: anywhere;
  font-size: 14px;
  line-height: 1.6;
}
.actions,
.room-sharing label {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
}
.actions {
  justify-content: space-between;
}
.room-sharing label,
summary {
  min-height: 42px;
  cursor: pointer;
}
fieldset {
  border: 0;
  min-width: 0;
  padding: 0;
  margin: 0;
}
legend {
  font-weight: 600;
}
.choices {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(210px, 100%), 1fr));
  gap: 4px;
}
input[type='datetime-local'] {
  max-width: 100%;
  min-height: 38px;
  padding: 4px;
  border: 1px solid #acb9b4;
  border-radius: 8px;
  font: inherit;
}
[role='alert'] {
  color: #a53029;
}
</style>
