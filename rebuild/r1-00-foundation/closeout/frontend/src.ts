import { createApp, defineComponent, h, ref } from 'vue'
const Probe=defineComponent({setup(){const count=ref<number>(0);return ()=>h('button',{onClick:()=>count.value++},'synthetic: '+count.value)}})
createApp(Probe).mount('#app')
