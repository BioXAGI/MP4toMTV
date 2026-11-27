'use strict';
const $=id=>document.getElementById(id);
const C={token:null,sets:[],
 async api(path,body){const r=await fetch('/api/candidates/'+path,{cache:'no-store',method:body?'POST':'GET',headers:body?{'Content-Type':'application/json','X-Action-Token':this.token}:{},body:body?JSON.stringify(body):undefined});const d=await r.json();if(!r.ok)throw Error(d.error||'Request failed');return d;},
 img(set,name){return '/api/candidates/image?'+new URLSearchParams({set,name});},
 lab(v){return v==='current'?'当前图':'c'+v;},
 async load(){$('error').textContent='';this.token=(await (await fetch('/api/state',{cache:'no-store'})).json()).token;
  this.sets=(await this.api('sets')).sets;const cur=$('set').value;$('set').replaceChildren(...this.sets.map(s=>{const o=document.createElement('option');o.value=s.id;o.textContent=s.title;return o;}));
  if(cur&&this.sets.some(s=>s.id===cur))$('set').value=cur;this.render();},
 render(){const s=this.sets.find(x=>x.id===$('set').value);const root=$('shots');root.replaceChildren();if(!s){root.textContent='还没有候选集。';return;}
  const done=s.items.filter(x=>x.pick).length;$('status').textContent=`已选 ${done} / ${s.items.length}`+(s.kind==='character'?'（点选即批准进 KG）':'');
  for(const it of s.items){const box=document.createElement('div');box.className='shot';const h=document.createElement('h3');h.textContent=it.label+(it.pick?`  ✓ 已选 ${this.lab(it.pick)}`:'  （未选）');box.append(h);
   const row=document.createElement('div');row.className='row';
   for(const [val,name] of Object.entries(it.files)){const lab=this.lab(val);
    const c=document.createElement('div');c.className='cand'+(String(it.pick)===val?' sel':'');const im=document.createElement('img');im.loading='eager';im.src=this.img(s.id,name);im.alt=name;
    const l=document.createElement('span');l.className='lab';l.textContent=lab;c.append(im,l);
    c.onmouseenter=()=>{const hv=$('hover');hv.querySelector('img').src=im.src;hv.querySelector('span').textContent=`${it.label} ${lab}`;const r=c.getBoundingClientRect();const right=r.left+r.width/2>innerWidth/2;hv.style.left=right?'16px':'auto';hv.style.right=right?'auto':'16px';hv.style.display='block';};
    c.onmouseleave=()=>{$('hover').style.display='none';};c.onclick=()=>this.pick(s,it,val);
    c.ondblclick=e=>{e.stopPropagation();$('big').querySelector('img').src=im.src;$('big').style.display='flex';};row.append(c);}
   if(!Object.keys(it.files).length)row.textContent='生成中…稍后点“刷新”。';box.append(row);root.append(box);}},
 async pick(s,it,choice){try{await this.api('pick',{set:s.id,key:it.key,choice});$('status').textContent=`${it.label} 已选 ${this.lab(choice)}`;await this.load();}catch(e){$('error').textContent=e.message;}}
};
$('reload').onclick=()=>C.load();$('set').onchange=()=>C.render();$('big').onclick=()=>{$('big').style.display='none';};
C.load().catch(e=>{$('error').textContent=e.message;});
