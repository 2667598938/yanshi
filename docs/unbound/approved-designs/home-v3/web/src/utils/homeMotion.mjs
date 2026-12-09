// UI-only motion. No business data mutation, no extra timer engine.
const active=new WeakMap();
export function motion(el,frames,options={}){
 if(!el)return null;
 active.get(el)?.cancel();
 if(matchMedia('(prefers-reduced-motion: reduce)').matches)return null;
 const a=el.animate(frames,{duration:280,easing:'cubic-bezier(.16,1,.3,1)',...options});
 active.set(el,a);a.finished.catch(()=>{}).finally(()=>{if(active.get(el)===a)active.delete(el)});return a;
}
export function numberMotion(el,from,to,format=String){
 if(!el)return;
 active.get(el)?.cancel();
 // Text stays truthful; animate only the presentation of the already committed value.
 el.textContent=format(to);
 return motion(el,[{opacity:.15,transform:`translateY(${to>=from?9:-9}px)`},{opacity:1,transform:'none'}],{duration:360});
}
export function moveIndicator(indicator,target,container){
 if(!indicator||!target||!container)return;
 const r=target.getBoundingClientRect(),c=container.getBoundingClientRect();
 indicator.style.width=r.width+'px';indicator.style.transform=`translateX(${r.left-c.left+container.scrollLeft}px)`;
}
