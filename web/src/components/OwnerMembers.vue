<script setup>
import { ref, toRef, onMounted, onBeforeUnmount } from 'vue'
import { ownerOperations } from '../api/owner'
const props = defineProps({ token: { type: String, required: true }, drafts: { type: Object, default: () => ({}) } })
const emit = defineEmits(['processed','session-invalid'])
const data=ref(null), query=ref(''), status=ref('all'), selected=ref(null), confirmed=ref(false), error=ref(''), message=ref(''), loading=ref(false), busy=ref(false)
const drafts=toRef(props,'drafts'), controller=new AbortController()
let alive=true
const statusLabels={active:'正常',banned:'已封禁',deleted:'已注销',all:'全部状态'}
const actionLabels={ban:'封禁账号',unban:'解除封禁',revoke_sessions:'撤销登录会话'}
function draft(item){return drafts.value['member:'+item.id] ||= {action:item.status==='banned'?'unban':'ban',reason:''}}
function fail(e){if(alive){error.value=e.message;if(e.status===401)emit('session-invalid')}}
async function load(more=false){
 if(loading.value||busy.value)return
 loading.value=true;error.value='';selected.value=null;confirmed.value=false
 try{
  const params=new URLSearchParams({q:query.value.trim(),status:status.value,...(more&&data.value?.next_after_id?{after_id:data.value.next_after_id}:{})})
  const result=await ownerOperations('/members?'+params,{token:props.token,signal:controller.signal})
  if(!alive)return
  data.value={...result,items:more?[...(data.value?.items||[]),...result.items]:result.items};selected.value=null;confirmed.value=false
 }catch(e){fail(e)}finally{if(alive)loading.value=false}
}
function choose(item){if(busy.value||loading.value)return;selected.value=item;confirmed.value=false;error.value='';message.value='';draft(item)}
async function submit(){
 if(busy.value||loading.value||!selected.value)return
 error.value='';message.value=''
 if(!confirmed.value){error.value='请确认目标账号和全部会话失效的影响';return}
 const item=selected.value, input=draft(item)
 busy.value=true
 try{
  const result=await ownerOperations('/members/'+item.id+'/actions',{token:props.token,signal:controller.signal,
   body:{expected_revision:item.revision,action:input.action,reason:input.reason,confirm_sessions:true}})
  if(!alive)return
  message.value=actionLabels[input.action]+'已完成，目标账号旧会话失效。回执：'+result.receipt_id
  delete drafts.value['member:'+item.id];selected.value=null;confirmed.value=false;emit('processed')
 }catch(e){fail(e)}finally{if(alive)busy.value=false}
 if(alive&&!error.value)await load()
}
onMounted(()=>load())
onBeforeUnmount(()=>{alive=false;controller.abort()})
</script>
<template>
 <section class="owner-members" aria-label="Owner 学习账号管理">
  <h2>学习账号与登录安全</h2>
  <p>按平台账号编号、昵称或邮箱查找。此处不能设置用户密码、改学习记录、修改绑定或恢复已注销账号。</p>
  <form class="member-search" @submit.prevent="load()">
   <label for="owner-member-query">账号查找</label><input id="owner-member-query" v-model="query" maxlength="254" :disabled="busy||loading" />
   <label for="owner-member-status">账号状态</label><select id="owner-member-status" v-model="status" :disabled="busy||loading"><option v-for="(label,value) in statusLabels" :key="value" :value="value">{{label}}</option></select>
   <button class="btn btn-outline" :disabled="busy||loading">查找账号</button>
  </form>
  <p v-if="loading" role="status">正在读取账号…</p><p v-if="error" role="alert">{{error}}</p><p v-if="message" role="status">{{message}}</p>
  <p v-if="!data&&!loading">账号列表尚未读取成功。</p><p v-else-if="data&&!data.items.length">没有匹配的账号。</p>
  <article v-for="item in data?.items||[]" :key="item.id">
   <h3>账号 #{{item.id}} · {{item.nickname}}</h3><p>{{item.role_label}} · {{statusLabels[item.status]||'未知状态'}} · {{item.email_hint}}</p>
   <p v-if="item.status_reason">封禁说明：{{item.status_reason}}</p><button v-if="item.can_manage" class="btn btn-outline" :disabled="busy||loading" @click="choose(item)">处理账号 #{{item.id}}</button><p v-else>只读，不能从学习账号入口操作。</p>
  </article>
  <button v-if="data?.next_after_id" class="btn btn-outline" :disabled="busy||loading" @click="load(true)">读取更多账号</button>
  <form v-if="selected" class="member-action" @submit.prevent="submit">
   <h3>核对目标：账号 #{{selected.id}} · {{selected.nickname}}</h3><p>{{selected.email_hint}} · {{statusLabels[selected.status]}}</p>
   <label for="owner-member-action">操作</label><select id="owner-member-action" v-model="draft(selected).action" :disabled="busy||loading"><option value="ban" :disabled="selected.status!=='active'">封禁账号</option><option value="unban" :disabled="selected.status!=='banned'">解除封禁</option><option value="revoke_sessions">撤销登录会话</option></select>
   <label for="owner-member-reason">原因（至少五个字；封禁说明会提供给用户）</label><textarea id="owner-member-reason" v-model="draft(selected).reason" maxlength="300" :disabled="busy||loading" />
   <p>三种操作都会撤销目标学习账号的全部旧会话。解封不恢复旧令牌，用户需重新登录；学习记录和已有权益保留。</p>
   <label><input v-model="confirmed" type="checkbox" :disabled="busy||loading" />我已核对目标并确认全部旧会话失效</label>
   <button class="btn btn-primary" :disabled="busy||loading">确认账号操作</button><button type="button" class="btn btn-outline" :disabled="busy||loading" @click="selected=null;confirmed=false">取消处理</button>
  </form>
 </section>
</template>
<style scoped>.owner-members{margin:24px 0;padding:20px 0;border-block:1px solid #ccc;overflow-wrap:anywhere}form{display:grid;gap:10px}article{padding:14px 0;border-bottom:1px solid #ddd}input:not([type=checkbox]),select,textarea{min-width:0;max-width:100%;box-sizing:border-box;padding:10px;font:inherit;border:1px solid #bbb;border-radius:8px}textarea{min-height:80px}button{margin:8px 8px 8px 0}[role=alert]{color:#a12030}[role=status]{color:#256044}</style>
