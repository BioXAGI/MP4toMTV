'use strict';
const $=id=>document.getElementById(id);
const SINGER_PRESETS={
 monk_drummer:'A young novice monk in simple loose gray robes sits behind a small drum kit wearing headphones. Holding one drumstick in each hand, the child makes gentle alternating drumming movements with relaxed arms and a curious, focused expression. Preserve natural child proportions, correct hands and drumsticks, stable drum placement and the same outfit throughout. Soft warm indoor lighting, steady medium-wide camera, subtle natural movement.',
 rooftop_drummer:'A drummer in casual clothing sits facing the camera behind a complete acoustic drum kit on a city rooftop. Hold one drumstick naturally in each hand, with subtle alternating wrist and forearm movements over the drums and cymbals. Relaxed upright posture, natural expression and blinking, realistic hands, stable drum kit and consistent appearance, city skyline and daylight, steady medium-wide camera.',
 dual_guitars:'Two adult guitarists perform together on a concert stage, each playing their own distinct electric guitar with its own shoulder strap. One guitarist stands in a wide stance and the other leans forward, their poses energetic but balanced. Each performer has two anatomically correct hands: one hand on their own guitar neck and one near its strings. Small natural strumming and body movements, preserve both faces, instruments and positions, steady wide camera, concert lighting, no extra people or instruments.',
 drummer_seated:'A drummer performs while seated comfortably behind an acoustic drum kit, holding one drumstick naturally in each hand. Subtle alternating wrist and forearm movements suggest a gentle drum performance, with realistic hand anatomy and drumsticks. Maintain a natural seated posture, expressive attentive face, consistent appearance and drum arrangement. Steady medium-wide camera, soft concert spotlights and light stage haze, no sudden movement.',
 guitar_seated:'A singer sits comfortably on a stool and sings into a stand-mounted microphone, with an acoustic guitar resting naturally across the lap. One hand holds the neck, the other rests near the strings with gentle subtle strumming movements. Keep the lips visible and synchronized to the song, natural blinking and breathing, relaxed posture, realistic hands and guitar, consistent appearance, steady medium camera, intimate stage lighting.',
 guitar_standing:'A singer stands on a stage with an acoustic guitar on a shoulder strap, singing into a stand-mounted microphone. One hand rests on the guitar neck while the other makes small natural strumming motions near the sound hole. Warm expressive eyes and a slight smile, visible lips synchronized to the song, realistic hands and guitar, casual stage clothing, steady medium camera, blue and warm stage lights.',
 hand_on_heart:'A singer performs a heartfelt ballad on stage, holding a handheld microphone in one hand just below the mouth, keeping the lips visible; the other hand rests naturally over the upper chest with relaxed, anatomically correct fingers. Natural singing mouth movements synchronized to the audio, gentle blinking, expressive eyes and a subtle head tilt. Restrained movements, no exaggerated gestures, preserve the same identity, hair and outfit, steady upper-body camera, warm stage lighting.',
 emotional_duet:'An adult singer performs a heartfelt ballad with restrained emotion, holding a handheld microphone steadily close to but below the mouth, keeping the lips visible. Sometimes gently close the eyes on emotional phrases, softly furrow the brows, make natural mouth shapes in time with the singing, breathe and blink naturally, with a subtle head tilt and minimal hand movement. Keep the same face, hair and outfit, realistic hands and microphone, stable chest-up camera, intimate concert lighting.',
 bright_stage:'An adult singer performs confidently on stage, warm expressive smile between sung phrases, lively attentive eyes, natural mouth shapes synchronized to the song, one hand holding a microphone just below the visible mouth, the other arm making a small relaxed open gesture. Natural breathing and blinking, restrained head and body movement, consistent face and clothing, realistic hands and microphone, steady chest-up camera, luminous blue and white concert lighting.',
 female_mic:'A female singer performs an emotional ballad into a handheld microphone. Her lips move clearly in time with the singing. She holds the microphone steadily just below her mouth, keeping her lips visible. Natural blinking, gentle head movement, subtle changes in expression and restrained breathing. She looks toward the camera or slightly to the side. Steady camera, chest-up framing, consistent face and hairstyle, realistic hands and microphone, soft warm stage lighting, cinematic realism.',
 intimate:'A singer performs a quiet emotional ballad, with visible lips moving to the song, gentle blinking, subtle expressions and small natural head movements. Steady close camera, soft directional light, realistic facial details and a calm background.',
 stage:'A singer performs an expressive ballad on an intimate stage, holding a microphone below the mouth. Visible lips move with the singing, with natural breathing and restrained gestures. Steady chest-up camera, warm practical stage lights, consistent face, realistic hands.',
};

