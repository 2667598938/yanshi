<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useTimeNodesStore } from '../stores/timeNodes'
import { useProfileStore } from '../stores/profile'
import { useAuthStore } from '../stores/auth'
import { useLearningSettingsStore } from '../stores/learningSettings'
import { useToast } from '../composables/useToast'
import { askConfirm } from '../composables/useConfirm'
const router=useRouter(), nodes=useTimeNodesStore(), profile=useProfileStore(), auth=useAuthStore()
const {toast}=useToast()
const learningSettings=useLearningSettingsStore()
const bulletStateText=computed(()=>learningSettings.value.bulletEnabled?'已开启':'已关闭')
async function toggleBullets(){
  try{await learningSettings.save({...learningSettings.value,bulletEnabled:!learningSettings.value.bulletEnabled})}
  catch(e){toast(e.message||'设置保存失败')}
}
onMounted(()=>learningSettings.load(true).catch(()=>{}))
const editing=ref(null), form=ref(null), motto=ref(auth.user?.custom_motto || '')
onMounted(()=>nodes.load(true))
function edit(row) {
  editing.value=row?.id || null
  form.value=row ? {...row.value} : {node_name:'',target_date:'',show_on_home:true,custom_msg:''}
}
async function save() {
  if (!form.value.node_name.trim() || !/^\d{4}-\d{2}-\d{2}$/.test(form.value.target_date)) return toast('请填写名称和有效日期')
  try { await nodes.save(editing.value,{...form.value,node_name:form.value.node_name.trim()});form.value=null;toast('已保存，联网后同步至本人其他设备') }
  catch(e){toast(e.message)}
}
async function remove(row) {
  if (!(await askConfirm('删除这个时间节点？'))) return
  try {await nodes.remove(row.id)} catch(e){toast(e.message)}
}
async function saveMotto(){try{await profile.save({custom_motto:motto.value});toast('个人寄语已保存')}catch(e){toast(e.message)}}
</script>
<template>
  <div class="page"><button class="btn btn-outline" @click="router.back()">返回</button><h2>我的时间节点</h2>
    <p>仅本人可见，不参与小组共享。预置日期是可修改、可删除的示例。</p>
    <div class="card mt16 bullet-card">
      <div class="bullet-row">
        <div><strong>梦校励志弹幕</strong><p class="bullet-sub">开关控制首页与梦校墙是否轮播你的寄语；文案在下方“我的专属长寄语”与励志区投稿里写。</p></div>
        <button type="button" class="bullet-switch" role="switch" :aria-checked="learningSettings.value.bulletEnabled" :class="{ on: learningSettings.value.bulletEnabled }" @click="toggleBullets"><span class="bullet-knob"></span><span class="bullet-state">{{ bulletStateText }}</span></button>
      </div>
      <p class="bullet-sub">校训随梦校在梦校管理里改，签名在“我的 → 账号与会员 → 名片卡 → 编辑资料”里改，不再另设写字的地方。</p>
    </div>
    <button class="btn btn-primary" @click="edit(null)">新增节点</button>
    <div v-for="row in nodes.list" :key="row.id" class="card mt16">
      <strong>{{row.value.node_name}}</strong> · {{row.value.target_date}} · {{row.value.show_on_home?'首页显示':'仅此处保留'}}
      <p>{{row.value.custom_msg}}</p><button class="btn btn-outline btn-sm" @click="edit(row)">编辑</button><button class="btn btn-outline btn-sm" @click="remove(row)">删除</button>
    </div>
    <div v-if="form" class="card mt16">
      <label>名称<input v-model="form.node_name" class="input" maxlength="80" /></label>
      <label>日期<input v-model="form.target_date" type="date" class="input" /></label>
      <label><input v-model="form.show_on_home" type="checkbox" />在首页展示</label>
      <label>节点寄语<textarea v-model="form.custom_msg" class="input" maxlength="500"></textarea></label>
      <button class="btn btn-primary" @click="save">保存节点</button><button class="btn btn-outline" @click="form=null">取消</button>
    </div>
    <div class="card mt16"><label>我的专属长寄语<textarea v-model="motto" class="input" maxlength="500" placeholder="留空只显示随机文案或节点寄语"></textarea></label><button class="btn btn-primary" @click="saveMotto">保存寄语</button></div>
  </div>
</template>
<style scoped>label{display:block;margin:12px 0} p{font-size: 14px;line-height:1.7}button{margin:4px}
.bullet-card{padding:16px}
.bullet-row{display:flex;align-items:flex-start;gap:12px;justify-content:space-between}
.bullet-row strong{font-size:15px}
.bullet-sub{font-size:13px;color:var(--sub);line-height:1.7;margin:6px 0 0}
.bullet-switch{flex-shrink:0;display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);background:#eef2f7;color:var(--sub);border-radius:999px;padding:5px 10px 5px 5px;font-size:13px;font-weight:700;cursor:pointer}
.bullet-switch.on{background:var(--primary);border-color:var(--primary);color:#fff}
.bullet-knob{width:20px;height:20px;border-radius:50%;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.2)}
.bullet-state{white-space:nowrap}
</style>
