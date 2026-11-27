'use strict';
const $=id=>document.getElementById(id);
const EFFECTS=[['auto','自动轮换（推近／平移／拉远）'],['nine','九镜运镜（按顺序循环）'],['zoom_in','缓慢推近'],['zoom_out','缓慢拉远'],['pan_left','向左平移'],['pan_right','向右平移'],['none','静止']];
const TRANSITIONS=[['fade','淡入淡出'],['dissolve','溶解'],['fadeblack','经黑场'],['smoothleft','左滑'],['smoothright','右滑'],['circleopen','圆形展开'],['radial','径向'],['random','随机轮换'],['none','直接切换']];
const CM={token:'',song:null,bg:null,folders:[],customBg:'',browsePath:'',gallery:{},chosen:{},place:{x:0.75,y:0.55,rot:0},perfAspect:0,performer:'',picked:[],clips:{},job:null,request:null,timer:null,
 async api(path,body){const r=await fetch('/api/chinese-music/'+path,{cache:'no-store',method:body?'POST':'GET',headers:body?{'Content-Type':'application/json','X-Action-Token':this.token}:{},body:body?JSON.stringify(body):undefined});const d=await r.json();if(!r.ok||d.error)throw Error(d.error||r.statusText);return d;},
 async action(fn){$('error').textContent='';try{await fn();}catch(e){$('error').textContent=e.message||String(e);}},
 fill(sel,rows,blank){sel.replaceChildren();if(blank!==undefined){const o=document.createElement('option');o.value='';o.textContent=blank;sel.append(o);}for(const [v,t] of rows){const o=document.createElement('option');o.value=v;o.textContent=t;sel.append(o);}},
 rid(){return crypto.randomUUID().replaceAll('-','');},
 changed(){this.request=null;},
 async loadFolders(){const {folders}=await this.api('folders');this.folders=folders;this.fill($('folder'),folders.filter(f=>f.audio).map(f=>[f.folder,`${f.folder} · ${f.images} 图 · ${f.videos||0} 视频 · ${f.srt?'有歌词':'无歌词'}`]),'选择歌曲文件夹');
  this.fill($('bgFolder'),folders.filter(f=>f.images||f.videos).map(f=>[f.folder,`${f.folder} · ${f.images} 图 · ${f.videos||0} 视频`]),'（与歌曲同一文件夹）');
  const savedBg=localStorage.getItem('chineseMusicBgFolder');if(savedBg&&[...$('bgFolder').options].some(o=>o.value===savedBg))$('bgFolder').value=savedBg;
  this.customBg=localStorage.getItem('chineseMusicBgPath')||'';this.showBgPath();
  const saved=localStorage.getItem('chineseMusicFolder');if(saved&&[...$('folder').options].some(o=>o.value===saved)){$('folder').value=saved;await this.loadSong();}else await this.loadBackgrounds();},
 async loadSong(){const folder=$('folder').value;this.changed();if(!folder){this.song=null;$('songInfo').textContent='';await this.loadBackgrounds();return;}localStorage.setItem('chineseMusicFolder',folder);
  const s=await this.api('song?folder='+encodeURIComponent(folder));this.song=s;this.fill($('audio'),s.audio.map(a=>[a,a]));$('audio').value=s.default_audio;
  this.fill($('srt'),[['','无歌词（纯音乐）']].concat(s.srt.map(x=>[x,x])));if(s.srt.length)$('srt').value=s.srt[0];
  this.audioSrc();$('songInfo').textContent=`${s.audio.length} 个音频 · ${s.srt.length?'有 SRT 歌词':'无 SRT（纯音乐）'}`;await this.loadBackgrounds();},
 bgFolderId(){return this.customBg||$('bgFolder').value||this.song?.folder||'';},
 showBgPath(){$('bgPathLabel').textContent=this.customBg?'当前：'+this.customBg:'点“选择文件夹…”会弹出 Windows 文件夹窗口。';$('bgClear').hidden=!this.customBg;},
 async useBgPath(path){path=path.trim();this.customBg=path;this.showBgPath();try{await this.loadBackgrounds();}catch(e){this.customBg='';this.showBgPath();localStorage.removeItem('chineseMusicBgPath');throw e;}},
 async pickFolder(){const b=$('bgPick');b.disabled=true;b.textContent='请在弹出的窗口中选择…';try{const r=await this.api('pick-folder',{initial:this.bg?.external?this.bg.folder:''});if(r.path)await this.useBgPath(r.path);}finally{b.disabled=false;b.textContent='📂 选择文件夹…';}},
 async browse(path){const d=await this.api('browse?path='+encodeURIComponent(path||''));this.browsePath=d.path;$('browser').hidden=false;$('brPath').textContent=d.path||'此电脑';
  $('brInfo').textContent=d.path?`根目录有 ${d.images} 张图片 · ${d.videos} 个视频`:'选择一个位置或磁盘';$('brUp').disabled=d.parent===null;$('brUp').onclick=()=>this.action(()=>this.browse(d.parent||''));$('brPick').disabled=!d.path;
  const root=$('brDirs');root.replaceChildren();if(!d.dirs.length)root.textContent='（没有子文件夹）';
  for(const x of d.dirs){const b=document.createElement('button');b.type='button';b.className='pick';b.textContent='📁 '+x.name;b.title=x.path;b.onclick=()=>this.action(()=>this.browse(x.path));root.append(b);}},
 async loadBackgrounds(){const folder=this.bgFolderId();localStorage.setItem('chineseMusicBgFolder',$('bgFolder').value);if(this.bg?.folder===folder){this.renderBackgrounds();return;}this.picked=[];this.changed();
  if(!folder){this.bg=null;this.clips={};this.gallery={};this.chosen={};this.renderBackgrounds();return;}
  const b=await this.api('backgrounds?folder='+encodeURIComponent(folder));if(this.bgFolderId()!==folder)return;this.bg=b;
  if(b.external){this.customBg=b.folder;this.showBgPath();localStorage.setItem('chineseMusicBgPath',b.folder);}else localStorage.removeItem('chineseMusicBgPath');this.clips=JSON.parse(localStorage.getItem('chineseMusicClips:'+b.folder)||'{}');this.chosen=JSON.parse(localStorage.getItem('chineseMusicChosen:'+b.folder)||'{}');await this.loadGallery();
  for(const [name,c] of Object.entries(this.clips))if(c.id&&['queued','running','preparing','submitting','recovering','uncertain'].includes(c.state))this.trackClip(name,c.id);this.renderBackgrounds();},
 audioSrc(){if(this.song&&$('audio').value)$('player').src='/api/chinese-music/media?'+new URLSearchParams({folder:this.song.folder,name:$('audio').value});},
 async loadPerformers(){if(!this.performer)this.performer=localStorage.getItem('chineseMusicPerformer')||'';const {performers}=await this.api('performers');const root=$('performers');root.replaceChildren();
  if(!performers.length){root.textContent='没有找到带透明通道的演奏视频。';return;}
  if(this.performer!=='none'&&!performers.some(p=>p.id===this.performer))this.performer=performers.find(p=>/guzheng/.test(p.id))?.id||performers[0].id;
  {const b=document.createElement('button');b.type='button';b.className='pick';b.setAttribute('aria-pressed',String(this.performer==='none'));
   const n=document.createElement('div');n.className='name';n.textContent='不叠加演奏者';const m=document.createElement('small');m.textContent='背景视频里已经有人物（例如“演奏者动画”第 4 步生成的场景动画）时选择。';
   b.append(n,m);b.onclick=()=>{this.performer='none';localStorage.setItem('chineseMusicPerformer','none');this.changed();[...root.children].forEach(x=>x.setAttribute('aria-pressed',String(x===b)));this.loadCutout();};root.append(b);}
  for(const p of performers){const b=document.createElement('button');b.type='button';b.className='pick';b.setAttribute('aria-pressed',String(p.id===this.performer));
   const im=document.createElement('img');im.alt=p.name;if(p.has_poster)im.src='/api/chinese-music/poster?id='+encodeURIComponent(p.id);
   const n=document.createElement('div');n.className='name';n.textContent=`${p.name} · ${p.id.slice(-15)}`;const m=document.createElement('small');m.textContent=`${p.width}×${p.height} · ${p.duration.toFixed(1)} 秒循环 · ${p.fps} fps`;
   b.append(im,n,m);b.onclick=()=>{this.performer=p.id;localStorage.setItem('chineseMusicPerformer',p.id);this.changed();[...root.children].forEach(x=>x.setAttribute('aria-pressed',String(x===b)));this.loadCutout();};root.append(b);}},
 async loadGallery(){this.gallery=this.bg&&!this.bg.external?(await this.api('image-clips?folder='+encodeURIComponent(this.bg.folder))).clips:{};},
 saveChosen(){if(this.bg)localStorage.setItem('chineseMusicChosen:'+this.bg.folder,JSON.stringify(this.chosen));},
 chosenFor(name){const g=this.gallery[name]||[];const has=id=>g.some(c=>c.id===id);
  if(name in this.chosen)return this.chosen[name]===''||has(this.chosen[name])?this.chosen[name]:'';const c=this.clips[name];return c?.state==='complete'&&has(c.id)?c.id:(g[0]?.id||'');},
 // ---- performer placement widget: the stage mirrors the export (centre as a fraction of the frame, rotation about the centre) ----
 loadCutout(){const im=$('stagePerf');im.hidden=this.performer==='none';if(!this.performer||this.performer==='none')return;im.onload=()=>{this.perfAspect=im.naturalWidth/im.naturalHeight;this.drawStage();};im.src='/api/chinese-music/cutout?'+new URLSearchParams({id:this.performer,feather:$('feather').checked?'1':'0'});},
 perfBox(W,H){const ar=this.perfAspect||0.6;let ph=H*Number($('scale').value)/100,pw=ph*ar;if(pw>W*0.96){pw=W*0.96;ph=pw/ar;}return [pw,ph];},
 presetCentre(){const s=$('stage'),W=s.clientWidth,H=s.clientHeight;if(!W)return {x:this.place.x,y:this.place.y};const [pw,ph]=this.perfBox(W,H),m=W*0.04;
  const cx={left:m+pw/2,center:W/2,right:W-m-pw/2}[$('position').value];return {x:cx/W,y:(H-ph/2)/H};},
 savePlace(){localStorage.setItem('chineseMusicPlace',JSON.stringify({...this.place,position:$('position').value,feather:$('feather').checked}));},
 setPlace(x,y,rot){const c=v=>Math.min(1.5,Math.max(-0.5,v));if($('position').value!=='custom'){const pc=this.presetCentre();this.place.x=pc.x;this.place.y=pc.y;$('position').value='custom';}
  if(x!==undefined)this.place.x=c(x);if(y!==undefined)this.place.y=c(y);if(rot!==undefined)this.place.rot=Math.max(-180,Math.min(180,Math.round(rot)));this.savePlace();this.changed();this.drawStage();},
 nudge(dx,dy){const c=$('position').value==='custom'?this.place:this.presetCentre();this.setPlace(c.x+dx,c.y+dy);},
 drawStage(){const s=$('stage'),W=s.clientWidth,H=s.clientHeight;if(!W)return;const bgName=this.picked[0]||this.bg?.images?.[0]?.name;
  const bgSrc=this.bg&&bgName?'/api/chinese-music/thumb?'+new URLSearchParams({folder:this.bg.folder,name:bgName}):'';if($('stageBg').getAttribute('src')!==bgSrc){if(bgSrc)$('stageBg').src=bgSrc;else $('stageBg').removeAttribute('src');}
  const [pw,ph]=this.perfBox(W,H),c=$('position').value==='custom'?this.place:this.presetCentre(),im=$('stagePerf');
  Object.assign(im.style,{width:pw+'px',height:ph+'px',left:(c.x*W-pw/2)+'px',top:(c.y*H-ph/2)+'px',transform:`rotate(${this.place.rot}deg)`});
  $('rotation').value=this.place.rot;$('rotLabel').textContent=this.place.rot+'°';},
 initStage(){const saved=JSON.parse(localStorage.getItem('chineseMusicPlace')||'null');if(saved){this.place={x:saved.x??0.75,y:saved.y??0.55,rot:saved.rot||0};if(saved.position)$('position').value=saved.position;if(saved.feather===false)$('feather').checked=false;}
  $('feather').onchange=()=>{this.savePlace();this.changed();this.loadCutout();};
  const im=$('stagePerf'),s=$('stage');let drag=null;
  im.onpointerdown=e=>{e.preventDefault();im.setPointerCapture(e.pointerId);im.classList.add('drag');s.focus();const c=$('position').value==='custom'?this.place:this.presetCentre();drag={sx:e.clientX,sy:e.clientY,x:c.x,y:c.y};};
  im.onpointermove=e=>{if(!drag)return;this.setPlace(drag.x+(e.clientX-drag.sx)/s.clientWidth,drag.y+(e.clientY-drag.sy)/s.clientHeight);};
  im.onpointerup=im.onpointercancel=()=>{drag=null;im.classList.remove('drag');};
  s.onkeydown=e=>{const k={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];if(!k)return;e.preventDefault();const st=e.shiftKey?0.05:0.01;this.nudge(k[0]*st,k[1]*st);};
  const st=e=>e&&e.shiftKey?0.05:0.01;
  $('nudgeLeft').onclick=e=>this.nudge(-st(e),0);$('nudgeRight').onclick=e=>this.nudge(st(e),0);$('nudgeUp').onclick=e=>this.nudge(0,-st(e));$('nudgeDown').onclick=e=>this.nudge(0,st(e));
  $('placeCenter').onclick=()=>this.setPlace(0.5,0.5);$('rotation').oninput=()=>this.setPlace(undefined,undefined,Number($('rotation').value));
  $('rotLeft').onclick=()=>this.setPlace(undefined,undefined,this.place.rot-5);$('rotRight').onclick=()=>this.setPlace(undefined,undefined,this.place.rot+5);
  $('placeReset').onclick=()=>{$('position').value='right';this.place.rot=0;this.savePlace();this.changed();this.drawStage();};
  $('position').addEventListener('change',()=>{this.savePlace();this.drawStage();});$('scale').addEventListener('input',()=>this.drawStage());
  new ResizeObserver(()=>this.drawStage()).observe(s);},
 saveClips(){if(this.bg)localStorage.setItem('chineseMusicClips:'+this.bg.folder,JSON.stringify(this.clips));},
 async clipApi(path,body){const r=await fetch('/api/image-mv/'+path,{cache:'no-store',method:body?'POST':'GET',headers:body?{'Content-Type':'application/json','X-Action-Token':this.token}:{},body:body?JSON.stringify(body):undefined});const d=await r.json();if(!r.ok)throw Error(d.error||r.statusText);return d;},
 async generateClip(name,prompt,preset,fresh){if(prompt.trim().length<20)throw Error('请按这张图填写至少 20 个字符的动作提示词。');const j=await this.clipApi('clip',{folder:this.bg.folder,name,prompt,preset,people:'single',resolution:'1024x576',seed:fresh?Math.floor(Math.random()*2147483647):42});this.clips[name]={id:j.id,state:j.state,message:j.message,prompt,preset};this.saveClips();this.renderBackgrounds();this.trackClip(name,j.id);},
 async trackClip(name,id){try{const j=await this.clipApi('clip?id='+encodeURIComponent(id));if(!this.clips[name]||this.clips[name].id!==id)return;const prev=this.clips[name].state;Object.assign(this.clips[name],{state:j.state,message:j.message,error:j.error});this.saveClips();if(j.state==='complete'){await this.loadGallery();this.chosen[name]=id;this.saveChosen();this.changed();}if(prev!==j.state)this.renderSafely();if(['queued','running','preparing','submitting','recovering','uncertain'].includes(j.state))setTimeout(()=>this.trackClip(name,id),5000);}catch(e){$('error').textContent=e.message;}},
 perfText(pf){if(!pf)return '不叠加';return `${pf.id}（${pf.position==='custom'?`自定义 x ${Math.round(pf.x*100)}% y ${Math.round(pf.y*100)}%`:pf.position}，${Math.round(pf.scale*100)}%${pf.rotation?`，旋转 ${pf.rotation}°`:''}，${pf.loop}）`;},
 renderSafely(){const a=document.activeElement;if(a&&a.tagName==='TEXTAREA'&&$('backgrounds').contains(a)){a.addEventListener('blur',()=>this.renderBackgrounds(),{once:true});return;}this.renderBackgrounds();},
 renderBackgrounds(){const root=$('backgrounds');root.replaceChildren();if(!this.bg){$('bgCount').textContent=$('bgFolder').value||this.song?'':'请先选择歌曲文件夹或背景文件夹。';return;}
  if(!this.bg.images.length)root.textContent='该文件夹根目录没有图片或视频。';
  for(const im of this.bg.images){const card=document.createElement('div');card.className='pick';const b=document.createElement('button');b.type='button';b.style.width='100%';const idx=this.picked.indexOf(im.name);b.setAttribute('aria-pressed',String(idx>=0));card.setAttribute('aria-pressed',String(idx>=0));if(idx>=0){const num=document.createElement('span');num.className='num';num.textContent=idx+1;b.append(num);}
   const img=document.createElement('img');img.loading='lazy';img.alt=im.name;img.src='/api/chinese-music/thumb?'+new URLSearchParams({folder:this.bg.folder,name:im.name});const n=document.createElement('div');n.className='name';n.textContent=(im.kind==='video'?'🎬 视频 · ':this.chosenFor(im.name)?'🖼→🎬 用生成视频 · ':'🖼 图片 · ')+im.name;b.append(img,n);b.onclick=()=>{const k=this.picked.indexOf(im.name);if(k>=0)this.picked.splice(k,1);else this.picked.push(im.name);this.changed();this.renderBackgrounds();};card.append(b);
   if(im.kind==='image'&&!this.bg.external){const old=this.clips[im.name]||{};const busy=['queued','running','preparing','submitting','recovering','uncertain'].includes(old.state);const gallery=this.gallery[im.name]||[];
    const ta=document.createElement('textarea');ta.placeholder='按此图片内容填写动作提示词（至少 20 字符）';ta.value=old.prompt||'';ta.rows=3;ta.style.width='100%';ta.oninput=()=>{this.clips[im.name]={...this.clips[im.name],prompt:ta.value};this.saveClips();};
    const model=document.createElement('select');this.fill(model,[['none','MiniMax H3 · 通用图生视频（无动作 LoRA）'],['wushu_v5','MiniMax H3 · Wushu v5（武术）'],['kungfu_4500','MiniMax H3 · KungFu 4500（武术）']]);model.value=old.preset||'none';model.onchange=()=>{this.clips[im.name]={...this.clips[im.name],preset:model.value};this.saveClips();};
    const gen=document.createElement('button');gen.type='button';gen.textContent=busy?'生成中…':gallery.length?'再生成一个（新随机种子）':'用本地模型生成';gen.disabled=busy;gen.onclick=()=>this.action(()=>this.generateClip(im.name,ta.value,model.value,gallery.length>0));
    const status=document.createElement('small');status.textContent=old.state&&old.state!=='complete'?`动态背景：${old.state} · ${old.error||old.message||''}`:'';card.append(ta,model,gen,status);
    if(gallery.length){const cur=this.chosenFor(im.name);const box=document.createElement('fieldset');box.className='clips';const lg=document.createElement('legend');lg.textContent=`导出使用（已生成 ${gallery.length} 个视频）`;box.append(lg);
     const opt=(id,text)=>{const l=document.createElement('label');l.className='clipopt';const r=document.createElement('input');r.type='radio';r.name='use-'+im.name;r.checked=cur===id;r.onchange=()=>{this.chosen[im.name]=id;this.saveChosen();this.changed();this.renderBackgrounds();};l.append(r,document.createTextNode(' '+text));box.append(l);};
     opt('','不用视频（图片运镜）');
     const presetName={none:'通用',wushu_v5:'Wushu v5',kungfu_4500:'KungFu 4500'};
     gallery.forEach((c,i)=>{opt(c.id,`视频 ${gallery.length-i}${i===0?'（最新）':''} · ${presetName[c.preset]||c.preset||''} · 种子 ${c.seed??'?'}`);
      const v=document.createElement('video');v.controls=true;v.muted=true;v.loop=true;v.preload='metadata';v.src='/result/'+c.id+'/video';if(cur===c.id)v.className='chosen';
      const cap=document.createElement('small');cap.textContent=`${c.created?new Date(c.created*1000).toLocaleString():''} · ${(c.prompt||'').slice(0,50)}${(c.prompt||'').length>50?'…':''}`;cap.title=c.prompt||'';box.append(v,cap);});
     card.append(box);}}
   root.append(card);}
  $('bgCount').textContent=`已选 ${this.picked.length} / ${this.bg.images.length} 个背景 · 来自 ${this.bg.folder}`;this.drawStage();},
 payload(){if(!this.song)throw Error('请先选择歌曲文件夹。');if(!this.bg)throw Error('请选择背景文件夹。');if(!this.picked.length)throw Error('请至少点选一个背景。');if(!this.performer)throw Error('请选择演奏者。');
  return {folder:this.song.folder,bg_folder:this.bg.folder,audio:$('audio').value,srt:$('srt').value,images:this.picked.map(name=>({name,effect:$('effect').value,weight:1,clip:this.chosenFor(name)||null})),
   size:$('size').value,fps:Number($('fps').value),fit:$('fit').value,transition:$('transition').value,transition_seconds:Number($('tsec').value),timing:$('srt').value?$('timing').value:'even',
   font_size:Number($('font').value),visualizer:$('visualizer').value,overlays:['sparkles','vignette','grain'].filter(x=>$(x).checked),burn_captions:$('burn').checked&&!!$('srt').value,fade_edges:$('fade').checked,
   performer:this.performer,position:$('position').value,performer_scale:Number($('scale').value)/100,loop:$('loop').value,
   performer_rotation:this.place.rot,performer_feather:$('feather').checked,...($('position').value==='custom'?{performer_x:+this.place.x.toFixed(4),performer_y:+this.place.y.toFixed(4)}:{})};},
 async preview(){const p=await this.api('preview',this.payload());const fmt=t=>`${Math.floor(t/60)}:${(t%60).toFixed(1).padStart(4,'0')}`;
  $('timeline').textContent=`歌曲 ${fmt(p.duration)} · ${p.width}×${p.height} · ${p.cues} 句歌词 · 演奏者 ${this.perfText(p.performer)}\n`+p.segments.map((s,i)=>`${String(i+1).padStart(2)} · ${fmt(s.start)}–${fmt(s.end)} · ${s.name} · ${s.effect}`).join('\n');},
 async start(){if(!this.request)this.request=this.rid();const j=await this.api('start',{...this.payload(),request_id:this.request});this.show(j);await this.history();this.poll();},
 show(j){this.job=j;const live=['queued','running','cancelling'].includes(j.state);$('status').textContent=`${j.state} · ${j.message||''}`+(j.error?'\n'+j.error:'');$('cancel').hidden=!live;$('start').disabled=live;
  $('progress').hidden=!live;if(j.progress){$('progress').max=j.progress.total;$('progress').value=j.progress.done;}
  const done=j.state==='complete';$('result').hidden=!done;$('download').hidden=!done;if(done){const url='/api/chinese-music/output?id='+j.id;if($('result').getAttribute('src')!==url)$('result').src=url;$('download').href=url;}},
 poll(){clearTimeout(this.timer);if(!this.job||!['queued','running','cancelling'].includes(this.job.state))return;this.timer=setTimeout(()=>this.action(async()=>{this.show(await this.api('job?id='+this.job.id));this.poll();}),2000);},
 async history(){const jobs=(await this.api('jobs')).jobs;const cur=$('history').value;this.fill($('history'),jobs.map(j=>[j.id,`${new Date(j.created*1000).toLocaleString()} · ${j.folder} · ${j.size} · ${j.state}`]),'—');$('history').value=cur;return jobs;},
 async init(){this.fill($('effect'),EFFECTS);this.fill($('transition'),TRANSITIONS);
  const st=await (await fetch('/api/state',{cache:'no-store'})).json();this.token=st.token;
  for(const id of ['audio','srt','position','scale','loop','effect','transition','tsec','timing','fit','size','fps','visualizer','font','sparkles','vignette','grain','burn','fade'])$(id).addEventListener('change',()=>this.changed());
  $('scale').oninput=()=>{$('scaleLabel').textContent=$('scale').value+' %';};$('folder').onchange=()=>this.action(()=>this.loadSong());$('bgFolder').onchange=()=>this.action(()=>{this.customBg='';this.showBgPath();return this.loadBackgrounds();});
  $('bgPick').onclick=()=>this.action(()=>this.pickFolder());$('bgClear').onclick=()=>this.action(()=>{this.customBg='';this.showBgPath();return this.loadBackgrounds();});
  $('bgBrowse').onclick=()=>this.action(()=>this.browse(this.bg?.external?this.bg.folder:''));$('brClose').onclick=()=>{$('browser').hidden=true;};
  $('brPick').onclick=()=>this.action(async()=>{await this.useBgPath(this.browsePath);$('browser').hidden=true;});$('audio').addEventListener('change',()=>this.audioSrc());
  $('selectAll').onclick=()=>{if(this.bg){this.picked=this.bg.images.map(x=>x.name);this.changed();this.renderBackgrounds();}};$('selectNone').onclick=()=>{this.picked=[];this.changed();this.renderBackgrounds();};
  $('preview').onclick=()=>this.action(()=>this.preview());$('start').onclick=()=>this.action(()=>this.start());$('cancel').onclick=()=>this.action(async()=>this.show(await this.api('cancel',{id:this.job.id})));
  $('refresh').onclick=()=>this.action(()=>this.history());$('history').onchange=()=>this.action(async()=>{if($('history').value){this.show(await this.api('job?id='+$('history').value));this.poll();}});
  await this.action(async()=>{this.initStage();await this.loadPerformers();this.loadCutout();await this.loadFolders();const jobs=await this.history();const live=jobs.find(j=>['queued','running','cancelling'].includes(j.state));if(live){$('history').value=live.id;this.show(await this.api('job?id='+live.id));this.poll();}});}
};
CM.init();