const SG={token:null,chars:[],prompts:{},image:null,cues:[],durations:{},job:null,request:null,busy:false,timer:null,key:'singerDraftV1',
 async api(path,body){const r=await fetch('/api/singer/'+path,{cache:'no-store',method:body?'POST':'GET',headers:body?{'Content-Type':'application/json','X-Action-Token':this.token}:{},body:body?JSON.stringify(body):undefined});const d=await r.json();if(!r.ok)throw Error(d.error||'Request failed');return d;},
 async action(fn){if(this.busy)return;this.busy=true;this.buttons();$('error').textContent='';try{await fn();}catch(e){$('error').textContent=e.message||String(e);}finally{this.busy=false;this.buttons();}},
 live(){return this.job&&['queued','running','cancelling'].includes(this.job.state);},
 buttons(){$('go').disabled=this.busy||this.live()||!$('audio').value||($('performanceMode').value==='duet'?(!$('duetFemale').value||!$('duetMale').value||!$('duetSchedule').value.trim()):!this.image);$('cancel').disabled=!this.live();},
 fill(el,rows,blank){el.replaceChildren();if(blank!==undefined)el.append(new Option(blank,''));for(const [v,t] of rows)el.append(new Option(t,v));},
 persist(){localStorage.setItem(this.key,JSON.stringify({image:this.image,performanceMode:$('performanceMode').value,duetFemale:$('duetFemale').value,duetMale:$('duetMale').value,duetSchedule:$('duetSchedule').value,folder:$('folder').value,audio:$('audio').value,srt:$('srt').value,start:$('secStart').value,len:$('secLen').value,voice:$('voice').value,promptPreset:$('promptPreset').value,mode:$('mode').value,size:$('size').value,steps:$('steps').value,seed:$('seed').value,prompt:$('prompt').value}));this.request=null;},
 renderChars(){const g=$('chars');g.replaceChildren();const f=$('charFilter').value;
  for(const c of this.chars){if(f&&c.character!==f)continue;for(const im of c.images){const d=document.createElement('div');d.className='ch'+(this.image?.kind==='registry'&&this.image.id===im.id?' sel':'');
   const img=document.createElement('img');img.loading='lazy';img.src='/api/singer/thumb?'+new URLSearchParams({id:im.id});img.alt=c.character;
   const t=document.createElement('div');t.innerHTML='';const tag=document.createElement('span');tag.className='tag'+(im.kind==='accepted'?'':' p');tag.textContent=im.kind==='accepted'?'已批准':'候选';t.append(tag,' '+c.character);
   d.title=im.id;d.append(img,t);d.onclick=()=>{this.image={kind:'registry',id:im.id,label:c.character};this.persist();this.renderChars();this.showChosen();};g.append(d);}}},
 showChosen(){const c=$('chosen');c.replaceChildren();if(!this.image)return;const p=document.createElement('p');p.className='ok';p.textContent='已选：'+(this.image.label||this.image.id);const img=document.createElement('img');
  img.src=this.image.kind==='registry'?'/api/singer/thumb?'+new URLSearchParams({id:this.image.id}):'/media/'+this.image.id+'/preview';c.append(p,img);this.buttons();},
 async upload(file){const ext='.'+file.name.split('.').pop().toLowerCase();const r=await fetch('/api/upload?'+new URLSearchParams({kind:'image',ext,name:file.name}),{method:'POST',headers:{'X-Action-Token':this.token},body:file});const m=await r.json();if(!r.ok)throw Error(m.error||'Upload failed');this.image={kind:'asset',id:m.id,label:m.name};this.persist();this.renderChars();this.showChosen();},
 async loadSong(restore){const folder=$('folder').value;if(!folder)return;const s=await this.api('song?'+new URLSearchParams({folder}));
  this.fill($('audio'),s.audio.map(a=>[a,a]));$('audio').value=restore?.audio&&s.audio.includes(restore.audio)?restore.audio:s.default_audio;
  this.durations=s.durations||{};if(!restore)this.fullSong();
  this.fill($('srt'),s.srt.map(a=>[a,a]),'不使用字幕');$('srt').value=restore?.srt&&s.srt.includes(restore.srt)?restore.srt:(s.srt[0]||'');
  $('songPreview').src=$('audio').value?'/api/singer/media?'+new URLSearchParams({folder,name:$('audio').value}):'';await this.loadCues();this.buttons();},
 async loadCues(){this.cues=$('srt').value?(await this.api('cues?'+new URLSearchParams({folder:$('folder').value,srt:$('srt').value}))).cues:[];
  const rows=this.cues.map((c,i)=>[String(i),`${i+1}. ${c.start.toFixed(1)}s ${c.text}`]);this.fill($('cueFrom'),rows,'—');this.fill($('cueTo'),rows,'—');this.renderCues();},
 renderCues(){const l=$('cueList');l.replaceChildren();const a=Number($('secStart').value),b=a+Number($('secLen').value);
  for(const [i,c] of this.cues.entries()){const d=document.createElement('div');d.textContent=`${i+1}. [${c.start.toFixed(1)}–${c.end.toFixed(1)}s] ${c.text}`;if(c.start<b&&c.end>a)d.className='in';d.onclick=()=>{$('cueFrom').value=String(i);if(!$('cueTo').value||Number($('cueTo').value)<i)$('cueTo').value=String(i);this.fromCues();};l.append(d);}this.estimate();},
 fullSong(){const n=this.durations[$('audio').value];if(!Number.isFinite(n)||n<1){$('error').textContent='无法读取歌曲时长，请手动输入。';return;}$('secStart').value='0';$('secLen').value=String(Math.floor(n*1000)/1000);this.persist();this.renderCues();},
 fromCues(){const f=$('cueFrom').value,t=$('cueTo').value;if(f===''||t==='')return;const a=this.cues[Number(f)],b=this.cues[Math.max(Number(f),Number(t))],pad=Number($('pad').value)||0;
  $('secStart').value=Math.max(0,a.start-pad).toFixed(2);$('secLen').value=(b.end+pad-Math.max(0,a.start-pad)).toFixed(2);this.persist();this.renderCues();},
 estimate(){const d=Number($('secLen').value), start=Number($('secStart').value);let msg='';const windows=x=>{const f=Math.ceil(x*25);return f<=81?1:1+Math.ceil((f-81)/72);};
  if(!$('audio').value||!Number.isFinite(d)||d<1||!Number.isFinite(start)||start<0)msg='选择歌曲并填写有效片段后显示预计生成时间。';
  else {let w=windows(d), note='';if($('performanceMode').value==='duet'){const lines=$('duetSchedule').value.trim().split(/\n+/);let cursor=start, total=0, valid=!!$('duetSchedule').value.trim();for(const line of lines){const a=line.trim().split(/[,，\s]+/),x=Number(a[0]),y=Number(a[1]);if(a.length!==3||!Number.isFinite(x)||!Number.isFinite(y)||!['男','女','male','female'].includes((a[2]||'').toLowerCase())||Math.abs(x-cursor)>0.02||y-x<1||y>start+d+0.02){valid=false;break;}total+=windows(y-x);cursor=y;}if(valid&&Math.abs(cursor-(start+d))<=0.02){w=total;note=` · 轮唱 ${lines.length} 段`;}else note=' · 轮唱时间表未完整，按单人片段粗估';}
  const per=$('mode').value==='fast'?3.5:Math.max(6,28*(Number($('steps').value)||20)/20),minutes=Math.ceil(w*per),time=minutes>=60?`${Math.floor(minutes/60)} 小时 ${minutes%60} 分钟`:`${minutes} 分钟`;msg=`预计生成时间：约 ${time}（${w} 个窗口${note}）。根据此前运行速度估算，实际时间会因 GPU 负载、排队及拼接而变化。`;}
  $('estimate').textContent=msg;$('estimateAtGo').textContent=msg;},
 rid(){return [...crypto.getRandomValues(new Uint8Array(16))].map(b=>b.toString(16).padStart(2,'0')).join('');},
 payload(){const duet=$('performanceMode').value==='duet';let schedule=[];if(duet){schedule=$('duetSchedule').value.trim().split(/\n+/).map((line,i)=>{const a=line.trim().split(/[,，\s]+/);if(a.length!==3||!Number.isFinite(Number(a[0]))||!Number.isFinite(Number(a[1]))||!['男','女','male','female'].includes(a[2].toLowerCase()))throw Error('第 '+(i+1)+' 行格式应为：开始秒,结束秒,男或女');return {start:Number(a[0]),end:Number(a[1]),singer:({'男':'male','女':'female'})[a[2]]||a[2].toLowerCase()};});}return {duet,schedule,female_image:{kind:'registry',id:$('duetFemale').value},male_image:{kind:'registry',id:$('duetMale').value},image:this.image,folder:$('folder').value,audio:$('audio').value,start:Number($('secStart').value),duration:Number($('secLen').value),size:$('size').value,mode:$('mode').value,steps:Number($('steps').value),seed:Number($('seed').value),prompt:$('prompt').value,
  lyrics:this.cues.filter(c=>c.start<Number($('secStart').value)+Number($('secLen').value)&&c.end>Number($('secStart').value)).map(c=>c.text).join(' / ')};},
 async start(){if(!this.request)this.request=this.rid();const j=await this.api('start',{...this.payload(),request_id:this.request});this.show(j);await this.history();this.poll();},
 show(j){this.job=j;if(['complete','failed','cancelled','interrupted'].includes(j.state))this.request=null;$('history').value=j.id;
  $('status').textContent=`${j.spec?.folder||j.folder||''} · ${j.state} · ${j.message||''}${j.windows?` · 共 ${j.windows} 个窗口`:''}`;$('error').textContent=j.error||'';
  const done=j.state==='complete';$('result').hidden=!done;$('download').hidden=!done;$('outPath').textContent=done?'文件：'+j.output:'';
  if(done){const url='/api/singer/output?'+new URLSearchParams({id:j.id});if(!$('result').src.endsWith(url))$('result').src=url;$('download').href=url;$('download').download='singer.mp4';}this.buttons();},
 poll(){clearTimeout(this.timer);if(!this.live())return;this.timer=setTimeout(async()=>{try{this.show(await this.api('job?'+new URLSearchParams({id:this.job.id})));if(this.job.state==='complete')this.history();}catch(e){$('error').textContent=e.message;}this.poll();},3000);},
 async history(){const jobs=(await this.api('jobs')).jobs;const cur=$('history').value;this.fill($('history'),jobs.map(j=>[j.id,`${new Date(j.created*1000).toLocaleString()} · ${j.folder} · ${j.start.toFixed(1)}s+${j.duration.toFixed(1)}s · ${j.state}`]),'—');$('history').value=cur;return jobs;},
 async init(){this.token=(await (await fetch('/api/state',{cache:'no-store'})).json()).token;const c=await this.api('characters');this.chars=c.characters;this.prompts=c.prompts;
  const singerOptions=this.chars.flatMap(c=>c.images.map(im=>[im.id,c.character+' · '+im.name]));this.fill($('duetFemale'),singerOptions,'选择女歌手');this.fill($('duetMale'),singerOptions,'选择男歌手');
  this.fill($('charFilter'),this.chars.map(x=>[x.character,x.character]),'全部角色');
  this.fill($('folder'),(await this.api('folders')).folders.map(f=>[f,f]),'选择歌曲文件夹');
  const s=JSON.parse(localStorage.getItem(this.key)||'null');
  if(s){this.image=s.image;for(const k of ['voice','promptPreset','mode','size','steps','seed','prompt','performanceMode','duetFemale','duetMale','duetSchedule'])if(s[k]!==undefined)$(k).value=s[k];$('folder').value=s.folder||'';if($('folder').value)await this.loadSong(s).catch(()=>{});if(s.start)$('secStart').value=s.start;if(s.len)$('secLen').value=s.len;}
  if(!$('prompt').value)$('prompt').value=this.prompts[$('voice').value];
  $('steps').disabled=$('mode').value==='fast';
  $('duetFields').hidden=$('performanceMode').value!=='duet';
  this.renderChars();this.showChosen();this.renderCues();
  const jobs=await this.history();const live=jobs.find(j=>['queued','running','cancelling'].includes(j.state))||jobs[0];if(live){this.show(await this.api('job?'+new URLSearchParams({id:live.id})));this.poll();}this.buttons();}
};
$('performanceMode').onchange=()=>{$('duetFields').hidden=$('performanceMode').value!=='duet';SG.persist();SG.buttons();SG.estimate();};
for(const id of ['duetFemale','duetMale','duetSchedule'])$(id).oninput=()=>{SG.persist();SG.buttons();SG.estimate();};
$('charFilter').onchange=()=>SG.renderChars();
$('upload').onchange=e=>{if(e.target.files[0])SG.action(()=>SG.upload(e.target.files[0]));};
$('folder').onchange=()=>SG.action(async()=>{await SG.loadSong(null);SG.persist();});
$('audio').onchange=()=>{$('songPreview').src='/api/singer/media?'+new URLSearchParams({folder:$('folder').value,name:$('audio').value});SG.fullSong();SG.buttons();};
$('fullSong').onclick=()=>SG.fullSong();
$('srt').onchange=()=>SG.action(async()=>{await SG.loadCues();SG.persist();});
$('cueFrom').onchange=$('cueTo').onchange=$('pad').onchange=()=>SG.fromCues();
for(const id of ['secStart','secLen','steps'])$(id).oninput=()=>{SG.persist();SG.renderCues();};
for(const id of ['size','seed','prompt'])$(id).onchange=()=>SG.persist();
$('mode').onchange=()=>{$('steps').disabled=$('mode').value==='fast';SG.persist();SG.estimate();};
$('promptPreset').onchange=()=>{const k=$('promptPreset').value;if(k==='ancient_male')$('prompt').value=SG.prompts.male;else if(k==='ancient_female')$('prompt').value=SG.prompts.female;else if(SINGER_PRESETS[k])$('prompt').value=SINGER_PRESETS[k];SG.persist();};
$('prompt').addEventListener('input',()=>{$('promptPreset').value='custom';SG.persist();});
$('voice').onchange=()=>{const old=Object.values(SG.prompts);if(!$('prompt').value||old.includes($('prompt').value))$('prompt').value=SG.prompts[$('voice').value];SG.persist();};
$('go').onclick=()=>SG.action(()=>SG.start());
$('cancel').onclick=()=>SG.action(async()=>{SG.show(await SG.api('cancel',{id:SG.job.id}));SG.poll();});
$('refresh').onclick=()=>SG.action(()=>SG.history());
$('history').onchange=()=>{if($('history').value)SG.action(async()=>{SG.show(await SG.api('job?'+new URLSearchParams({id:$('history').value})));SG.poll();});};
SG.init().catch(e=>{$('error').textContent=e.message;});
