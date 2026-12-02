'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const [bundle, expected] = process.argv.slice(2);
const ctx = vm.createContext({ expected });
vm.runInContext(fs.readFileSync(bundle,'utf8'),ctx,{timeout:5000});
const p=vm.runInContext(`(async()=>{
  const V=Vue;
  const require=(x,msg)=>{if(!x)throw Error(msg);};
  require(V.version===expected,'Vue version mismatch');
  const node=(tag,text='')=>({tag,text,children:[],parent:null});
  const detach=n=>{if(n.parent){const i=n.parent.children.indexOf(n);if(i>=0)n.parent.children.splice(i,1);n.parent=null;}};
  const root=node('root');
  const renderer=V.createRenderer({
    createElement:t=>node(t), createText:t=>node('#text',t), createComment:t=>node('#comment',t),
    insert(n,p,a=null){detach(n);const i=a?p.children.indexOf(a):-1;p.children.splice(i<0?p.children.length:i,0,n);n.parent=p;},
    remove:detach, setText(n,t){n.text=t;},setElementText(n,t){n.text=t;n.children=[];},
    parentNode:n=>n.parent,nextSibling(n){return n.parent?.children[n.parent.children.indexOf(n)+1]||null;},
    patchProp(n,k,o,v){n[k]=v;}
  });
  const count=V.ref(1);
  const render=V.compile('<span>{{ count }}</span>');
  const app=renderer.createApp({setup:()=>({count}),render});
  app.mount(root);
  require(root.children.length===1&&root.children[0].tag==='span'&&root.children[0].text==='1','initial render');
  count.value=2;await V.nextTick();
  require(root.children[0].text==='2','reactive update');
  app.unmount();require(root.children.length===0,'unmount');
  return {version:V.version,compiled_template:true,reactive_update:true,unmount:true,host:'synthetic custom renderer; not browser DOM'};
})()`,ctx,{timeout:5000});
const timer=setTimeout(()=>{console.error('vue smoke timeout');process.exit(1)},10000);
Promise.resolve(p).then(r=>{clearTimeout(timer);assert.equal(r.version,expected);console.log(JSON.stringify(r))},e=>{clearTimeout(timer);console.error(e.message);process.exitCode=1});
