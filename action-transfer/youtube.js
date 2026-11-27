'use strict';
const $=id=>document.getElementById(id);
const YT={token:null,videos:[],sugg:null,cover:null,job:null,request:null,busy:false,timer:null,authTimer:null,connected:false,
 async api(path,body){const r=await fetch('/api/youtube/'+path,{cache:'no-store',method:body?'POST':'GET',headers:body?{'Content-Type':'application/json','X-Action-Token':this.token}:{},body:body?JSON.stringify(body):undefined});const d=await r.json();if(!r.ok)throw Error(d.error||'Request failed');return d;},
 async action(fn){if(this.busy)return;this.busy=true;this.buttons();$('error').textContent='';try{await fn();}catch(e){$('error').textContent=e.message||String(e);}finally{this.busy=false;this.buttons();}},
 live(){return this.job&&['queued','uploading'].includes(this.job.state);},
 buttons(){$('upload').disabled=this.busy||this.live()||!this.connected||!this.sugg||!$('confirm').checked;},
 fill(el,rows,blank){el.replaceChildren();if(blank!==undefined)el.append(new Option(blank,''));for(const [v,t] of rows)el.append(new Option(t,v));},
 mb(n){return (n/1048576).toFixed(0)+' MB';},
 async status(){const s=await this.api('status');this.connected=s.connected;
  $('conn').className=s.connected?'ok':'warn';
  $('conn').textContent=s.connected?'已连接 YouTube ✓':!s.client_configured?'未找到 OAuth 客户端文件（.env 的 YOUTUBE_CLIENT_SECRET）。':s.auth?.state==='waiting'?'等待你在浏览器中完成 Google 授权…':'未连接'+(s.error?'：'+s.error:'');
  $('authLink').replaceChildren();if(s.auth?.state==='waiting'&&s.auth.url){const a=document.createElement('a');a.href=s.auth.url;a.target='_blank';a.rel='noopener';a.textContent='如果浏览器没有自动打开，点这里去 Google 授权';$('authLink').append(a);}
  if(s.auth?.state==='failed')$('error').textContent='授权失败：'+(s.auth.error||'');
  clearTimeout(this.authTimer);if(s.auth?.state==='waiting')this.authTimer=setTimeout(()=>this.status(),3000);this.buttons();},
 async loadVideos(){this.videos=(await this.api('videos')).videos;const cur=$('video').value;
  const rec=$('recOnly').checked,list=this.videos.filter(v=>!rec||v.recommended).sort((a,b)=>rec?a.song.localeCompare(b.song,'zh'):0);
  this.fill($('video'),list.map(v=>[v.path,`${v.recommended?'★ ':''}${v.song} · ${v.kind} · ${v.variant} · ${new Date(v.modified*1000).toLocaleDateString()} · ${this.mb(v.size)}${rec?'':' · '+v.path}`]),rec?`选择歌曲（${list.length} 首，每首推荐版本）`:'选择成片');$('video').value=cur;},
 async choose(selectedPath){const path=selectedPath||$('video').value;this.sugg=null;$('preview').hidden=true;$('covers').replaceChildren();$('thumbPreview').hidden=true;$('dup').textContent='';if(!path){this.buttons();return;}
  const s=await this.api('suggest?'+new URLSearchParams({path}));this.sugg=s;this.request=null;
  $('preview').src='/api/youtube/video?'+new URLSearchParams({path});$('preview').hidden=false;
  $('info').textContent=`${s.kind} · ${s.width}×${s.height} · ${s.duration.toFixed(1)} 秒`;
  $('title').value=s.title;$('description').value=s.description;$('tags').value=s.tags.join(', ');$('playlist').value=s.playlist;$('thumbTime').value=Math.min(10,Math.max(0,s.duration/3)).toFixed(1);
  if(s.uploads.length)$('dup').textContent='注意：这个文件已上传过：'+s.uploads.map(u=>`${new Date(u.created*1000).toLocaleString()} ${u.state} ${u.url||''}`).join('；');
  this.cover=s.images[0]||null;$('thumbKind').value=this.cover?'image':'frame';this.renderCovers();this.buttons();},
 renderCovers(){const c=$('covers');c.replaceChildren();const kind=$('thumbKind').value;$('thumbTime').disabled=kind!=='frame';
  if(kind==='image'&&this.sugg){for(const n of this.sugg.images.slice(0,40)){const img=document.createElement('img');img.loading='lazy';img.title=n;img.src='/api/youtube/cover?'+new URLSearchParams({path:this.sugg.path,name:n});if(n===this.cover)img.className='sel';img.onclick=()=>{this.cover=n;this.renderCovers();};c.append(img);}
   if(!this.sugg.images.length)c.textContent='歌曲文件夹里没有图片，可改用“成片中的一帧”。';}
  const p=$('thumbPreview');if(kind==='image'&&this.cover){p.src='/api/youtube/cover?'+new URLSearchParams({path:this.sugg.path,name:this.cover});p.hidden=false;}
  else if(kind==='frame'&&this.sugg){$('preview').currentTime=Number($('thumbTime').value)||0;p.hidden=true;}else p.hidden=true;},
 rid(){return [...crypto.getRandomValues(new Uint8Array(16))].map(b=>b.toString(16).padStart(2,'0')).join('');},
 async upload(){if(!this.sugg)throw Error('请先选择成片。');if(!$('confirm').checked)throw Error('请先勾选确认。');
  const kind=$('thumbKind').value;const thumbnail=kind==='image'?{kind:'image',name:this.cover}:kind==='frame'?{kind:'frame',time:Number($('thumbTime').value)}:{kind:'none'};
  if(!this.request)this.request=this.rid();
  const j=await this.api('upload',{request_id:this.request,path:this.sugg.path,title:$('title').value,description:$('description').value,tags:$('tags').value.split(/[,，]/).map(x=>x.trim()).filter(Boolean),
   playlist:$('playlist').value,privacy:$('privacy').value,thumbnail,confirm:true,allow_duplicate:$('allowDup').checked});
  $('confirm').checked=false;this.show(j);await this.history();this.poll();},
 show(j){this.job=j;if(['complete','failed','interrupted'].includes(j.state))this.request=null;$('history').value=j.id;
  $('status').textContent=`${j.title} · ${j.privacy} · ${j.state} · ${j.message||''}`;$('bar').hidden=!this.live();$('bar').value=j.progress||0;$('error').textContent=j.error||'';
  $('result').replaceChildren();if(j.url){const a=document.createElement('a');a.href=j.url;a.target='_blank';a.rel='noopener';a.textContent='在 YouTube 打开：'+j.url;$('result').append(a);}this.buttons();},
 poll(){clearTimeout(this.timer);if(!this.live())return;this.timer=setTimeout(async()=>{try{this.show(await this.api('upload?'+new URLSearchParams({id:this.job.id})));if(!this.live())this.history();}catch(e){$('error').textContent=e.message;}this.poll();},2000);},
 async history(){const u=(await this.api('uploads')).uploads;const cur=$('history').value;this.fill($('history'),u.map(j=>[j.id,`${new Date(j.created*1000).toLocaleString()} · ${j.title} · ${j.privacy} · ${j.state}`]),'—');$('history').value=cur;return u;},
 async init(){this.token=(await (await fetch('/api/state',{cache:'no-store'})).json()).token;await this.status();await this.loadVideos();
  const u=await this.history();const live=u.find(j=>['queued','uploading'].includes(j.state));if(live){this.show(live);this.poll();}this.buttons();}
};
$('connect').onclick=()=>YT.action(async()=>{await YT.api('connect',{});await YT.status();});
$('reload').onclick=()=>YT.action(()=>YT.loadVideos());
$('recOnly').onchange=()=>YT.loadVideos();
$('video').onchange=()=>YT.action(()=>YT.choose());
$('useVideoUrl').onclick=()=>YT.action(async()=>{const path=$('videoUrl').value.trim();if(!path)throw Error('请粘贴视频地址或路径。');$('video').value='';await YT.choose(path);});
$('thumbKind').onchange=()=>YT.renderCovers();
$('thumbTime').oninput=()=>YT.renderCovers();
$('confirm').onchange=()=>YT.buttons();
$('upload').onclick=()=>YT.action(()=>YT.upload());
$('history').onchange=()=>{const id=$('history').value;if(id)YT.action(async()=>{YT.show(await YT.api('upload?'+new URLSearchParams({id})));YT.poll();});};
YT.init().catch(e=>{$('error').textContent=e.message;});
