<script setup>
import { ref,watch,onBeforeUnmount } from 'vue'
import { authApi } from '../api'
import { useAuthStore } from '../stores/auth'
const auth=useAuthStore(),data=ref(null),password=ref(''),code=ref(''),sent=ref(false),loading=ref(false),busy=ref(false),error=ref(''),message=ref('')
let generation=0,alive=true
function current(){const check=generation,uid=auth.user?.id;return()=>alive&&check===generation&&uid===auth.user?.id}
async function load(){
 if(!auth.user||loading.value||busy.value)return
 const valid=current();loading.value=true;error.value='';message.value=''
 try{const result=await authApi.emailVerification();if(valid())data.value=result}
 catch(e){if(valid())error.value=e.message}finally{if(valid())loading.value=false}
}
async function send(){
 if(busy.value||loading.value||!password.value)return
 const valid=current(),proof=password.value;password.value='';busy.value=true;error.value='';message.value='';code.value=''
 try{const result=await authApi.sendEmailVerification(proof);if(result.sent!==true)throw new Error('发送结果未确认，请稍后重试');if(valid()){sent.value=true;message.value='验证码已提交发送至 '+result.email_hint+'，请在五分钟内填写。'}}
 catch(e){if(valid())error.value=e.message}finally{if(valid())busy.value=false}
}
async function confirm(){
 if(busy.value||loading.value||!code.value)return
 const valid=current(),proof=code.value;code.value='';busy.value=true;error.value='';message.value=''
 try{const result=await authApi.verifyEmail(proof);if(result.verified!==true)throw new Error('验证结果未确认，请刷新状态核查');if(valid()){data.value=result;sent.value=false;message.value='当前账号邮箱已核验。'}}
 catch(e){if(valid())error.value=e.message}finally{if(valid())busy.value=false}
}
watch(()=>auth.user?.id,()=>{generation++;data.value=null;password.value='';code.value='';sent.value=false;error.value='';message.value='';loading.value=false;busy.value=false;load()},{immediate:true,flush:'sync'})
onBeforeUnmount(()=>{alive=false;generation++;password.value='';code.value=''})
</script>
<template>
 <section class="card email-verification" aria-label="当前邮箱安全验证">
  <h2>当前邮箱安全验证</h2>
  <p>先验证当前密码，再到账号已登记的邮箱查看验证码。</p>
  <p v-if="error" role="alert">{{error}}</p><p v-if="message" role="status">{{message}}</p>
  <button type="button" class="btn btn-outline btn-sm" :disabled="busy||loading" @click="load">刷新邮箱验证状态</button>
  <p v-if="!data">{{loading?'正在读取验证状态…':'邮箱验证状态尚未读取成功'}}</p>
  <template v-else>
   <p>{{data.email_hint}} · {{data.verified?'已有当前邮箱验证记录':'尚无当前邮箱验证记录'}}</p>
   <form v-if="!data.verified" class="email-proof-send" @submit.prevent="send">
    <label for="email-proof-password">当前研时密码</label><input id="email-proof-password" v-model="password" type="password" autocomplete="current-password" maxlength="72" required :disabled="busy||loading">
    <button class="btn btn-primary" :disabled="busy||loading||!password">{{busy?'正在处理…':'验证密码并发送验证码'}}</button>
   </form>
   <form v-if="sent&&!data.verified" class="email-proof-confirm" @submit.prevent="confirm">
    <label for="email-proof-code">邮箱中的验证码</label><input id="email-proof-code" v-model="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" required :disabled="busy||loading">
    <button class="btn btn-primary" :disabled="busy||loading||!code">确认验证当前邮箱</button>
   </form>
  </template>
 </section>
</template>
<style scoped>
.email-verification{overflow-wrap:anywhere}form{display:grid;gap:10px;margin-top:16px}input{font:inherit;width:100%;min-width:0;box-sizing:border-box;padding:12px;border:1px solid #bbb;border-radius:10px}[role=alert]{color:#a12030}[role=status]{color:#256044}
</style>
