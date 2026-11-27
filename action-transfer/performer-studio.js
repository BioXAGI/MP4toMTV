'use strict';
const $=id=>document.getElementById(id);
const KEYNAME={magenta:'品红',blue:'蓝',green:'绿'};
const PS={token:'',opts:null,asset:null,timer:null,lastSeed:null,
 async api(path,body,raw){const r=await fetch(path,{cache:'no-store',method:body?'POST':'GET',headers:body?{...(raw?{}:{'Content-Type':'application/json'}),'X-Action-Token':this.token}:{},body:body?(raw?body:JSON.stringify(body)):undefined});const d=await r.json();if(!r.ok||d.error)throw Error(d.error||r.statusText);return d;},
 async action(fn){$('error').textContent='';try{await fn();}catch(e){$('error').textContent=e.message||String(e);}},
 lineFor(id){return this.opts.instruments.find(x=>x.id===id)?.line||'';},
 save(){localStorage.setItem('performerStudio',JSON.stringify({instrument:$('instrument').value,prompt:$('prompt').value,line:$('line').value,name:$('name').value,asset:this.asset}));},
 async upload(file){if(!file)return;if(!/\.(png|webp|jpe?g)$/i.test(file.name))throw Error('请选择 PNG / WebP / JPG 图片。');
  $('imageInfo').textContent='上传中…';const ext='.'+file.name.split('.').pop().toLowerCase();
  const m=await this.api('/api/upload?'+new URLSearchParams({kind:'image',ext,name:file.name}),file,true);this.asset=m;this.lastSeed=null;$('again').hidden=true;this.save();this.showImage();},
 showImage(){const m=this.asset;if(!m){$('preview').hidden=true;$('dropText').hidden=false;$('imageInfo').textContent='';return;}
  $('preview').src='/api/performer-studio/original?asset='+encodeURIComponent(m.id);$('preview').onerror=()=>{this.asset=null;this.save();this.showImage();};$('preview').hidden=false;$('dropText').hidden=true;$('imageInfo').textContent=`${m.name} · ${m.width}×${m.height}`;},
 seeds(n){return Array.from({length:n},()=>Math.floor(Math.random()*2147483647));},
 sizeLabel(s){return s==='512x288'?'草稿':'高清';},
 async start(fresh){if(!this.asset)throw Error('请先选择人物图片。');
  const prompt=[$('prompt').value.trim(),$('line').value.trim()].filter(Boolean).join('\n');
  const seeds=this.seeds(fresh?1:Number($('seeds').value)),size=$('quality').value;
  await this.api('/api/performer-studio/queue',{kind:'performer',seeds,payload:{asset:this.asset.id,instrument:$('instrument').value,name:$('name').value,prompt,size}});
  $('again').hidden=false;$('status').textContent=`已加入队列：${seeds.length} 个${this.sizeLabel(size)}（种子 ${seeds.join('、')}），按顺序生成。`;await this.loadQueue();},
 async redoFull(j){const s=j.queue||{};if(!j.source_asset)throw Error('找不到原人物图。');
  await this.api('/api/performer-studio/queue',{kind:'performer',seeds:[j.seed],payload:{asset:j.source_asset,instrument:j.instrument,name:j.name,prompt:j.prompt,size:'1280x736'}});
  $('status').textContent=`已加入队列：高清版（种子 ${j.seed}，提示词相同）。`;await this.loadQueue();},
 queueItems:[],qtimer:null,
 async loadQueue(){const {items}=await this.api('/api/performer-studio/queue');this.queueItems=items;const root=$('queue');root.replaceChildren();
  const live=s=>s==='queued'||(s==='submitted');
  for(const it of items.slice(0,24)){const row=document.createElement('div');row.className='qi';const sp=document.createElement('span');
   const what=it.kind==='scene'?`场景 ${it.name||''}`:`演奏者 ${it.label||''}`;const st=it.state==='queued'?'排队中':it.state==='failed'?'失败：'+(it.error||''):(it.job_state||'已提交')+(it.message?' · '+it.message:'');
   sp.textContent=`${new Date(it.created*1000).toLocaleTimeString()} · ${what} · ${this.sizeLabel(it.size)} · 种子 ${it.seed} · ${st}`;row.append(sp);
   if(it.state==='queued'){const b=document.createElement('button');b.type='button';b.textContent='取消';b.onclick=()=>this.action(async()=>{await this.api('/api/performer-studio/queue-cancel',{id:it.id});await this.loadQueue();});row.append(b);}
   root.append(row);}
  if(!items.length)root.textContent='队列为空。';if(SC.renderHarm)SC.renderHarm();
  const harmPending=items.some(i=>i.kind==='harmonize'&&i.state!=='failed'&&!i.saved);
  clearTimeout(this.qtimer);if(harmPending||items.some(i=>i.state==='queued'||(i.state==='submitted'&&['queued','running','preparing','submitting','recovering','uncertain','generating','keying'].includes(i.job_state))))this.qtimer=setTimeout(()=>this.action(async()=>{await this.loadQueue();await this.jobs();await SC.track();}),8000);},
 card(j){const c=document.createElement('div');c.className='job';const h=document.createElement('h3');h.textContent=j.name;c.append(h);
  const live=['generating','keying'].includes(j.state);
  if(j.state==='complete'){const v=document.createElement('video');v.className='checker';v.src='/api/performer-studio/file?'+new URLSearchParams({id:j.id,kind:'webm'});v.muted=true;v.loop=true;v.autoplay=true;v.playsInline=true;v.controls=true;c.append(v);}
  else{const im=document.createElement('img');im.src='/api/performer-studio/file?'+new URLSearchParams({id:j.id,kind:'first'});im.alt='首帧';c.append(im);}
  const q=j.qa&&j.qa.size_change!==undefined?j.qa:null;const qa=q?` · 大小变化 ${Math.round((q.size_change||0)*100)}% · 位移 ${Math.round((q.drift||0)*100)}%${q.leaves_frame?' · 有出画':''}`:'';
  const s=document.createElement('small');s.textContent=`${new Date(j.created*1000).toLocaleString()} · ${this.opts.instruments.find(x=>x.id===j.instrument)?.label||j.instrument} · ${this.sizeLabel(j.size||'1280x736')} · 底色 ${KEYNAME[j.key]||j.key} · 种子 ${j.seed}${qa}`;c.append(s);
  const st=document.createElement('p');const bad=j.state==='complete'&&q&&!q.ok;st.className=j.state==='complete'?(bad?'warn':'ok'):j.state==='failed'?'warn':'';
  st.textContent=j.state==='complete'?(bad?'已加入演奏者库，但镜头不稳（推拉、移动或人物出画），循环时会明显跳动，建议换种子重新生成。':'已加入演奏者库 · '+j.performer):j.state==='failed'?'失败：'+(j.error||''):(j.message||j.state);c.append(st);
  if(!live){const del=document.createElement('button');del.type='button';del.textContent=j.performer?'删除（同时移出演奏者库）':'删除';del.onclick=()=>this.action(async()=>{if(!confirm('删除这个结果？'))return;await this.api('/api/performer-studio/delete',{id:j.id});await this.jobs();});c.append(del);}
  if(j.state==='complete'&&j.size==='512x288'){const up=document.createElement('button');up.type='button';up.textContent='满意：用相同提示词出高清版';up.onclick=()=>this.action(()=>this.redoFull(j));c.append(up);}
  if(j.state==='complete'){const src=document.createElement('a');src.href='/api/performer-studio/file?'+new URLSearchParams({id:j.id,kind:'source'});src.textContent='原始生成视频（带底色）';src.target='_blank';c.append(src);}
  return c;},
 async jobs(){const {jobs}=await this.api('/api/performer-studio/jobs');const root=$('jobs');root.replaceChildren(...jobs.map(j=>this.card(j)));if(!jobs.length)root.textContent='还没有生成结果。';
  clearTimeout(this.timer);if(jobs.some(j=>['generating','keying'].includes(j.state)))this.timer=setTimeout(()=>this.action(()=>this.jobs()),5000);},
 async init(){const st=await (await fetch('/api/state',{cache:'no-store'})).json();this.token=st.token;this.opts=await this.api('/api/performer-studio/options');
  const sel=$('instrument');for(const x of this.opts.instruments){const o=document.createElement('option');o.value=x.id;o.textContent=x.label;sel.append(o);}
  const saved=JSON.parse(localStorage.getItem('performerStudio')||'{}');sel.value=saved.instrument||'erhu';$('prompt').value=saved.prompt||this.opts.base_prompt;$('line').value=saved.line??this.lineFor(sel.value);$('name').value=saved.name||'';this.asset=saved.asset||null;this.showImage();
  sel.onchange=()=>{$('line').value=this.lineFor(sel.value);this.save();};for(const id of ['prompt','line','name'])$(id).oninput=()=>this.save();
  $('file').onchange=()=>this.action(()=>this.upload($('file').files[0]));const d=$('drop');
  d.ondragover=e=>{e.preventDefault();d.classList.add('over');};d.ondragleave=()=>d.classList.remove('over');d.ondrop=e=>{e.preventDefault();d.classList.remove('over');this.action(()=>this.upload(e.dataTransfer.files[0]));};
  $('promptReset').onclick=()=>{$('prompt').value=this.opts.base_prompt;this.save();};
  $('start').onclick=()=>this.action(()=>this.start(false));$('again').onclick=()=>this.action(()=>this.start(true));$('refresh').onclick=()=>this.action(()=>this.jobs());
  await this.jobs();await this.loadQueue();}
};
// ---- step 4: figure placed in a scene, then the whole frame animated by the local model (via the Image MV clip API) ----
const BUSY=['queued','running','preparing','submitting','recovering','uncertain'];
const SC={folder:'',bg:null,place:{x:0.3,y:0.56},figAspect:0.75,composite:null,timer:null,
 state(){return JSON.parse(localStorage.getItem('performerScenes')||'{}');},
 async run(fn,btn,busy){$('scError').textContent='';const old=btn?.textContent;if(btn){btn.disabled=true;if(busy)btn.textContent=busy;}
  try{await fn();}catch(e){$('scError').textContent=e.message||String(e);$('scError').scrollIntoView({block:'nearest'});}finally{if(btn){btn.disabled=false;btn.textContent=old;}}},
 store(patch){const s={...this.state(),...patch};localStorage.setItem('performerScenes',JSON.stringify(s));return s;},
 defaultPrompt(){const line=$('line').value.trim()||PS.lineFor($('instrument').value);return PS.opts.scene_performer+(line?'\n'+line:'');},
 sceneKey(){return this.folder+'/'+this.bg;},
 async loadScene(){if(!this.bg){$('scScene').value='';return;}const key=this.sceneKey(),saved=(this.state().scenes||{})[key];
  if(saved){$('scScene').value=saved;$('scSceneSrc').textContent='已记住的这张背景的场景描述。';return;}
  // No saved text: reuse the prompt of an earlier background-only clip of this very image, else the layered template.
  let prev=null;try{this.clipCache=this.clipCache||{};if(!this.clipCache[this.folder])this.clipCache[this.folder]=(await PS.api('/api/chinese-music/image-clips?folder='+encodeURIComponent(this.folder))).clips;
   prev=(this.clipCache[this.folder][this.bg]||[]).find(c=>c.prompt&&c.prompt.length>=20);}catch(e){}
  if(this.sceneKey()!==key)return;$('scScene').value=prev?prev.prompt:PS.opts.scene_motion;
  $('scSceneSrc').textContent=prev?`已自动填入这张背景之前生成纯背景视频时的提示词（${new Date(prev.created*1000).toLocaleString()}）。`:'通用分层模板：建议按这张背景改写前景／中景／远景的具体内容。';},
 saveScene(){if(!this.bg)return;const s=this.state();this.store({scenes:{...(s.scenes||{}),[this.sceneKey()]:$('scScene').value}});$('scSceneSrc').textContent='已记住的这张背景的场景描述。';},
 async loadFolders(){const {folders}=await PS.api('/api/chinese-music/folders');const sel=$('scFolder');sel.replaceChildren();
  for(const f of folders.filter(f=>f.images)){const o=document.createElement('option');o.value=f.folder;o.textContent=`${f.folder} · ${f.images} 图`;sel.append(o);}
  const s=this.state();if(s.folder&&[...sel.options].some(o=>o.value===s.folder))sel.value=s.folder;await this.loadImages(s.bg);},
 async loadImages(keep){this.folder=$('scFolder').value;const b=await PS.api('/api/chinese-music/backgrounds?folder='+encodeURIComponent(this.folder));
  const imgs=b.images.filter(x=>x.kind==='image'&&!x.name.startsWith('合成-'));if(!imgs.some(x=>x.name===keep))keep=imgs[0]?.name||null;
  const root=$('scImages');root.replaceChildren();
  for(const im of imgs){const bt=document.createElement('button');bt.type='button';bt.title=im.name;bt.setAttribute('aria-pressed',String(im.name===keep));
   const i=document.createElement('img');i.loading='lazy';i.src='/api/chinese-music/thumb?'+new URLSearchParams({folder:this.folder,name:im.name});bt.append(i);
   bt.onclick=()=>{this.pick(im.name);[...root.children].forEach(x=>x.setAttribute('aria-pressed',String(x===bt)));};root.append(bt);}
  if(!imgs.length)root.textContent='这个文件夹根目录没有背景图片。';this.pick(keep);},
 async harmonize(){if(!this.composite)await this.compose();const prompt=$('scHarmPrompt').value.trim();if(prompt.length<10)throw Error('融合重绘提示词太短。');
  const seeds=PS.seeds(Number($('scSeeds').value)),c=this.composite;
  await PS.api('/api/performer-studio/queue',{kind:'harmonize',seeds,payload:{folder:c.folder,name:c.name,prompt}});
  $('scStatus').textContent=`已加入队列：融合重绘 ${seeds.length} 张（本地 Qwen）。完成后在下面挑一张，再点“② 加入队列生成和谐动画”。`;await PS.loadQueue();},
 renderHarm(){const root=$('scHarmGrid');root.replaceChildren();if(!this.composite)return;const c=this.composite;
  const items=PS.queueItems.filter(i=>i.kind==='harmonize'&&i.folder===c.folder&&i.name===c.name);if(!items.length)return;
  const card=(name,label,img)=>{const d=document.createElement('div');d.className='harm';const sel=(this.useName||c.name)===name;d.setAttribute('aria-pressed',String(sel));
   if(img){const i=document.createElement('img');const a=document.createElement('a');a.href='/api/performer-studio/image?'+new URLSearchParams({folder:c.folder,name});a.target='_blank';a.title='打开原图';i.src=a.href;a.append(i);d.append(a);}
   const l=document.createElement('label');const r=document.createElement('input');r.type='radio';r.name='scUse';r.checked=sel;r.disabled=!img;
   r.onchange=()=>{this.useName=name===c.name?null:name;this.renderHarm();$('scStatus').textContent='“②” 将使用：'+name;};l.append(r,document.createTextNode(' '+label));d.append(l);root.append(d);};
  card(c.name,'用原合成图生成动画',true);
  for(const it of items){const st=it.saved?'':(it.state==='queued'?'排队中':it.state==='failed'?'失败：'+(it.error||''):`${it.job_state||'生成中'} ${it.message||''}`);
   card(it.saved||('pending-'+it.id),it.saved?`用融合重绘（种子 ${it.seed}）生成动画`:`融合重绘（种子 ${it.seed}）· ${st}`,!!it.saved);}},
 async uploadBg(file){if(!file)return;if(!/\.(png|webp|jpe?g)$/i.test(file.name))throw Error('请选择 PNG / WebP / JPG 背景图片。');
  if(!this.folder)throw Error('请先选择保存背景图的文件夹。');$('scStatus').textContent='上传背景图中…';
  const m=await PS.api('/api/upload?'+new URLSearchParams({kind:'image',ext:'.'+file.name.split('.').pop().toLowerCase(),name:file.name}),file,true);
  const r=await PS.api('/api/performer-studio/add-background',{asset:m.id,folder:this.folder});await this.loadImages(r.name);
  $('scStatus').textContent=`背景图已保存到 ${r.folder}/${r.name}，并已选中。`;},
 pick(name){this.bg=name;PS.action(()=>this.loadScene());this.store({folder:this.folder,bg:name});$('scBg').src=name?'/api/chinese-music/thumb?'+new URLSearchParams({folder:this.folder,name}):'';this.composite=null;$('scGen').disabled=false;},
 async loadFigure(){$('scNoFig').hidden=!!PS.asset;if(!PS.asset){$('scFig').removeAttribute('src');return;}
  // Crop to the figure's opaque pixels (as the server does) so the stage shows the true size and position.
  const im=new Image();im.src='/api/performer-studio/original?asset='+encodeURIComponent(PS.asset.id);await im.decode();
  const c=document.createElement('canvas');c.width=im.naturalWidth;c.height=im.naturalHeight;const x=c.getContext('2d');x.drawImage(im,0,0);
  const d=x.getImageData(0,0,c.width,c.height).data;let x0=c.width,y0=c.height,x1=-1,y1=-1;
  for(let y=0;y<c.height;y+=2)for(let i=0;i<c.width;i+=2)if(d[(y*c.width+i)*4+3]>8){if(i<x0)x0=i;if(i>x1)x1=i;if(y<y0)y0=y;if(y>y1)y1=y;}
  if(x1<0)return;const o=document.createElement('canvas');o.width=x1-x0+2;o.height=y1-y0+2;o.getContext('2d').drawImage(c,x0,y0,o.width,o.height,0,0,o.width,o.height);
  this.figAspect=o.width/o.height;$('scFig').onload=()=>this.draw();$('scFig').src=o.toDataURL();this.draw();},
 draw(){const s=$('scStage'),W=s.clientWidth,H=s.clientHeight;if(!W)return;const fh=H*$('scHeight').value/100,fw=fh*this.figAspect;
  Object.assign($('scFig').style,{width:fw+'px',height:fh+'px',left:(this.place.x*W-fw/2)+'px',top:(this.place.y*H-fh/2)+'px',transform:$('scFlip').checked?'scaleX(-1)':''});
  $('scHLabel').textContent=$('scHeight').value+'%';$('scHarmLabel').textContent=$('scHarm').value+'%';},
 move(x,y){const c=v=>Math.min(1.5,Math.max(-0.5,v));this.place={x:c(x),y:c(y)};this.composite=null;$('scGen').disabled=false;this.store({place:this.place});this.draw();},
 async compose(){if(!PS.asset)throw Error('请先在第 1 步选择人物图片。');if(!this.bg)throw Error('请选择背景图片。');
  const r=await PS.api('/api/performer-studio/compose',{asset:PS.asset.id,folder:this.folder,name:this.bg,x:+this.place.x.toFixed(4),y:+this.place.y.toFixed(4),
   height:Number($('scHeight').value)/100,flip:$('scFlip').checked,harmonize:Number($('scHarm').value)/100,shadow:$('scShadow').checked});
  this.composite=r;this.useName=null;$('scGen').disabled=false;this.renderHarm();$('scStatus').textContent=`已保存合成图：${r.folder}/${r.name}（${r.width}×${r.height}）。检查后点“② 生成和谐动画”。`;
  this.addResult({folder:r.folder,name:r.name,created:Date.now()/1000});},
 async generate(){
  // Without a performer part the model follows the scene text instead of the first frame and can remove her mid-clip.
  if($('scPrompt').value.trim().length<10)throw Error('“② 人物”提示词不能为空：只写场景时，模型可能在片段中途把人物去掉、恢复空场景。请填写人物部分（或点“恢复默认提示词”）。');
  if(!this.composite)await this.compose();   // current placement not saved yet: save it first
  const prompt=[PS.opts.scene_presence,$('scScene').value.trim(),$('scPrompt').value.trim()].filter(Boolean).join('\n');if(prompt.length<20)throw Error('提示词至少 20 个字符。');
  const seeds=PS.seeds(Number($('scSeeds').value)),size=$('scQuality').value,c={folder:this.composite.folder,name:this.useName||this.composite.name};
  const q=await PS.api('/api/performer-studio/queue',{kind:'scene',seeds,payload:{folder:c.folder,name:c.name,prompt,preset:'none',people:'single',resolution:size,label:c.name}});
  for(const seed of seeds)this.addResult({folder:c.folder,name:c.name,created:Date.now()/1000,batch:q.batch,seed,size,prompt,state:'queued'});
  $('scStatus').textContent=`已加入队列：${seeds.length} 个${PS.sizeLabel(size)}（种子 ${seeds.join('、')}）。完成后在“国风乐曲”选中 ${c.name}，在“导出使用”里挑选最好的一个。`;
  await PS.loadQueue();this.track();},
 async redoFull(r){await PS.api('/api/performer-studio/queue',{kind:'scene',seeds:[r.seed],payload:{folder:r.folder,name:r.name,prompt:r.prompt,preset:'none',people:'single',resolution:'1280x736',label:r.name}});
  this.addResult({folder:r.folder,name:r.name,created:Date.now()/1000,seed:r.seed,size:'1280x736',prompt:r.prompt,state:'queued',batch:'full-'+r.seed});
  $('scStatus').textContent=`已加入队列：高清版（种子 ${r.seed}，提示词相同）。`;await PS.loadQueue();},
 results(){return this.state().results||[];},
 addResult(r){const list=this.results().filter(x=>!(x.name===r.name&&x.folder===r.folder&&!x.clip&&r.clip));list.unshift(r);this.store({results:list.slice(0,30)});this.render();},
 async track(){clearTimeout(this.timer);const list=this.results();let live=false;
  for(const r of list)if(!r.clip&&r.state==='queued'){const it=PS.queueItems.find(i=>i.kind==='scene'&&i.name===r.name&&i.seed===r.seed&&i.result);
   if(it){r.clip=it.result;r.state='submitted';}else if(PS.queueItems.some(i=>i.kind==='scene'&&i.name===r.name&&i.seed===r.seed&&i.state==='failed')){r.state='failed';r.error=PS.queueItems.find(i=>i.kind==='scene'&&i.name===r.name&&i.seed===r.seed).error;}else live=true;}
  for(const r of list)if(r.clip&&(!r.state||BUSY.includes(r.state))){try{const j=await (await fetch('/api/image-mv/clip?id='+encodeURIComponent(r.clip),{cache:'no-store'})).json();r.state=j.state;r.message=j.message;r.error=j.error;if(BUSY.includes(j.state))live=true;}catch(e){}}
  this.store({results:list});this.render();if(live)this.timer=setTimeout(()=>PS.action(()=>this.track()),8000);},
 render(){const root=$('scResults');root.replaceChildren();
  for(const r of this.results()){const c=document.createElement('div');c.className='job';const h=document.createElement('h3');h.textContent=r.name;c.append(h);
   if(r.clip&&r.state==='complete'){const v=document.createElement('video');v.src='/result/'+r.clip+'/video';v.muted=true;v.loop=true;v.controls=true;v.playsInline=true;v.preload='metadata';c.append(v);}
   else{const i=document.createElement('img');i.src='/api/chinese-music/thumb?'+new URLSearchParams({folder:r.folder,name:r.name});c.append(i);}
   const s=document.createElement('small');s.textContent=`${new Date(r.created*1000).toLocaleString()} · ${r.folder}`+(r.seed!==undefined?` · ${PS.sizeLabel(r.size||'1280x736')} · 种子 ${r.seed} · ${r.state==='queued'?'排队中':(r.state||'')} ${r.error||r.message||''}`:' · 仅合成图（未生成动画）');c.append(s);
   if(r.clip&&r.state==='complete'&&r.size==='512x288'&&r.prompt){const up=document.createElement('button');up.type='button';up.textContent='满意：用相同提示词出高清版';up.onclick=()=>SC.run(()=>SC.redoFull(r),up,'加入中…');c.append(up);}
   {const use=document.createElement('button');use.type='button';use.textContent='选用这张合成图（融合重绘／再生成）';
    use.onclick=()=>{SC.composite={folder:r.folder,name:r.name};SC.useName=null;$('scGen').disabled=false;SC.renderHarm();$('scStatus').textContent='当前合成图：'+r.name;$('scHarmBtn').scrollIntoView({block:'center'});};c.append(use);}
   if(r.clip&&r.state==='complete'){const a=document.createElement('a');a.href='/chinese-music';a.textContent='去“国风乐曲”使用 →（选中这张合成图，演奏者选“不叠加”）';c.append(a);}
   root.append(c);}
  if(!root.children.length)root.textContent='还没有合成结果。';},
 init(){let s=this.state();if(s.place)this.place=s.place;
  // A prompt saved while the old photoreal block was the default is that old default, not the user's own: drop it.
  // Prompts saved while an older combined default was the default are that default, not the user's own: drop them.
  if(s.prompt&&(s.prompt.includes('真实摄影质感')||s.prompt.includes('场景也有细微的生命感')))s=this.store({prompt:''});
  $('scPrompt').value=s.prompt||this.defaultPrompt();
  for(const id of ['scHeight','scHarm']){if(s[id])$(id).value=s[id];$(id).oninput=()=>{this.store({[id]:$(id).value});this.composite=null;$('scGen').disabled=false;this.draw();};}
  $('scFlip').onchange=$('scShadow').onchange=()=>{this.composite=null;$('scGen').disabled=false;this.draw();};
  $('scPrompt').oninput=()=>this.store({prompt:$('scPrompt').value});$('scScene').oninput=()=>this.saveScene();
  $('scReset').onclick=()=>{$('scPrompt').value=this.defaultPrompt();const sc={...(this.state().scenes||{})};delete sc[this.sceneKey()];this.store({prompt:'',scenes:sc});PS.action(()=>this.loadScene());};
  $('instrument').addEventListener('change',()=>{if(!this.state().prompt)$('scPrompt').value=this.defaultPrompt();});
  $('scFolder').onchange=()=>this.run(()=>this.loadImages());
  $('scUpload').onclick=()=>$('scFile').click();$('scFile').onchange=()=>this.run(async()=>{await this.uploadBg($('scFile').files[0]);$('scFile').value='';});
  for(const z of [$('scImages'),$('scStage')]){z.addEventListener('dragover',e=>{if(e.dataTransfer.types.includes('Files')){e.preventDefault();z.style.outline='2px dashed #6cc28a';}});
   z.addEventListener('dragleave',()=>{z.style.outline='';});z.addEventListener('drop',e=>{if(!e.dataTransfer.files.length)return;e.preventDefault();z.style.outline='';this.run(()=>this.uploadBg(e.dataTransfer.files[0]));});}$('scCompose').onclick=()=>this.run(()=>this.compose(),$('scCompose'),'合成中…');$('scHarmBtn').onclick=()=>this.run(()=>this.harmonize(),$('scHarmBtn'),'加入中…');
  $('scHarmPrompt').value=this.state().harmPrompt||PS.opts.harmonize_prompt;$('scHarmPrompt').oninput=()=>this.store({harmPrompt:$('scHarmPrompt').value});
  $('scHarmReset').onclick=()=>{$('scHarmPrompt').value=PS.opts.harmonize_prompt;this.store({harmPrompt:''});};
  $('scGen').onclick=()=>this.run(()=>this.generate(false),$('scGen'),'提交中…');
  const im=$('scFig'),st=$('scStage');let drag=null;
  im.onpointerdown=e=>{e.preventDefault();im.setPointerCapture(e.pointerId);st.focus();drag={sx:e.clientX,sy:e.clientY,...this.place};};
  im.onpointermove=e=>{if(drag)this.move(drag.x+(e.clientX-drag.sx)/st.clientWidth,drag.y+(e.clientY-drag.sy)/st.clientHeight);};
  im.onpointerup=im.onpointercancel=()=>{drag=null;};
  st.onkeydown=e=>{const k={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];if(!k)return;e.preventDefault();const d=e.shiftKey?0.05:0.01;this.move(this.place.x+k[0]*d,this.place.y+k[1]*d);};
  new ResizeObserver(()=>this.draw()).observe(st);this.render();this.track();}
};
PS.action(async()=>{await PS.init();SC.init();await SC.loadFolders();await SC.loadFigure();});
const _showImage=PS.showImage.bind(PS);PS.showImage=function(){_showImage();if(SC.init&&PS.opts)PS.action(()=>SC.loadFigure());};
