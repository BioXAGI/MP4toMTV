'use strict';
const $=id=>document.getElementById(id);
const NINE=['推近视线间隙','拉远交代环境','推向手部／情感物件','横穿画面拉向远处','横移跟拍','垂直移向象征细节','克制的亲密推近','对角线拉远','收尾缓慢拉远释放'];
const EFFECTS=[['nine','九镜运镜（按顺序循环）'],['auto','自动轮换'],['zoom_in','缓慢推近'],['zoom_out','缓慢拉远'],['pan_left','向左平移'],['pan_right','向右平移'],['pan_up','向上平移'],['pan_down','向下平移'],['none','静止']].concat(NINE.map((t,i)=>['nine_'+(i+1),`九镜 ${i+1} · ${t}`]));
const CLIP_DEFAULT='The performers move with controlled cinematic martial-arts action, grounded footwork and clear weight transfer, keeping their clothing and weapons visible. Stable camera, clear continuous movement.';
// Generic action templates: [id, label, people, recommended adapter, prompt]. Prompts avoid image-specific colours so they fit any picture.
const CLIP_TEMPLATES=[
 ['horse_spear','马上长枪对战（双人）','two','kungfu_4500','Two mounted warriors charge toward each other across the battlefield, each gripping a long spear with both hands. As the horses close in, the spear shafts clash and deflect in a sharp parry; both riders twist through the waist and shoulders, stay firmly in the saddle and wheel their horses for the next pass. The horses gallop with powerful strides, kicking up dust while capes stream behind. Both riders remain mounted for the whole shot. Both riders keep their heads up and their faces turned toward each other and toward the camera, with clearly visible, sharp facial features and steady, focused expressions. Locked-off medium-wide camera at eye level, no camera shake, no fast whip movements, clear continuous movement.'],
 ['horse_charge','马上冲锋（单骑）','single','kungfu_4500','A mounted warrior gallops forward across the battlefield, raising a long weapon and sweeping it in a wide controlled arc while the horse charges with powerful strides, dust kicking up behind. The rider stays firmly in the saddle with a steady grip and balanced posture for the whole shot. The rider keeps the head up and the face turned toward the camera, with clearly visible, sharp facial features and a steady, focused expression. Locked-off wide camera at eye level, no camera shake, no fast whip movements, clear continuous movement.'],
 ['ground_weapons','地面兵器对打（双人）','two','kungfu_4500','Two warriors fight on foot with their weapons, exchanging a fast sequence of strikes, blocks and parries; each attack is met with a clean deflection, with grounded footwork, circling steps and weight shifts between attack and defense. Weapons and armor stay visible throughout. Both warriors keep their heads up and their faces turned toward each other and toward the camera, with clearly visible, sharp facial features and steady, focused expressions. Locked-off medium-wide camera at eye level, no camera shake, no fast whip movements, clear continuous movement.'],
 ['ground_unarmed','徒手拳脚对打（双人）','two','kungfu_4500','Two fighters spar on foot with controlled punches, palm strikes, blocks and a low sweep kick, circling each other with grounded footwork and coordinated hip and shoulder rotation, finishing in balanced guard stances. Both fighters keep their heads up and their faces turned toward each other and toward the camera, with clearly visible, sharp facial features and steady, focused expressions. Locked-off medium-wide camera at eye level, no camera shake, no fast whip movements, clear continuous movement.'],
 ['standoff','对峙蓄势（双人，不出招）','two','wushu_v5','Two warriors face each other in a tense standoff, slowly shifting their stances and raising their weapons while capes and hair move in the wind, then each steps forward into a ready guard without striking. Both warriors keep their heads up and their faces turned toward each other and toward the camera, with clearly visible, sharp facial features and steady, focused expressions. Locked-off medium-wide camera at eye level, no camera shake, no fast whip movements, clear continuous movement.'],
 ['solo_form','单人拳术套路','single','wushu_v5','The performer executes a short controlled sequence of punches and a low kick, with grounded footwork, coordinated hip and shoulder rotation, weight transfer and a balanced finish. Keep the clothing and hairstyle visible in the starting image. The performer keeps the head up and the face turned toward the camera, with clearly visible, sharp facial features and a steady, focused expression. Locked-off medium camera at eye level, no camera shake, no fast whip movements, clear continuous movement.'],
 ['solo_weapon','单人兵器演练（剑／枪）','single','wushu_v5','The performer performs a flowing weapon routine: a rising slash, a turning sweep and a forward thrust, with grounded footwork, coordinated waist rotation and a balanced finishing pose holding the weapon steady. The performer keeps the head up and the face turned toward the camera, with clearly visible, sharp facial features and a steady, focused expression. Locked-off medium camera at eye level, no camera shake, no fast whip movements, clear continuous movement.'],
];
const LIVE_CLIP=['preparing','submitting','uncertain','queued','running','cancelling','recovering'];
const TRANSITIONS=[['fade','淡入淡出'],['dissolve','溶解'],['fadeblack','黑场过渡'],['smoothleft','平滑左移'],['smoothright','平滑右移'],['slideleft','滑入'],['wipeleft','擦除'],['circleopen','圆形展开'],['radial','径向'],['random','轮换多种'],['none','硬切（无转场）']];
const IMV={clipList:[],token:null,folders:[],song:null,items:[],job:null,busy:false,timer:null,key:'imageMvDraftV1',request:null,
 async api(path,body){const r=await fetch('/api/image-mv/'+path,{cache:'no-store',method:body?'POST':'GET',headers:body?{'Content-Type':'application/json','X-Action-Token':this.token}:{},body:body?JSON.stringify(body):undefined});const d=await r.json();if(!r.ok)throw Error(d.error||'Request failed');return d;},
 async action(fn){if(this.busy)return;this.busy=true;this.buttons();$('error').textContent='';try{await fn();}catch(e){$('error').textContent=e.message||String(e);}finally{this.busy=false;this.buttons();}},
 buttons(){const live=this.job&&['queued','running','cancelling'].includes(this.job.state);$('start').disabled=this.busy||!this.song?.ready||!this.used().length||live;$('preview').disabled=this.busy||!this.song?.ready||!this.used().length;$('cancel').disabled=!live;$('loadSong').disabled=this.busy;},
 fill(el,rows,blank){el.replaceChildren();if(blank!==undefined)el.append(new Option(blank,''));for(const [v,t] of rows)el.append(new Option(t,v));},
 used(){return this.items.filter(x=>x.on);},
 q(folder,name){return new URLSearchParams({folder,name});},
 payload(){return {folder:this.song.folder,audio:$('audio').value,srt:$('srt').value,images:this.used().map((x,i)=>{if(x.kind==='clip'&&!(x.clip&&x.clipState==='complete'))throw Error(`第 ${i+1} 张设为“武术动态”，但动态片段还没完成。请先生成（或选择已有片段），或改回静态运镜。`);return {name:x.name,effect:x.effect,weight:Number(x.weight)||1,clip:x.kind==='clip'?x.clip:null};}),size:$('size').value,fps:Number($('fps').value),fit:$('fit').value,transition:$('transition').value,transition_seconds:Number($('tsec').value),timing:$('timing').value,font_size:Number($('font').value),burn_captions:$('burn').checked,fade_edges:$('fade').checked,visualizer:$('visualizer').value,overlays:this.overlays(),upscale_clips:$('upscaleClips').checked};},
 overlays(){return [...document.querySelectorAll('.overlay')].filter(x=>x.checked).map(x=>x.value);},
 persist(){if(!this.song)return;const d={folder:this.song.folder,audio:$('audio').value,srt:$('srt').value,items:this.items,lastCs:this.lastCs||null,settings:Object.fromEntries(['size','fps','fit','transition','tsec','timing','font','visualizer'].map(k=>[k,$(k).value]).concat([['burn',$('burn').checked],['fade',$('fade').checked],['overlays',this.overlays()],['upscaleClips',$('upscaleClips').checked]]))};localStorage.setItem(this.key,JSON.stringify(d));this.request=null;},
 renderFolders(){const only=$('readyOnly').checked,cur=$('folder').value;this.fill($('folder'),this.folders.filter(f=>!only||f.ready).map(f=>[f.folder,(f.ready?'✓ ':'· ')+f.folder+`（图 ${f.images} · 音 ${f.audio} · SRT ${f.srt}）`]),'选择歌曲文件夹');$('folder').value=cur;},
 async loadFolders(){this.folders=(await this.api('folders')).folders;this.renderFolders();},
 async loadSong(restore){const folder=$('folder').value;if(!folder)throw Error('请先选择歌曲文件夹。');const s=await this.api('song?'+new URLSearchParams({folder}));this.song=s;
  this.fill($('audio'),s.audio.map(a=>[a,a]));$('audio').value=restore?.audio&&s.audio.includes(restore.audio)?restore.audio:s.default_audio;
  this.fill($('srt'),s.srt.map(a=>[a,a]));if(restore?.srt&&s.srt.includes(restore.srt))$('srt').value=restore.srt;
  $('songState').className=s.ready?'ok':'warn';$('songState').textContent=s.ready?`可以制作：${s.images.length} 张图片 · ${s.audio.length} 个音频 · ${s.srt.length} 个 SRT（SRT 按修改时间从新到旧排列）`:'缺少：'+s.missing.join('、')+'。请先准备好再回来。';
  const names=new Set(s.images.map(x=>x.name));let items=restore?.items?.filter(x=>names.has(x.name))||[];const seen=new Set(items.map(x=>x.name));
  for(const im of s.images)if(!seen.has(im.name))items.push({name:im.name,on:true,effect:'auto',weight:1});this.items=items;this.previewAudio();this.renderGrid();$('timeline').replaceChildren();$('plan').textContent='';},
 previewAudio(){if(this.song&&$('audio').value)$('songPreview').src='/api/image-mv/media?'+this.q(this.song.folder,$('audio').value);},
 renderGrid(){const g=$('grid');g.replaceChildren();let n=0;
  this.items.forEach((it,i)=>{const c=document.createElement('div');c.className='card'+(it.on?'':' off');c.draggable=true;c.dataset.i=i;
   const num=document.createElement('span');num.className='num';num.textContent=it.on?++n:'—';
   const img=document.createElement('img');img.loading='lazy';img.alt=it.name;img.src='/api/image-mv/thumb?'+this.q(this.song.folder,it.name);
   const name=document.createElement('div');name.className='name';name.title=it.name;name.textContent=it.name;
   const on=document.createElement('label');const cb=document.createElement('input');cb.type='checkbox';cb.checked=it.on;cb.onchange=()=>{it.on=cb.checked;this.changed();};on.append(cb,' 使用');
   const ef=document.createElement('select');this.fill(ef,EFFECTS);ef.value=it.effect;ef.setAttribute('aria-label','特效 '+it.name);ef.onchange=()=>{it.effect=ef.value;this.persist();};
   const wl=document.createElement('label');wl.textContent='时长权重';const w=document.createElement('input');w.type='number';w.min=.25;w.max=8;w.step=.25;w.value=it.weight;w.onchange=()=>{it.weight=Math.min(8,Math.max(.25,Number(w.value)||1));w.value=it.weight;this.persist();};wl.append(w);
   const mv=document.createElement('div');mv.className='mv';for(const [t,d] of [['◀',-1],['▶',1]]){const b=document.createElement('button');b.type='button';b.textContent=t;b.title=d<0?'前移':'后移';b.onclick=()=>this.move(i,i+d);mv.append(b);}
   c.ondragstart=e=>{e.dataTransfer.setData('text/plain',String(i));};c.ondragover=e=>{e.preventDefault();c.classList.add('drag');};c.ondragleave=()=>c.classList.remove('drag');
   c.ondrop=e=>{e.preventDefault();c.classList.remove('drag');this.move(Number(e.dataTransfer.getData('text/plain')),i);};
   const kind=document.createElement('select');this.fill(kind,[['camera','静态图片＋运镜'],['clip','武术动态（AI 生成，约 5 秒）']]);kind.value=it.kind||'camera';kind.setAttribute('aria-label','画面类型 '+it.name);kind.onchange=()=>{it.kind=kind.value;if(it.kind==='clip')it.cs=it.cs||IMV.defaultCs();this.changed();};
   c.append(num,img,name,on,kind,ef,wl,mv);if(it.kind==='clip')c.append(this.clipBox(it));g.append(c);});
  $('imgCount').textContent=`已选 ${n} / ${this.items.length} 张，按上面编号顺序出现在 MV 中。`;this.buttons();},
 clipBox(it){const box=document.createElement('div');box.className='clipbox';const cs=it.cs;
  const tpl=document.createElement('select');this.fill(tpl,CLIP_TEMPLATES.map(t=>[t[0],t[1]]).concat([['custom','自定义（手动编辑提示词）']]));tpl.value=cs.template||'custom';tpl.title='动作模板';
  tpl.onchange=()=>{const t=CLIP_TEMPLATES.find(x=>x[0]===tpl.value);cs.template=tpl.value;if(t){cs.people=t[2];cs.preset=t[3];cs.prompt=t[4];}this.lastCs={...cs};this.detach(it);};
  const ta=document.createElement('textarea');ta.value=cs.prompt;ta.setAttribute('aria-label','动作提示词 '+it.name);ta.onchange=()=>{cs.prompt=ta.value;const t=CLIP_TEMPLATES.find(x=>x[0]===cs.template);if(!t||t[4]!==ta.value)cs.template='custom';this.lastCs={...cs};this.detach(it);};
  const all=document.createElement('button');all.type='button';all.textContent='此设置用于所有动态镜头';all.onclick=()=>{this.lastCs={...cs};for(const x of this.items)if(x.kind==='clip'&&x!==it&&JSON.stringify(x.cs)!==JSON.stringify(cs)){x.cs={...cs};if(x.clip&&!LIVE_CLIP.includes(x.clipState)){x.clip=null;x.clipState=null;}}this.changed();};
  const sel=(rows,key,label)=>{const e=document.createElement('select');this.fill(e,rows);e.value=cs[key];e.title=label;e.onchange=()=>{cs[key]=e.value;this.lastCs={...cs};this.detach(it);};return e;};
  const st=document.createElement('div');st.className='clipstate';st.textContent=this.clipText(it);
  const gen=document.createElement('button');gen.type='button';gen.textContent=it.clip&&it.clipState==='complete'?'重新生成需改提示词':'生成此动态镜头';gen.disabled=!!(it.clip&&(it.clipState==='complete'||LIVE_CLIP.includes(it.clipState)));gen.onclick=()=>this.action(()=>this.generate(it));
  const pick=document.createElement('select');this.fill(pick,this.clipList.map(c=>[c.id,new Date(c.created*1000).toLocaleString()+' · '+c.size+' · '+(c.prompt||'').slice(0,40)]),'或使用已有片段…');pick.onchange=()=>{if(pick.value){it.clip=pick.value;it.clipState='complete';this.changed();}};
  box.append(tpl,ta,sel([['wushu_v5','Wushu v5'],['kungfu_4500','KungFu 4500']],'preset','适配器'),sel([['single','单人'],['two','双人']],'people','人数'),sel([['1280x736','1280×736（默认，脸部更清晰）'],['1024x576','1024×576（更快）'],['512x288','512×288 测试']],'resolution','生成尺寸'),gen,all,st,pick);
  if(it.clip&&it.clipState==='complete'){const v=document.createElement('video');v.src='/result/'+it.clip+'/video';v.controls=true;v.muted=true;v.preload='metadata';box.append(v);}
  return box;},
 clipText(it){if(!it.clip)return '尚未生成。生成在 ComfyUI GPU 上运行（1280×736 约 19 分钟/镜，1024×576 约 9 分钟），一次一个。';const s=it.clipState||'…';return s==='complete'?(this.tooSmall(it)?`当前片段为 ${this.clipSize(it)}，低于所选 ${it.cs.resolution}；点“一键逐个生成”会按新尺寸重新生成`:(it.clipReused?'复用已有片段 ✓（未重新生成）':'片段已完成 ✓')+(this.clipSize(it)?' · '+this.clipSize(it):'')+' · 该图在 MV 中占 5.17 秒'+this.upText(it)):s==='failed'?'生成失败：'+(it.clipError||'')+'（可修改后重试）':'生成中：'+(it.clipMsg||s);},
 detach(it){if(it.clip&&!LIVE_CLIP.includes(it.clipState)){it.clip=null;it.clipState=null;}this.changed();},
 async generate(it){const j=await this.api('clip',{folder:this.song.folder,name:it.name,...it.cs});it.clip=j.id;it.clipReused=!!j.reused;this.track(it,j);this.changed();await this.waitClip(it);},
 track(it,j){it.clipState=j.state;it.clipMsg=j.message;it.clipError=j.error;},
 async waitClip(it){while(it.clip&&LIVE_CLIP.includes(it.clipState)){await new Promise(r=>setTimeout(r,3000));const j=await this.api('clip?'+new URLSearchParams({id:it.clip}));this.track(it,j);this.persist();this.refreshClipText();}if(it.clipState==='complete')await this.loadClips();this.renderGrid();},
 refreshClipText(){document.querySelectorAll('#grid .card').forEach(c=>{const it=this.items[Number(c.dataset.i)];const st=c.querySelector('.clipstate');if(it&&st)st.textContent=this.clipText(it);});},
 area(sz){const m=/^(\d+)x(\d+)$/.exec(sz||'');return m?m[1]*m[2]:0;},
 clipSize(it){return (this.clipList.find(c=>c.id===it.clip)||{}).size;},
 upscaledSize(it){return (this.clipList.find(c=>c.id===it.clip)||{}).upscaled||null;},
 upText(it){if(!$('upscaleClips').checked||!it.clip||it.clipState!=='complete')return '';const u=this.upscaledSize(it);return u?` · 已修复放大 ${u} ✓`:it.upState==='running'?' · SeedVR2 修复放大中…':it.upState==='failed'?' · 修复放大失败：'+(it.upError||'')+'（再点一键生成重试）':' · 待修复放大（点一键逐个生成）';},
 tooSmall(it){const have=this.clipSize(it);return !!(it.cs&&have&&this.area(have)<this.area(it.cs.resolution));},
 defaultCs(){const cs={...(this.lastCs||{template:'horse_spear',preset:'kungfu_4500',people:'two'})};const t=CLIP_TEMPLATES.find(x=>x[0]===cs.template);if(t)cs.prompt=t[4];else cs.prompt=cs.prompt||CLIP_TEMPLATES[0][4];cs.resolution='1280x736';return cs;},
 async generateAll(){if(!this.song)throw Error('请先读取歌曲文件夹。');let marked=this.used().filter(x=>x.kind==='clip');
  if(!marked.length){const cs=this.defaultCs(),t=CLIP_TEMPLATES.find(x=>x[0]===cs.template);if(!confirm(`把全部 ${this.used().length} 张已选图片设为“武术动态”（模板：${t?t[1]:'自定义'}），并逐个自动生成？\n每个约 19 分钟（1280×736），全部完成需要较长时间；可随时停止。`))return;for(const x of this.used()){x.kind='clip';x.cs={...cs};}marked=this.used();this.changed();}
  const up=$('upscaleClips').checked;const todo=marked.filter(x=>!(x.clip&&x.clipState==='complete'&&!this.tooSmall(x))||(up&&!this.upscaledSize(x)));for(const x of todo)if(this.tooSmall(x)){x.clip=null;x.clipState=null;}if(!todo.length){$('clipAllStatus').textContent='所有动态镜头都已完成 ✓';return;}
  const b=(await this.api('clip-batch',{folder:this.song.folder,upscale:up,items:todo.map(x=>({name:x.name,...x.cs,clip:x.clip&&x.clipState==='complete'?x.clip:null}))}));localStorage.setItem('imageMvClipBatch',b.id);this.applyBatch(b);this.pollBatch();},
 async upscaleAll(){if(!this.song)throw Error('请先读取歌曲文件夹。');const ready=this.used().filter(x=>x.kind==='clip'&&x.clip&&x.clipState==='complete');
  if(!ready.length)throw Error('没有可修复的片段：先把图片设为“武术动态”并生成或选择片段。');const todo=ready.filter(x=>!this.upscaledSize(x));
  if(!todo.length){$('clipAllStatus').textContent=`全部 ${ready.length} 个片段都已修复放大 ✓`;return;}
  if(!confirm(`用 SeedVR2 修复放大 ${todo.length} 个片段（每个约 10–15 分钟），不会重新生成片段。继续？`))return;
  $('upscaleClips').checked=true;this.persist();const b=await this.api('clip-batch',{folder:this.song.folder,upscale_only:true,items:todo.map(x=>({name:x.name,clip:x.clip}))});localStorage.setItem('imageMvClipBatch',b.id);this.applyBatch(b);this.pollBatch();},
 applyBatch(b){if(!b)return;this.batch=b;if(this.song&&b.folder===this.song.folder)for(const r of b.items){const it=this.items.find(x=>x.name===r.name&&x.kind==='clip');if(it&&r.job){it.clip=r.job;it.clipState=r.state;it.clipError=r.error;it.clipReused=!!r.reused;it.upState=r.upscale||null;it.upError=r.upscale_error||null;}}
  const done=b.items.filter(x=>x.state==='complete').length,live=['running','stopping'].includes(b.state);$('clipAllStatus').textContent=`${live?'⏳ ':''}${done}/${b.items.length} 完成 · ${b.message||b.state}`;$('clipStop').hidden=b.state!=='running';$('clipAll').disabled=live;$('upscaleAll').disabled=live;this.persist();this.refreshClipText();},
 async pollBatch(){clearTimeout(this.batchTimer);try{let id=localStorage.getItem('imageMvClipBatch');const latest=(await this.api('clip-batch')).batch;
  // Follow the newest server batch for this song too (e.g. one started from another page or tool).
  if(latest&&this.song&&latest.folder===this.song.folder&&latest.id!==id&&(!id||latest.created>(this.batch?.created||0))){id=latest.id;localStorage.setItem('imageMvClipBatch',id);}
  if(!id)return;const b=(await this.api('clip-batch?'+new URLSearchParams({id}))).batch;const before=JSON.stringify((this.batch?.items||[]).map(x=>x.state+(x.upscale||'')));this.applyBatch(b);if(JSON.stringify(b.items.map(x=>x.state+(x.upscale||'')))!==before){await this.loadClips();this.renderGrid();}if(['running','stopping'].includes(b.state))this.batchTimer=setTimeout(()=>this.pollBatch(),4000);}catch(e){$('clipAllStatus').textContent=e.message;}},
 async loadClips(){try{this.clipList=(await this.api('clips')).clips;}catch{this.clipList=[];}},
 async resumeClips(){for(const it of this.items.filter(x=>x.kind==='clip'&&x.clip)){try{this.track(it,await this.api('clip?'+new URLSearchParams({id:it.clip})));}catch{it.clip=null;it.clipState=null;}}this.renderGrid();for(const it of this.items.filter(x=>x.clip&&LIVE_CLIP.includes(x.clipState)))this.waitClip(it);},
 move(from,to){if(to<0||to>=this.items.length||from===to)return;const [x]=this.items.splice(from,1);this.items.splice(to,0,x);this.changed();},
 changed(){this.persist();this.renderGrid();$('timeline').replaceChildren();$('plan').textContent='';},
 async preview(){const p=await this.api('preview',this.payload());const tl=$('timeline');tl.replaceChildren();
  for(const s of p.segments){const d=document.createElement('div');d.style.flex=String(s.end-s.start);d.style.backgroundImage=`url("/api/image-mv/thumb?${this.q(this.song.folder,s.name)}")`;d.title=`${s.name} ${s.start.toFixed(2)}–${s.end.toFixed(2)}s`;tl.append(d);}
  const eff=Object.fromEntries(EFFECTS),tr=Object.fromEntries(TRANSITIONS);
  $('plan').textContent=`歌曲 ${p.duration.toFixed(2)} 秒 · ${p.cues} 句歌词 · ${p.width}×${p.height} · 特效：${$('visualizer').selectedOptions[0].textContent}${this.overlays().length?' ＋ '+this.overlays().map(x=>({sparkles:'星光粒子',vignette:'暗角',grain:'胶片颗粒'})[x]).join('、'):''}\n`+p.segments.map((s,i)=>`${String(i+1).padStart(3)}. ${s.start.toFixed(2).padStart(7)}–${s.end.toFixed(2).padEnd(7)} ${s.effect==='clip'?'武术动态片段':(eff[s.effect]||s.effect)}  ${s.name}`+(p.transitions[i]?`  → ${tr[p.transitions[i]]||p.transitions[i]}`:'')).join('\n');},
 rid(){return [...crypto.getRandomValues(new Uint8Array(16))].map(b=>b.toString(16).padStart(2,'0')).join('');},
 async start(){if(!this.request)this.request=this.rid();const j=await this.api('start',{...this.payload(),request_id:this.request});this.show(j);await this.history();this.poll();},
 show(j){this.job=j;if(['complete','failed','cancelled','interrupted'].includes(j.state))this.request=null;$('history').value=j.id;const pr=j.progress||{done:0,total:1};$('bar').hidden=false;$('bar').max=pr.total||1;$('bar').value=pr.done||0;
  $('status').textContent=`${j.spec?.folder||j.folder||''} · ${j.state} · ${j.message||''}`;$('error').textContent=j.error||'';
  const done=j.state==='complete';$('result').hidden=!done;$('download').hidden=!done;$('outPath').textContent=done?'文件：'+j.output:'';
  if(done){const url='/api/image-mv/output?'+new URLSearchParams({id:j.id});if(!$('result').src.endsWith(url)){$('result').src=url;}$('download').href=url;$('download').download=(j.spec?.folder||'image-mv').split('/').pop()+'-MV.mp4';}
  this.buttons();},
 poll(){clearTimeout(this.timer);if(!this.job||!['queued','running','cancelling'].includes(this.job.state))return;this.timer=setTimeout(async()=>{try{this.show(await this.api('job?'+new URLSearchParams({id:this.job.id})));if(this.job.state==='complete')this.history();}catch(e){$('error').textContent=e.message;}this.poll();},1500);},
 async history(){const jobs=(await this.api('jobs')).jobs;const cur=$('history').value;this.fill($('history'),jobs.map(j=>[j.id,`${new Date(j.created*1000).toLocaleString()} · ${j.folder} · ${j.size} · ${j.state}`]),'—');$('history').value=cur;return jobs;},
 async init(){this.fill($('bulkEffect'),EFFECTS);this.fill($('transition'),TRANSITIONS);
  this.token=(await (await fetch('/api/state',{cache:'no-store'})).json()).token;await this.loadFolders();
  const saved=JSON.parse(localStorage.getItem(this.key)||'null');this.lastCs=saved?.lastCs||null;
  if(saved){for(const [k,v] of Object.entries(saved.settings||{})){if(k==='burn'||k==='fade')$(k).checked=v;else if(k==='upscaleClips')$(k).checked=v;else if(k==='overlays')document.querySelectorAll('.overlay').forEach(x=>x.checked=v.includes(x.value));else if($(k))$(k).value=v;}
   if(!this.folders.some(f=>f.folder===saved.folder&&f.ready))$('readyOnly').checked=false,this.renderFolders();$('folder').value=saved.folder;if($('folder').value)await this.loadSong(saved).catch(()=>{});}
  await this.loadClips();await this.resumeClips();await this.pollBatch();
  const jobs=await this.history();const live=jobs.find(j=>['queued','running','cancelling'].includes(j.state))||jobs[0];if(live){this.show(await this.api('job?'+new URLSearchParams({id:live.id})));this.poll();}this.buttons();}
};
$('readyOnly').onchange=()=>IMV.renderFolders();
$('loadSong').onclick=()=>IMV.action(()=>IMV.loadSong(null).then(()=>IMV.persist()));
$('folder').onchange=()=>{if($('folder').value)IMV.action(()=>IMV.loadSong(null).then(()=>IMV.persist()));};
$('audio').onchange=()=>{IMV.previewAudio();IMV.persist();};
for(const el of document.querySelectorAll('.overlay'))el.onchange=()=>IMV.persist();
for(const id of ['srt','size','fps','fit','transition','tsec','timing','font','burn','fade','visualizer'])$(id).onchange=()=>{IMV.persist();$('timeline').replaceChildren();$('plan').textContent='';};
$('all').onclick=()=>{IMV.items.forEach(x=>x.on=true);IMV.changed();};
$('none').onclick=()=>{IMV.items.forEach(x=>x.on=false);IMV.changed();};
$('byName').onclick=()=>{IMV.items.sort((a,b)=>a.name.localeCompare(b.name,'zh-CN',{numeric:true}));IMV.changed();};
$('reverse').onclick=()=>{IMV.items.reverse();IMV.changed();};
$('applyEffect').onclick=()=>{IMV.used().forEach(x=>x.effect=$('bulkEffect').value);IMV.changed();};
$('upscaleClips').onchange=()=>{IMV.persist();IMV.renderGrid();};
$('upscaleAll').onclick=()=>IMV.action(()=>IMV.upscaleAll());
$('clipAll').onclick=()=>IMV.action(()=>IMV.generateAll());
$('clipStop').onclick=()=>IMV.action(async()=>{IMV.applyBatch(await IMV.api('clip-batch-stop',{id:localStorage.getItem('imageMvClipBatch')}));IMV.pollBatch();});
$('applyNine').onclick=()=>{IMV.used().forEach(x=>x.effect='nine');IMV.changed();};
$('preview').onclick=()=>IMV.action(()=>IMV.preview());
$('start').onclick=()=>IMV.action(()=>IMV.start());
$('cancel').onclick=()=>IMV.action(async()=>{IMV.show(await IMV.api('cancel',{id:IMV.job.id}));IMV.poll();});
$('refresh').onclick=()=>IMV.action(()=>IMV.history());
$('history').onchange=()=>{if($('history').value)IMV.action(async()=>{IMV.show(await IMV.api('job?'+new URLSearchParams({id:$('history').value})));IMV.poll();});};
IMV.init().catch(e=>{$('error').textContent=e.message;});
