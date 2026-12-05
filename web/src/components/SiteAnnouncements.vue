<script setup>
import { ref,onMounted,onBeforeUnmount } from 'vue'
import { publicApi } from '../api'
const rows=ref(null),error=ref(''),busy=ref(false)
let alive=true,interval
async function load(force=false){
 if(busy.value||(force!==true&&document.visibilityState==='hidden'))return
 busy.value=true
 try{const result=await publicApi.announcements();if(alive){rows.value=result;error.value=''}}
 catch{if(alive)error.value=rows.value?'公告更新失败，当前为上次读取内容':'公告暂时无法读取'}finally{if(alive)busy.value=false}
}
onMounted(()=>{load();window.addEventListener('focus',load);document.addEventListener('visibilitychange',load);interval=setInterval(load,60000)})
onBeforeUnmount(()=>{alive=false;clearInterval(interval);window.removeEventListener('focus',load);document.removeEventListener('visibilitychange',load)})
</script>
<template>
 <section v-if="rows?.length||error" class="card site-announcements" aria-label="平台公告">
  <div class="announcement-heading"><h2>平台公告</h2><button class="btn btn-glass" :disabled="busy" @click="load(true)">刷新公告</button></div>
  <p v-if="error" role="status">{{error}}</p>
  <p v-for="item in rows||[]" :key="item.id" class="plain">{{item.content}}</p>
 </section>
</template>
<style scoped>
.announcement-heading{display:flex;justify-content:space-between;gap:1rem;align-items:center}.announcement-heading h2{margin:0}.plain{white-space:pre-wrap;overflow-wrap:anywhere}
</style>
