'use strict';
const $=id=>document.getElementById(id);
const fmt=t=>{t=Math.round(t);const h=Math.floor(t/3600),m=Math.floor(t%3600/60),s=t%60;return (h?h+':'+String(m).padStart(2,'0'):m)+':'+String(s).padStart(2,'0');};
const MS={token:'',sources:[],order:[],job:null,timer:null,
 async api(path,body){const r=await fetch('/api/mv-stitch/'+path,{cache:'no-store',method:body?'POST':'GET',headers:body?{'Content-Type':'application/json','X-Action-Token':this.token}:{},body:body?JSON.stringify(body):undefined});const d=await r.json();if(!r.ok||d.error)throw Error(d.error||r.statusText);return d;},
 async action(fn){$('error').textContent='';try{await fn();}catch(e){$('error').textContent=e.message||String(e);}},
 thumb(path){return '/api/mv-stitch/thumb?'+new URLSearchParams({path});},
 save(){localStorage.setItem('mvStitch',JSON.stringify({order:this.order,title:$('title').value}));},
 renderSources(){const q=$('q').value.trim().toLowerCase(),k=$('kind').value,root=$('sources');root.replaceChildren();
  const list=this.sources.filter(s=>(!q||(s.title+' '+s.path).toLowerCase().includes(q))&&(!k||(k==='master'&&/\/master[^/]*\.mp4$/.test(s.path))||(k==='lyrics'&&/-with-lyrics/.test(s.path))||(k==='long'&&s.path.startsWith('长篇串联/'))));
  for(const s of list.slice(0,300)){const b=document.createElement('button');b.type='button';b.className='src'+(this.order.some(o=>o.path===s.path)?' added':'');b.title=s.path;
   const i=document.createElement('img');i.loading='lazy';i.src=this.thumb(s.path);const t=document.createElement('div');t.className='t';t.textContent=s.title;
   const m=document.createElement('small');m.textContent=`${fmt(s.duration)} · ${s.width}×${s.height}${s.audio?'':' · 无声'} · ${new Date(s.modified*1000).toLocaleDateString()}`;
   const p=document.createElement('small');p.textContent=s.path;b.append(i,t,m,p);b.onclick=()=>{this.order.push({path:s.path,title:s.title,duration:s.duration});this.save();this.renderOrder();this.renderSources();};root.append(b);}
  if(!list.length)root.textContent='没有匹配的 MV。';},
 renderOrder(){const root=$('order');root.replaceChildren();
  this.order.forEach((o,k)=>{const d=document.createElement('div');d.className='it';const n=document.createElement('span');n.className='n';n.textContent=k+1;
   const i=document.createElement('img');i.src=this.thumb(o.path);i.title=o.path;const t=document.createElement('input');t.value=o.title;t.oninput=()=>{o.title=t.value;this.save();};
   const du=document.createElement('small');du.textContent=fmt(o.duration);
   const mk=(txt,fn,dis)=>{const b=document.createElement('button');b.type='button';b.textContent=txt;b.disabled=!!dis;b.onclick=()=>{fn();this.save();this.renderOrder();this.renderSources();};return b;};
   d.append(n,i,t,du,mk('↑',()=>{[this.order[k-1],this.order[k]]=[this.order[k],this.order[k-1]];},k===0),mk('↓',()=>{[this.order[k+1],this.order[k]]=[this.order[k],this.order[k+1]];},k===this.order.length-1),mk('✕',()=>this.order.splice(k,1)));root.append(d);});
  if(!this.order.length)root.textContent='在上面点选 MV 加入（可重复加入同一首）。';
  const t=Number($('tsec').value)||0,total=this.order.reduce((a,o)=>a+o.duration,0)-($('transition').value==='none'?0:t*Math.max(0,this.order.length-1));
  $('count').textContent=this.order.length;$('total').textContent=fmt(Math.max(0,total));},
 show(j){this.job=j;const live=['queued','running'].includes(j.state);$('status').textContent=`${j.title} · ${j.count||''} 段 · ${j.state} · ${j.message||''}`;
  $('progress').hidden=!live;$('progress').value=j.progress||0;$('cancel').hidden=!live;$('start').disabled=live;$('error').textContent=j.error||'';
  const done=j.state==='complete';$('result').hidden=!done;$('chapters').hidden=!done;
  if(done){const url='/api/mv-stitch/output?id='+j.id;if($('result').getAttribute('src')!==url)$('result').src=url;$('chapters').textContent=`时长 ${fmt(j.duration)}\n${j.output}\n\nYouTube 章节：\n${j.chapters}`;}},
 poll(){clearTimeout(this.timer);if(!this.job||!['queued','running'].includes(this.job.state))return;this.timer=setTimeout(()=>this.action(async()=>{const jobs=await this.history();const j=jobs.find(x=>x.id===this.job.id);if(j){this.show(j);this.poll();}}),2000);},
 async history(){const {jobs}=await this.api('jobs');const cur=$('history').value;$('history').replaceChildren(new Option('—',''),...jobs.map(j=>new Option(`${new Date(j.created*1000).toLocaleString()} · ${j.title} · ${j.count} 段 · ${j.state}`,j.id)));$('history').value=cur;return jobs;},
 async start(){if(this.order.length<2)throw Error('至少选择 2 个 MV。');
  const j=await this.api('start',{title:$('title').value.trim()||'长篇MV',items:this.order.map(o=>({path:o.path,title:o.title})),size:$('size').value,fps:Number($('fps').value),transition:$('transition').value,transition_seconds:Number($('tsec').value)});
  this.show({...j,count:j.clips.length});await this.history();$('history').value=j.id;this.poll();},
 async init(){const st=await (await fetch('/api/state',{cache:'no-store'})).json();this.token=st.token;
  const saved=JSON.parse(localStorage.getItem('mvStitch')||'{}');this.order=saved.order||[];$('title').value=saved.title||'';
  $('q').oninput=$('kind').onchange=()=>this.renderSources();$('title').oninput=()=>this.save();for(const id of ['transition','tsec'])$(id).onchange=()=>this.renderOrder();
  $('start').onclick=()=>this.action(()=>this.start());$('cancel').onclick=()=>this.action(async()=>{this.show({...(await this.api('cancel',{id:this.job.id})),count:this.job.count});});
  $('refresh').onclick=()=>this.action(()=>this.history());$('history').onchange=()=>this.action(async()=>{const jobs=await this.history();const j=jobs.find(x=>x.id===$('history').value);if(j){this.show(j);this.poll();}});
  $('sources').textContent='读取已完成的 MV…';this.renderOrder();
  this.sources=(await this.api('sources')).sources;this.order=this.order.filter(o=>this.sources.some(s=>s.path===o.path));this.renderSources();this.renderOrder();
  const jobs=await this.history();const live=jobs.find(j=>['queued','running'].includes(j.state));if(live){$('history').value=live.id;this.show(live);this.poll();}}
};
MS.action(()=>MS.init());
