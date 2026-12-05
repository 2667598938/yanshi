<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { ownerOperations } from '../api/owner'
const props=defineProps({token:{type:String,required:true},drafts:{type:Object,default:()=>({})}})
const emit=defineEmits(['processed','session-invalid'])
const data=ref(null),selected=ref(null),action=ref('create'),confirmed=ref(false),preview=ref(false),busy=ref(false),loading=ref(false),error=ref(''),message=ref('')
const controller=new AbortController();let alive=true
const key=computed(()=>selected.value?'announcement:'+selected.value.id:'announcement:new')
const draft=computed(()=>props.drafts[key.value] ||= {content:selected.value?.content||'',reason:'',revision:selected.value?.revision||null,requestId:crypto.randomUUID().replaceAll('-','')})
const changedSource=computed(()=>selected.value&&draft.value.revision!==selected.value.revision)
const labels={create:'发布新公告',edit:'修改正文',enable:'重新上架',disable:'下架公告'}
watch(()=>[draft.value.content,draft.value.reason,action.value,selected.value?.id],()=>{preview.value=false;confirmed.value=false})
function fail(e){if(alive){error.value=e.message;if(e.status===401)emit('session-invalid')}}
async function load(more=false){
 if(busy.value||loading.value)return
 loading.value=true;error.value='';selected.value=null;action.value='create';preview.value=false;confirmed.value=false
 try{const result=await ownerOperations('/announcements'+(more&&data.value?.next_before_id?'?before_id='+data.value.next_before_id:''),{token:props.token,signal:controller.signal});if(alive)data.value={...result,items:more?[...data.value.items,...result.items]:result.items}}
 catch(e){fail(e)}finally{if(alive)loading.value=false}
}
function choose(row,kind){if(busy.value||loading.value)return;selected.value=row;action.value=kind;preview.value=false;confirmed.value=false;error.value='';message.value=''}
function newRequest(){delete props.drafts['announcement:new'];preview.value=false;confirmed.value=false;error.value='';message.value='已开始新的公告草稿'}
function adopt(){draft.value.revision=selected.value.revision;preview.value=false;confirmed.value=false}
async function submit(){
 if(busy.value||loading.value)return
 error.value='';message.value=''
 if(!preview.value||!confirmed.value||changedSource.value){error.value='请对比最新版本、预览并确认公开展示影响';return}
 busy.value=true
 try{
  const body={reason:draft.value.reason,confirm_exposure:true,...(action.value==='create'?{content:draft.value.content,client_request_id:draft.value.requestId}:{expected_revision:draft.value.revision,action:action.value,...(action.value==='edit'?{content:draft.value.content}:{})})}
  const result=await ownerOperations('/announcements'+(selected.value?'/'+selected.value.id+'/actions':''),{token:props.token,body,signal:controller.signal})
  if(!alive)return
  message.value=(result.result.replayed?'原发布已完成，未重复创建。':'操作已完成。')+'回执：'+result.receipt_id
  delete props.drafts[key.value];selected.value=null;action.value='create';preview.value=false;confirmed.value=false;emit('processed')
 }catch(e){fail(e)}finally{if(alive)busy.value=false}
 if(alive&&!error.value)await load()
}
onMounted(()=>load());onBeforeUnmount(()=>{alive=false;controller.abort()})
</script>
<template>
 <section class="owner-announcements" aria-label="Owner 公告运营">
  <h2>公告发布与下架</h2>
  <p>公告是向所有访问者公开的纯文本。先预览再确认；下架保留原记录。刷新后可对比服务器最新版本。</p>
  <p v-if="error" role="alert">{{error}}</p><p v-if="message" role="status">{{message}}</p>
  <button type="button" class="btn btn-glass" :disabled="busy||loading" @click="load()">刷新公告</button>
  <p v-if="!data">{{loading?'正在读取公告…':'公告尚未读取成功'}}</p>
  <template v-else>
   <p v-if="!data.items.length">暂无公告</p>
   <article v-for="item in data.items" :key="item.id" class="announcement-row">
    <p>#{{item.id}} · {{item.is_active?'展示中':'已下架'}} · 版本 {{item.revision}}</p><p class="plain">{{item.content}}</p>
    <button class="btn btn-glass" :disabled="busy||loading" @click="choose(item,'edit')">修改公告 #{{item.id}}</button>
    <button class="btn btn-glass" :disabled="busy||loading" @click="choose(item,item.is_active?'disable':'enable')">{{item.is_active?'下架':'上架'}} #{{item.id}}</button>
   </article>
   <button v-if="data.next_before_id" class="btn btn-glass" :disabled="busy||loading" @click="load(true)">读取更早公告</button>
  </template>
  <button v-if="selected" class="btn btn-glass" :disabled="busy" @click="choose(null,'create')">返回新公告草稿</button>
  <p v-if="!selected&&error">若发布结果不明，请先刷新核查已有公告。修改后的内容不能复用旧请求号。</p>
  <button v-if="!selected&&error" type="button" class="btn btn-glass" :disabled="busy||loading" @click="newRequest">已核查原发布结果，开始另一条公告</button>
  <form class="announcement-form" @submit.prevent="submit">
   <h3>{{labels[action]}}{{selected?' #'+selected.id:''}}</h3>
   <fieldset :disabled="busy||loading">
    <template v-if="action==='create'||action==='edit'"><label for="owner-announcement-content">公开正文</label><textarea id="owner-announcement-content" v-model="draft.content" maxlength="1000" required rows="4" /></template>
    <p v-else class="plain">{{selected?.content}}</p>
    <label for="owner-announcement-reason">操作原因（回执记录）</label><textarea id="owner-announcement-reason" v-model="draft.reason" minlength="5" maxlength="300" required rows="2" />
    <aside v-if="changedSource"><p>草稿基于旧版本。服务器最新正文：</p><p class="plain">{{selected.content}}</p><button type="button" class="btn btn-glass" @click="adopt">已对比最新公告，保留草稿继续编辑</button></aside>
    <button type="button" class="btn btn-glass" :disabled="!!changedSource" @click="preview=true">预览公开效果</button>
    <aside v-if="preview" class="announcement-preview"><h4>{{action==='disable'?'下架后此公告不再公开展示':'公开展示预览'}}</h4><p v-if="action!=='disable'" class="plain">{{action==='enable'?selected.content:draft.content}}</p></aside>
    <label><input v-model="confirmed" type="checkbox" :disabled="!preview||!!changedSource">我已预览并确认此操作会影响所有访问者</label>
    <button class="btn btn-primary" :disabled="!preview||!confirmed||!!changedSource">确认{{labels[action]}}</button>
   </fieldset>
  </form>
 </section>
</template>
<style scoped>
.owner-announcements{margin-top:1rem}.announcement-row,.announcement-form{border-top:1px solid var(--border);padding:1rem 0}.plain{white-space:pre-wrap;overflow-wrap:anywhere}.announcement-row .btn{margin:0 .5rem .5rem 0}fieldset{border:0;padding:0;display:grid;gap:.6rem;min-width:0}textarea{width:100%;box-sizing:border-box}.announcement-preview{padding:1rem;background:var(--bg-secondary);border:1px solid var(--border);border-radius:12px}
</style>
