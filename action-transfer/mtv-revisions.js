'use strict';
// Browser drafts are separate from immutable server revisions and original plans.
const REV={draft:null,current:null,job:null,busy:false,key:'mtvSelectiveRevisionV1',
 clone:x=>JSON.parse(JSON.stringify(x)),
 async api(route,data){return MTV.api('revisions/'+route,data);},
 node(tag,text){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;return e;},
 async action(fn){if(this.busy)return;this.busy=true;this.buttons();$('revisionError').textContent='';try{await fn();}catch(e){$('revisionError').textContent=e.message||String(e);}finally{this.busy=false;this.buttons();}},
 persist(){localStorage.setItem(this.key,JSON.stringify({draft:this.draft,current:this.current}));},
 changed(){this.draft.request_id=null;this.draft.saved_id=null;this.draft.dirty=true;this.persist();this.buttons();},
 buttons(){const locked=this.busy||!MTV.token;$('revisionAllImages').disabled=locked||!this.draft?.review_images;const editing=locked||!this.draft;for(const id of ['revisionSave','revisionRunImage','revisionRunVideo','revisionRunBoth','revisionRunRepair'])$(id).disabled=editing||!this.draft.shots.some(s=>s.selected);for(const id of ['revisionResume','revisionRetry','revisionPause','revisionCancel','revisionAssemble','revisionUseResult'])$(id).disabled=locked||!this.current;
 $('revisionAssemble').disabled=locked||this.job?.state!=='ready'||this.job?.shots.some(s=>s.video_stale||!s.clip_pin);
 $('revisionRetry').disabled=locked||this.job?.state!=='failed';
 for(const id of ['revisionLoadProduction','revisionLoadVersion','revisionRefreshList','revisionOperation'])$(id).disabled=locked;
 for(const [i,card] of [...$('revisionShots').children].entries()){const check=card.querySelector('input[type="checkbox"]'),fields=card.querySelector('fieldset');if(check)check.disabled=locked;const edit=card.querySelector('[data-edit-reference]');if(edit)edit.disabled=locked;if(fields)fields.disabled=locked||!this.draft?.shots[i]?.selected;}
 $('revisionDraftStatus').textContent=this.draft?(this.draft.saved_id?'服务器修订版已保存：'+this.draft.saved_id:this.draft.dirty?'修改已保存在此浏览器，尚未保存服务器修订版。':'已载入来源；尚未勾选镜头。'):'';
 },
 async list(){const d=await this.api('list');MTV.options($('revisionHistory'),d.jobs.map(j=>({id:j.id,name:j.spec.folder+' · '+j.state+' · '+j.id.slice(0,8)+' · '+j.spec.revision.operation})),'选择修订版');if(this.current)$('revisionHistory').value=this.current;},
 async load(kind,id){if(!id)throw Error('请先选择制作任务或修订版。');if(this.draft?.dirty&&!confirm('切换会替换当前尚未保存到服务器的修订草稿。继续？'))return;
 const j=await this.api('source?'+new URLSearchParams({kind,id}));if(['running','waiting','pausing','cancelling'].includes(j.state)||j.worker_alive)throw Error('来源仍在运行，请等待或暂停后再修订。');
 this.draft={review_images:!!j.spec.revision?.review_images,source_kind:kind,source_id:j.id,source_spec_hash:j.spec_hash,operation:'image',dirty:false,shots:j.spec.shots.map((s,i)=>({id:s.id,start:s.start,end:s.end,selected:false,storyboard:s.storyboard?this.clone(s.storyboard):undefined,image_prompt:s.image_prompt,prompt:s.prompt,image_model:s.image_model,references:this.clone(j.editable_refs[s.id]),state:this.clone(j.shots[i])}))};
 if(kind==='revision'){this.current=j.id;this.job=j;}this.persist();this.render();await this.poll();
 },
 render(){const root=$('revisionShots');root.replaceChildren();if(!this.draft)return;$('revisionSource').textContent='来源：'+this.draft.source_kind+' / '+this.draft.source_id+'\n所有改动仅进入独立修订版。';$('revisionOperation').value=this.draft.operation;if(this.job?.spec?.revision?.review_note)$('revisionSource').textContent+='\n'+this.job.spec.revision.review_note;
 for(const s of this.draft.shots){const card=this.node('details');card.className='shot';card.open=!!this.job?.spec?.revision?.selected?.includes(s.id);const summary=this.node('summary',s.id+' · '+s.start.toFixed(2)+'–'+s.end.toFixed(2)+' 秒');card.append(summary);
 const label=this.node('label'),check=this.node('input');check.type='checkbox';check.checked=s.selected;check.setAttribute('aria-label','修订 '+s.id);check.onclick=e=>e.stopPropagation();label.append(check,this.node('span',' 勾选本镜头'));summary.prepend(label);
 if(s.storyboard?.end_state)card.append(this.node('pre',MTV.shotContractDescription({storyboard:{...s.storyboard,reference_bindings:s.references.map(r=>({reference_id:r.id,role:s.storyboard.reference_bindings.find(b=>b.reference_id===r.id)?.role||r.role||'镜头参考'}))}})));const fields=this.node('fieldset');fields.disabled=!s.selected;check.onchange=()=>{s.selected=check.checked;fields.disabled=!s.selected;this.changed();};card.append(fields);
 const editHint=this.node('p','先勾选本镜头，或点击“编辑本镜头参考”启用移除。只修改当前草稿，不删除磁盘图片。');
 const editRefs=this.node('button','编辑本镜头参考');editRefs.type='button';editRefs.setAttribute('data-edit-reference',s.id);editRefs.onclick=()=>{s.selected=true;check.checked=true;fields.disabled=false;this.changed();};card.insertBefore(editHint,fields);card.insertBefore(editRefs,fields);
 const state=s.state,frame=state.frame_pin;
 if(frame||state.image?.job_id){card.append(this.node('p','旧生成结果预览（只读，不是下方参考列表；保存新版本不会删除旧结果）'));const im=this.node('img');im.src=frame?.kind==='asset'?'/media/'+frame.id+'/preview':'/result/'+(frame?.id||state.image.job_id)+'/image';im.alt=s.id+' 当前首帧';im.style='max-width:320px;max-height:180px;object-fit:contain';card.append(im);}
 card.append(this.node('p',state.video_stale?'旧视频已过期，不能用于合成。':'现有视频：'+(state.video?.state||'未生成')));
 const refs=this.node('div');refs.className='refs';fields.append(this.node('p','本镜头生成参考：Qwen 支持 1–3 张；Klein 必须 2 张，可在下方添加 KG 或导入替换图片。'),refs);const refNotice=this.node('p');refNotice.setAttribute('role','status');fields.append(refNotice);
 const drawRefs=()=>{refs.replaceChildren();s.references.forEach((r,i)=>{const box=this.node('div'),im=this.node('img');im.src=r.kind==='kg'?'/api/mtv/reference?'+new URLSearchParams({id:r.id}):'/media/'+r.id+'/preview';im.alt='Image '+(i+1)+' '+r.name;box.append(im,this.node('small','Image '+(i+1)+' · '+r.name+' · '+(r.role||r.kind)));
 for(const [text,delta] of [['↑',-1],['↓',1]]){const b=this.node('button',text);b.type='button';b.disabled=i+delta<0||i+delta>=s.references.length;b.onclick=()=>{const n=i+delta;[s.references[i],s.references[n]]=[s.references[n],s.references[i]];this.changed();drawRefs();};box.append(b);}const remove=this.node('button','移除此参考');remove.setAttribute('aria-label',s.id+' 移除参考 '+r.name);remove.type='button';remove.onclick=()=>{s.references.splice(i,1);this.changed();drawRefs();refNotice.textContent='已从本镜头草稿移除 '+r.name+'，磁盘文件与原版未变。请核对提示词中的 Image 编号；移除人物参考后，不再以该图保留人物外貌。点击“保存修订版（不生成）”另存。';};box.append(remove);refs.append(box);});};drawRefs();
 const kg=this.node('select');MTV.options(kg,MTV.refs.filter(r=>r.allowed&&r.available).map(r=>({id:r.id,name:r.name})),'选择已批准 KG 参考');kg.setAttribute('aria-label',s.id+' 添加 KG 参考');const add=this.node('button','添加 KG 参考');add.type='button';
 const attach=r=>{if(s.references.length>=3)throw Error('每镜最多 3 张参考；Klein 必须恰好 2 张。');if(s.references.some(x=>x.kind===r.kind&&x.id===r.id))throw Error('本镜已有该参考。');s.references.push(r);this.changed();drawRefs();};
 add.onclick=()=>this.action(async()=>{const r=MTV.refs.find(r=>r.id===kg.value);if(!r)throw Error('请先选择参考。');attach({kind:'kg',id:r.id,name:r.name,version:r.version,role:r.role||''});});fields.append(kg,add);
 const path=this.node('input');path.placeholder='本地图片完整路径，例如 C:\\Images\\reference.png';path.setAttribute('aria-label',s.id+' 本地参考路径');const imp=this.node('button','导入本地图片到本镜');imp.type='button';
 imp.onclick=()=>this.action(async()=>{if(s.references.length>=3)throw Error('请先移除一个参考。');const r=await fetch('/api/import',{method:'POST',headers:{'Content-Type':'application/json','X-Action-Token':MTV.token},body:JSON.stringify({kind:'image',path:path.value})});const d=await r.json();if(!r.ok)throw Error(d.error||'导入失败');attach({kind:'asset',id:d.id,name:d.name});path.value='';});fields.append(path,imp,this.node('small','本地导入只用于此修订，不加入全局 KG 审批。'));
 const model=this.node('select');MTV.options(model,['qwen','klein']);model.value=s.image_model;model.setAttribute('aria-label',s.id+' 首帧模型');model.onchange=()=>{s.image_model=model.value;this.changed();};fields.append(model);
 for(const [key,title] of [['image_prompt','图片提示词（按 Image 1/2/3 顺序）'],['prompt','视频提示词（唯一首帧为 <Picture 1>）']]){const lab=this.node('label',title),t=this.node('textarea');t.value=s[key];t.setAttribute('aria-label',s.id+' 修订 '+key);t.oninput=()=>{s[key]=t.value;this.changed();};lab.append(t);fields.append(lab);}
 {const lab=this.node('label','首帧修复指令（仅“修复选中首帧”使用：只描述一个错误，例如“去掉张飞身后竖直的第二杆长矛”；其余画面自动保持不变）'),t=this.node('textarea');t.value=s.repair_prompt||'';t.setAttribute('aria-label',s.id+' 首帧修复指令');t.oninput=()=>{s.repair_prompt=t.value;this.changed();};lab.append(t);fields.append(lab);}
 root.append(card);
 }this.buttons();
 },
 request(op){if(!this.draft)throw Error('请先载入来源。');if(this.draft.operation!==op){this.draft.operation=op;this.changed();}$('revisionOperation').value=op;const selected=this.draft.shots.filter(s=>s.selected);if(!selected.length)throw Error('请勾选镜头。');if(op==='repair')for(const shot of selected){if(!(shot.repair_prompt||'').trim())throw Error(shot.id+'：请填写首帧修复指令。');if(!shot.state?.frame_pin)throw Error(shot.id+'：没有现有首帧，不能修复；请先生成图片。');}
  for(const shot of selected){if(op!=='video'&&op!=='repair'&&(shot.references.length<1||shot.references.length>3))throw Error(shot.id+'：Qwen 需要 1–3 张参考，请添加参考后保存。');if(op!=='video'&&op!=='repair'&&shot.image_model==='klein'&&shot.references.length!==2)throw Error(shot.id+'：Klein 必须有两张参考；请添加替换图片，或改用 Qwen 后保存。');}this.draft.request_id=this.draft.request_id||crypto.randomUUID().replaceAll('-','');this.persist();return {request_id:this.draft.request_id,source_kind:this.draft.source_kind,source_id:this.draft.source_id,source_spec_hash:this.draft.source_spec_hash,operation:op,review_images:op==='repair'||(op==='image'&&!!this.draft.review_images),selected:selected.map(s=>s.id),changes:Object.fromEntries(selected.map(s=>[s.id,op==='repair'?{repair_prompt:s.repair_prompt.trim(),prompt:s.prompt}:{image_prompt:s.image_prompt,prompt:s.prompt,image_model:s.image_model,references:s.references,...(s.storyboard?.end_state?{storyboard:{...s.storyboard,reference_bindings:s.references.map(r=>({reference_id:r.id,role:s.storyboard.reference_bindings.find(b=>b.reference_id===r.id)?.role||r.role||'镜头参考'}))}}:{})}]))};},
 async save(op){const request=this.request(op),j=await this.api('create',request);this.current=j.id;this.job=j;if(this.draft?.request_id===request.request_id){this.draft.saved_id=j.id;this.draft.dirty=false;}this.persist();await this.list();await this.poll();return j;},
 async run(op){const j=await this.save(op);await this.api('control',{id:j.id,action:'start'});await this.poll();},
 async control(action){if(!this.current)throw Error('尚无修订版。');if(action==='assemble'&&this.draft?.dirty)throw Error('仍有未保存编辑。先保存/生成修改，或重新载入已保存修订版再合成。');await this.api('control',{id:this.current,action});await this.poll();},
 async poll(){if(!this.current||!MTV.token)return;const id=this.current,j=await this.api('job?'+new URLSearchParams({id}));if(this.current!==id)return;this.job=j;$('revisionStatus').textContent=j.id+'\n'+j.state+' · '+j.stage+'\n'+({image:'图片阶段',video:'视频阶段',ready:'所选任务已完成'}[j.phase]||'')+(j.phase_progress?' '+j.phase_progress.complete+'/'+j.phase_progress.total:'')+'\n'+j.message+'\n'+(j.error||'')+'\n'+(j.output||'')+(j.state==='running'&&!j.worker_alive?'\n服务已重启：请点继续，不会自动提交。':'');
 const root=$('revisionProgress');const reviewSignature=JSON.stringify([j.id,j.state,j.shots]);if(this.reviewSignature!==reviewSignature){this.reviewSignature=reviewSignature;root.replaceChildren();for(const s of j.shots){const p=this.node('p',s.id+' · '+s.state+(s.video_stale?' · 视频过期':'')+' · '+(j.spec.revision.operation==='both'?['image','video']: [j.spec.revision.operation]).map(stage=>stage+'：'+(s[stage]?.state||'待处理')+' '+(s[stage]?.message||'')+' '+JSON.stringify(s[stage]?.progress||'')).join(' / '));if(s.video?.state==='complete'){const a=this.node('a',s.video_stale?'查看旧视频（不能合成）':'查看视频');a.href='/result/'+s.video.job_id+'/video';a.target='_blank';a.rel='noopener';p.append(a);}if(s.image?.state==='complete'){const a=this.node('a',' 查看首帧');a.href='/result/'+s.image.job_id+'/image';a.target='_blank';a.rel='noopener';p.append(a);}root.append(p);if(j.spec.revision.review_images){const spec=j.spec.shots.find(x=>x.id===s.id),card=this.node('details');card.className='shot';card.open=true;card.append(this.node('summary',s.id+' · '+(s.image?.state||'尚未生成')));if(s.image?.state==='complete'){const link=this.node('a');link.href='/result/'+s.image.job_id+'/image';link.target='_blank';link.rel='noopener';const im=this.node('img');im.src=link.href;im.alt=s.id+' 本版审核图';im.loading='lazy';im.style='max-width:512px;width:100%;height:auto';link.append(im);card.append(link);}card.append(this.node('pre',spec.image_prompt));const refs=this.node('div');refs.className='refs';for(const [i,r] of (spec.revision_refs||[]).entries()){const box=this.node('div'),im=this.node('img');im.src=r.kind==='kg'?'/api/mtv/reference?'+new URLSearchParams({id:r.id}):'/media/'+r.id+'/preview';im.alt='Image '+(i+1)+' '+r.name;box.append(im,this.node('small',im.alt));refs.append(box);}card.append(refs);root.append(card);}}}
 const done=j.state==='complete';$('revisionResult').hidden=!done;$('revisionDownload').hidden=!done;if(done){const url='/api/mtv/revisions/output?'+new URLSearchParams({id:j.id,kind:'video'});if($('revisionResult').getAttribute('src')!==url)$('revisionResult').src=url;$('revisionDownload').href=url;}this.buttons();
 },
 async init(){try{const state=await (await fetch('/api/state',{cache:'no-store'})).json();MTV.token=state.token;const catalog=await MTV.api('catalog');MTV.refs=catalog.references;const requested=new URLSearchParams(location.search).get('revision');if(requested&&!/^[a-f0-9]{32}$/.test(requested))throw Error('Invalid revision ID');if(requested)this.key='mtvSelectiveRevisionV1:revision:'+requested;const cached=JSON.parse(localStorage.getItem(this.key)||'null');if(cached){this.draft=cached.draft;this.current=cached.current;}if(requested)this.current=this.draft?.saved_id||requested;await this.list();if(requested&&!this.draft){await this.load('revision',requested);}else{await this.poll();this.render();}if(requested)([...$('revisionShots').children].find(card=>card.open)||$('revisionSection')).scrollIntoView();}catch(e){$('revisionError').textContent=e.message;}this.buttons();setInterval(()=>this.poll().catch(e=>{$('revisionError').textContent=e.message;}),3000);}
};
$('revisionLoadProduction').onclick=()=>REV.action(()=>REV.load('production',MTV.current));
$('revisionLoadVersion').onclick=()=>REV.action(()=>REV.load('revision',$('revisionHistory').value));
$('revisionRefreshList').onclick=()=>REV.action(()=>REV.list());
$('revisionUseResult').onclick=()=>REV.action(()=>REV.load('revision',REV.current));
$('revisionOperation').onchange=()=>{if(REV.draft){REV.draft.operation=$('revisionOperation').value;REV.changed();}};
$('revisionSave').onclick=()=>REV.action(()=>REV.save($('revisionOperation').value));
$('revisionRunImage').onclick=()=>REV.action(()=>REV.run('image'));
$('revisionRunVideo').onclick=()=>REV.action(()=>REV.run('video'));
$('revisionRunBoth').onclick=()=>REV.action(()=>REV.run('both'));
$('revisionRunRepair').onclick=()=>REV.action(()=>REV.run('repair'));
for(const [id,action] of [['revisionResume','resume'],['revisionRetry','retry'],['revisionPause','pause'],['revisionCancel','cancel'],['revisionAssemble','assemble']])$(id).onclick=()=>REV.action(()=>REV.control(action));
window.addEventListener('beforeunload',e=>{if(REV.draft?.dirty){e.preventDefault();e.returnValue='';}});

$('revisionAllImages').onclick=()=>REV.action(async()=>{if(!REV.draft?.review_images)throw Error('请先载入独立图片审核计划。');if(!REV.draft.shots.every(s=>s.selected)){for(const s of REV.draft.shots)s.selected=true;REV.changed();}REV.render();await REV.run('image');});

REV.init();

'use strict';
// Read-only discovery/load. Creating or starting jobs remains an explicit action elsewhere.

const VERSION_SONG={key:'mtvVersionSongV1',snapshot:null,sequence:0,
 async prepare(kind,id){return REV.api('song-context?'+new URLSearchParams({kind,id}));},
 apply(c,data){
  for(const [field,values] of [['audio',data.audio],['lyrics',data.lyrics],['translation',data.lyrics]])if(c[field]&&!values.includes(c[field]))throw Error('版本绑定文件不在目录列表：'+c[field]);
  $('folder').value=c.folder;MTV.options($('audio'),data.audio,'选择音频');MTV.options($('lyrics'),data.lyrics,'选择歌词');MTV.options($('translation'),data.lyrics.filter(x=>x.toLowerCase().endsWith('.txt')),'不加翻译');
  for(const field of ['audio','lyrics','translation'])$(field).value=c[field]||'';
  MTV.audio();$('songInfo').textContent='已恢复版本歌曲：'+c.directory+'\n音频：'+c.audio+'\n已绑定歌词/SRT：'+c.lyrics+'\n翻译：'+(c.translation||'不加翻译');
  $('timingStatus').textContent='使用版本保存的时序，不重新识别。SRT SHA-256：'+c.inputs.lyrics.sha256+'\n字幕 SHA-256：'+(c.captions.sha256||'未携带')+'\n人工审批哈希：'+(c.timing_approved||'无独立审批哈希；保留原 review_required='+String(c.captions.review_required));
 },
 async sync(c,remember=true){const seq=++this.sequence;const data=await MTV.api('song?'+new URLSearchParams({folder:c.folder}));if(seq!==this.sequence)throw Error('歌曲载入已被较新的请求替代');this.apply(c,data);this.snapshot=c;localStorage.setItem(this.key,JSON.stringify(c));if(remember)await MTV.api('song-timing/mtv-selection',{folder:c.folder,source_kind:c.source_kind,source_id:c.source_id});},
 async restore(){const c=JSON.parse(localStorage.getItem(this.key)||'null');if(!c)return;await this.sync(await this.prepare(c.source_kind,c.source_id),false);}
};
MTV.song=async function(){const folder=$('folder').value,seq=++VERSION_SONG.sequence;const data=await this.api('song?'+new URLSearchParams({folder}));if(seq!==VERSION_SONG.sequence||$('folder').value!==folder)return;const c=VERSION_SONG.snapshot;if(c&&c.folder===folder){VERSION_SONG.apply(c,data);return;}this.options($('audio'),data.audio,'选择音频');this.options($('lyrics'),data.lyrics,'选择歌词');this.options($('translation'),data.lyrics.filter(x=>x.toLowerCase().endsWith('.txt')),'不加翻译');$('songInfo').textContent=data.hold||`${data.audio.length} 个音频，${data.lyrics.length} 个歌词文件`;if(data.audio.length===1)$('audio').value=data.audio[0];if(data.lyrics.length===1)$('lyrics').value=data.lyrics[0];this.audio();};
const VERSIONS={rows:[],busy:false,selected:null,key:'mtvVersionSelectionV1',
 names:{'3df081408a1441f0a57faee1f5bf89d5':'蜀国21场景多样性版','fcb53ea5c8394fcbbf862bfdfe11ab48':'38镜头图片审核初稿','6fac84b5aa9b4cc28fe15afa9e009da8':'已停止图片批次（保留27张）'},
 label(r){const status=r.control==='pause'&&r.state==='failed'?'已停止／暂停标记（failed）':({draft:'草稿（draft）',paused:'已暂停（paused）',complete:'已完成（complete）',images_review:'图片待审核（images_review）'}[r.state]||r.state);return `${r.name} · ${r.kind==='revision'?'修订版本':r.kind==='production'?'制作记录':'已保存计划'} · ${new Date(r.created*1000).toLocaleString()} · ${r.shots}镜头 · ${status} · ${r.id.slice(0,8)}`;},
 async refresh(){
  const [revs,catalog,plans]=await Promise.all([REV.api('list'),MTV.api('catalog'),MTV.api('saved-plans')]);
  this.rows=[...revs.jobs.map(j=>({id:j.id,kind:'revision',folder:j.spec.folder,name:this.names[j.id]||j.spec.revision?.review_note?.split('：')[0]||'镜头修订',created:j.created,shots:j.spec.shots.length,state:j.state,control:j.control})),...catalog.jobs.filter(j=>j.spec?.shots?.length).map(j=>({id:j.id,kind:'production',folder:j.spec.folder,name:'制作记录',created:j.created,shots:j.spec.shots.length,state:j.state,control:j.control})),...plans.plans.map(j=>({...j,kind:'plan',name:this.names[j.id]||'已保存分镜计划',state:'complete'}))];
  const folder=$('folder').value||$('versionFolder').value||REV.job?.spec?.folder||MTV.draft?.folder||'';
  MTV.options($('versionFolder'),[...new Set([...catalog.projects,...this.rows.map(r=>r.folder)])]);$('versionFolder').value=folder;this.draw();
 },
 draw(){const rows=this.rows.filter(r=>r.folder===$('versionFolder').value).sort((a,b)=>b.created-a.created);const keep=$('versionChoice').value;MTV.options($('versionChoice'),rows.map(r=>({id:r.kind+':'+r.id,name:this.label(r)})),'选择已保存版本');if(rows.some(r=>r.kind+':'+r.id===keep))$('versionChoice').value=keep;this.describe();},
 describe(){const r=this.rows.find(r=>r.kind+':'+r.id===$('versionChoice').value);$('versionDetails').textContent=r?this.label(r)+'\n类型：'+r.kind+'；'+(r.kind==='plan'?'planID':r.kind==='revision'?'revisionID':'productionID')+'：'+r.id:'';$('versionLoad').disabled=this.busy||!r;},
 badge(){let x=this.selected;if(REV.draft&&x?.kind!=='plan'){x=this.rows.find(r=>r.id===(REV.draft.saved_id||REV.draft.source_id)&&r.kind===REV.draft.source_kind)||x;}if(!x){$('versionCurrent').textContent='尚未载入版本；选择后点击“载入此版本”。';return;}$('versionCurrent').textContent='当前编辑版本：'+this.label(x)+'\n'+x.kind+' ID：'+x.id+(REV.draft?.dirty&&x.kind!=='plan'?' · 有未保存修改':'')+'\n载入仅恢复编辑内容，不启动图片、视频或付费模型。';},
 async load(){const r=this.rows.find(r=>r.kind+':'+r.id===$('versionChoice').value);if(!r||this.busy||REV.busy||MTV.busy)return;this.busy=true;this.describe();$('versionMessage').textContent='正在载入…';try{
   if((REV.draft?.dirty||r.kind==='plan'&&MTV.draft)&&!confirm('当前存在编辑内容。继续载入会先在本机保留备份，再切换版本；取消则保留当前编辑。是否继续？')){$('versionMessage').textContent='已取消切换，当前修改保留。';return;}
   const context=await VERSION_SONG.prepare(r.kind,r.id);const backup={at:Date.now(),song:VERSION_SONG.snapshot,revision:{draft:REV.draft,current:REV.current,key:REV.key},plan:MTV.draft};localStorage.setItem('mtvVersionLoadBackupV1',JSON.stringify(backup));
   if(r.kind==='plan'){
    const j=await MTV.api('planning?'+new URLSearchParams({id:r.id}));if(j.state!=='complete'||!j.result?.shots)throw Error('该计划尚不可载入');
    MTV.draft=REV.clone(j.result);MTV.draft.saved_plan_id=j.id;MTV.key='mtvStudioDraftV1';MTV.save();await VERSION_SONG.sync(context);MTV.renderRefs();MTV.restorePlanningRefs();MTV.renderPlan();$('mtvProductionSection').scrollIntoView();
   }else{
    // Fetch and validate before replacing the previous browser draft.
    const j=await REV.api('source?'+new URLSearchParams({kind:r.kind,id:r.id}));if(['running','waiting','pausing','cancelling'].includes(j.state)||j.worker_alive)throw Error('该版本仍在运行；可查看记录，结束后再载入编辑。');
    await VERSION_SONG.sync(context);REV.key='mtvSelectiveRevisionV1';REV.draft={review_images:!!j.spec.revision?.review_images,source_kind:r.kind,source_id:j.id,source_spec_hash:j.spec_hash,operation:'image',dirty:false,shots:j.spec.shots.map((s,i)=>({id:s.id,start:s.start,end:s.end,selected:false,storyboard:s.storyboard?REV.clone(s.storyboard):undefined,image_prompt:s.image_prompt,prompt:s.prompt,image_model:s.image_model,references:REV.clone(j.editable_refs[s.id]),state:REV.clone(j.shots[i])}))};
    REV.current=r.kind==='revision'?j.id:null;REV.job=r.kind==='revision'?j:null;REV.persist();REV.render();if(REV.current)await REV.poll();else{$('revisionStatus').textContent='已载入制作记录供编辑；尚未另存修订。';$('revisionProgress').replaceChildren();}$('revisionSection').scrollIntoView();
   }
   this.selected=r;localStorage.setItem(this.key,JSON.stringify(r));history.replaceState(null,'',location.pathname);this.badge();$('versionMessage').textContent='已载入 '+r.name+'，未提交任何生成任务。';
  }catch(e){$('versionMessage').textContent=e.message||String(e);}finally{this.busy=false;this.describe();}
 },
 async init(){try{for(let i=0;i<100&&!MTV.initialized;i++)await new Promise(r=>setTimeout(r,100));if(!MTV.initialized)throw Error('歌曲页面尚未就绪，请刷新版本列表');await VERSION_SONG.restore();this.selected=JSON.parse(localStorage.getItem(this.key)||'null');await this.refresh();if(REV.draft&&this.selected?.kind!=='plan')this.selected=this.rows.find(r=>r.kind===REV.draft.source_kind&&r.id===REV.draft.source_id)||this.selected;this.badge();}catch(e){$('versionMessage').textContent=e.message;}}
};
$('versionFolder').onchange=()=>VERSIONS.draw();$('versionChoice').onchange=()=>VERSIONS.describe();$('versionLoad').onclick=()=>VERSIONS.load();$('versionRefresh').onclick=()=>VERSIONS.refresh().catch(e=>{$('versionMessage').textContent=e.message;});
const versionOriginalButtons=REV.buttons.bind(REV);REV.buttons=function(){versionOriginalButtons();VERSIONS.badge();};
// Existing init restores local drafts asynchronously; wait for it before showing the current label.
window.addEventListener('load',()=>setTimeout(()=>VERSIONS.init(),500));

const MAIN={busy:false,batch:null,
 changed(){MTV.draft.main_dirty=true;MTV.save();this.buttons();},
 buttons(){const ready=!!MTV.draft?.main_workflow;$('mainImages').disabled=!ready||this.busy;$('mainSave').disabled=!ready||this.busy;$('mainVideos').disabled=this.busy||this.batch?.state!=='images_review'||!!MTV.draft?.main_dirty;$('mainRetry').disabled=this.busy||this.batch?.state!=='failed';},
 render(){const d=MTV.draft;if(!d?.main_workflow)return;MTV.renderResolution();$('seed').value=d.seed;$('seed').disabled=true;$('providerCheck').closest('section').hidden=true;$('revisionSection').hidden=true;$('start').hidden=true;$('promotePlan').hidden=true;$('planNotice').textContent='主流程独立草稿 '+d.saved_plan_id+'；来源 '+d.main_source.kind+' '+d.main_source.id+'。先审核图片，再明确继续视频。';
  for(const id of ['imageSize','videoSize','outputSize','outputFit'])$(id).disabled=true;
  $('resolutionSummary').textContent+='（保留该版本已校验的画布；每镜图片模型可编辑）';const root=$('shots');root.replaceChildren();
  for(const s of d.shots){const card=REV.node('details');card.className='shot';card.open=false;card.append(REV.node('summary',s.id+' · '+s.start.toFixed(2)+'–'+s.end.toFixed(2)+'秒 · '+s.storyboard.cast+' · '+s.storyboard.setting.split('；')[0]));card.append(REV.node('p',s.lyric_basis),REV.node('pre',MTV.shotContractDescription(s)));const refs=REV.node('div');refs.className='refs';
   const draw=()=>{refs.replaceChildren();for(const [i,r] of s.revision_refs.entries()){const box=REV.node('div'),im=REV.node('img');im.src=r.kind==='kg'?'/api/mtv/reference?'+new URLSearchParams({id:r.id}):'/media/'+r.id+'/preview';im.alt='Image '+(i+1)+' '+r.name;box.append(im,REV.node('small',im.alt));for(const [label,delta] of [['前移',-1],['后移',1]]){const b=REV.node('button',label);b.type='button';b.disabled=i+delta<0||i+delta>=s.revision_refs.length;b.onclick=()=>{[s.revision_refs[i],s.revision_refs[i+delta]]=[s.revision_refs[i+delta],s.revision_refs[i]];sync();};box.append(b);}const remove=REV.node('button','移除此参考');remove.type='button';remove.onclick=()=>{s.revision_refs.splice(i,1);sync();};box.append(remove);refs.append(box);}};
   const sync=()=>{s.reference_ids=s.revision_refs.map(r=>r.id);s.storyboard.reference_bindings=s.revision_refs.map(r=>({reference_id:r.id,role:s.storyboard.reference_bindings.find(x=>x.reference_id===r.id)?.role||r.role||'参考'}));this.changed();draw();};draw();card.append(refs);
   const model=REV.node('select');MTV.options(model,['qwen','klein']);model.value=s.image_model;model.setAttribute('aria-label',s.id+' image_model');model.onchange=()=>{s.image_model=model.value;this.changed();};card.append(REV.node('label','图片模型'),model);
   for(const [field,label] of [['image_prompt','静态图片提示词'],['prompt','视频动作描述']]){const t=REV.node('textarea');t.value=s[field];t.setAttribute('aria-label',s.id+' '+field);t.oninput=()=>{s[field]=t.value;this.changed();};card.append(REV.node('label',label),t);}root.append(card);
  }this.buttons();
 },
 async action(fn){if(this.busy)return;this.busy=true;this.buttons();$('mainMessage').textContent='处理中…';try{await fn();}catch(e){$('mainMessage').textContent=e.message||String(e);}finally{this.busy=false;this.buttons();}},
 async save(){const j=await REV.api('main-save',{draft:MTV.draft});MTV.draft=j.result;MTV.draft.main_dirty=false;MTV.save();this.render();return j;},
 async images(){const response=await REV.api('main-images',{draft:MTV.draft});MTV.draft=response.plan.result;MTV.draft.main_dirty=false;MTV.draft.main_batch=response.batch.id;MTV.save();this.batch=response.batch;this.render();await this.poll();},
 async poll(){const id=MTV.draft?.main_batch;if(!id)return;const j=await REV.api('job?'+new URLSearchParams({id}));if(MTV.draft?.main_batch!==id)return;this.batch=j;const completed=j.shots.filter(s=>s.image?.state==='complete').length;$('mainMessage').textContent='主流程图片批次 '+j.id+' · '+j.state+' · '+completed+'/'+j.shots.length+' 图片完成\n'+(j.error||j.message||'')+(j.state==='images_review'?'\n已停止在图片审核；点击“图片已审核，继续生成视频”才会继续。':'');
  const signature=JSON.stringify([j.id,j.state,j.shots]);if(signature!==this.signature){this.signature=signature;const root=$('mainResults');root.replaceChildren();for(const st of j.shots){const row=REV.node('details');row.append(REV.node('summary',st.id+' · '+(st.image?.state||'待生成')));if(st.image?.state==='complete'){const a=REV.node('a'),im=REV.node('img');a.href='/result/'+st.image.job_id+'/image';a.target='_blank';a.rel='noopener';im.src=a.href;im.loading='lazy';im.style='max-width:512px;width:100%';a.append(im);row.append(a);}row.append(REV.node('pre',j.spec.shots.find(s=>s.id===st.id).image_prompt));root.append(row);}}this.buttons();
 }
};
const originalMainRender=MTV.renderPlan.bind(MTV);MTV.renderPlan=function(){if(this.draft?.main_workflow)MAIN.render();else{originalMainRender();$('seed').disabled=false;$('providerCheck').closest('section').hidden=false;$('revisionSection').hidden=false;$('start').hidden=false;$('promotePlan').hidden=false;} };
const previousVersionBadge=VERSIONS.badge.bind(VERSIONS);VERSIONS.badge=function(){if(MTV.draft?.main_workflow){$('versionCurrent').textContent='当前主流程草稿：'+MTV.draft.saved_plan_id+'\n来源：'+(this.selected?.name||'已保存版本')+' · '+MTV.draft.main_source.kind+' '+MTV.draft.main_source.id+(MTV.draft.main_dirty?' · 有未保存修改':'');}else previousVersionBadge();};
VERSIONS.load=async function(){const r=this.rows.find(r=>r.kind+':'+r.id===$('versionChoice').value);if(!r||this.busy)return;this.busy=true;this.describe();try{
 if((MTV.draft?.main_dirty||REV.draft?.dirty)&&!confirm('存在未保存修改。备份后载入主流程？取消会保留当前编辑。'))return;
 localStorage.setItem('mtvVersionLoadBackupV1',JSON.stringify({at:Date.now(),plan:MTV.draft,revision:{draft:REV.draft,current:REV.current}}));
 const j=await REV.api('main-load',{kind:r.kind,id:r.id});const c=await VERSION_SONG.prepare('plan',j.id);await VERSION_SONG.sync(c);MTV.key='mtvStudioDraftV1';MTV.draft=j.result;MTV.draft.saved_plan_id=j.id;MTV.draft.main_dirty=false;if(r.kind==='revision'){const batch=await REV.api('job?'+new URLSearchParams({id:r.id}));if(['image','video'].includes(batch.spec.revision?.operation))MTV.draft.main_batch=batch.id;}MAIN.batch=null;MAIN.signature=null;$('mainResults').replaceChildren();MTV.save();
 REV.current=null;REV.job=null;this.selected={...r,kind:'plan',id:j.id};localStorage.setItem(this.key,JSON.stringify(this.selected));history.replaceState(null,'',location.pathname);MTV.renderPlan();this.badge();$('versionMessage').textContent='已从头载入主流程：歌曲与全部分镜已就绪。下一步可直接生成全部图片供审核。';$('versionBrowser').scrollIntoView();MAIN.buttons();await MAIN.poll();
 }catch(e){$('versionMessage').textContent=e.message||String(e);}finally{this.busy=false;this.describe();}};
$('mainImages').onclick=()=>MAIN.action(()=>MAIN.images());$('mainSave').onclick=()=>MAIN.action(async()=>{await MAIN.save();VERSIONS.badge();$('mainMessage').textContent='已另存主草稿，未生成。';});
$('mainVideos').onclick=()=>MAIN.action(async()=>{const j=await REV.api('main-videos',{batch_id:MAIN.batch.id});MTV.draft.main_batch=j.id;MTV.save();await MAIN.poll();});
$('mainRetry').onclick=()=>MAIN.action(async()=>{await REV.api('control',{id:MAIN.batch.id,action:'retry'});await MAIN.poll();});
window.addEventListener('load',()=>setTimeout(()=>{if(MTV.draft?.main_workflow){MAIN.render();VERSIONS.badge();MAIN.poll().catch(e=>{$('mainMessage').textContent=e.message;});}},1200));
setInterval(()=>MAIN.poll().catch(e=>{$('mainMessage').textContent=e.message;}),3000);

VERSIONS.names["4ebb7153476807243f02fcf0a9824bf8"]="214年六人群像·21场景版";

VERSIONS.names["b051da7a179712502f4d182c20b878ab"]="214\u5e74\u516d\u4eba\u7fa4\u50cf\u00b721\u573a\u666f\u7248";

VERSIONS.names["9fa88925937b7b2831115a6ef5160613"]="214\u5e74\u516d\u4eba\u7fa4\u50cf\u00b7\u56fe\u7247\u5ba1\u6838\u6279\u6b21";

VERSIONS.names["e305af28b8d48ffa9f94217a2aa32fca"]="214\u6210\u90fd\u00b7\u5b89\u6c11\u6cbb\u8700\u00b7\u4eba\u7269\u552f\u4e00\u7248";

VERSIONS.names["5d06fb7ea7bacb15f73e5d54266136b1"]="214\u6210\u90fd\u00b7\u5b89\u6c11\u6cbb\u8700\u00b7\u4eba\u7269\u552f\u4e00\u7248\u00b7\u56fe\u7247\u5ba1\u6838";

VERSIONS.names["7f6e37b90e370576cae747be3f29fab1"]="214\u6210\u90fd\u00b7\u5b89\u6c11\u6cbb\u8700\u00b7\u4eba\u7269\u552f\u4e00\u7ec8\u5ba1\u7248";

VERSIONS.names["4585ee605d91f78bd1b8930f342f6cdd"]="214\u6210\u90fd\u00b7\u5b89\u6c11\u6cbb\u8700\u00b7\u4eba\u7269\u552f\u4e00\u7ec8\u5ba1\u7248\u00b7\u56fe\u7247\u5ba1\u6838";

/* Explicit reviewed-image video action. No automatic generation. */
(() => {
 const panel=document.createElement('section');panel.id='videoReviewPanel';
 panel.innerHTML='<h2>图片审核完成后 · 生成视频</h2><p id="videoBatchInfo"></p><label><input id="videoReviewAck" type="checkbox"> 我已逐张审核这批图片，确认使用它们生成视频</label><p id="videoActionReason" role="status"></p><p id="videoActionError" role="alert" style="color:#ffadad;white-space:pre-wrap"></p>';
 $('mainResults').before(panel);const button=$('mainVideos');panel.append(button);button.style.cssText='background:#287f62;font-size:18px;padding:14px 22px';
 const videoRetry=document.createElement('button');videoRetry.id='videoRetryOwned';videoRetry.type='button';videoRetry.textContent='重试失败的视频批次（复用38张图片）';panel.append(videoRetry);
 const link=document.createElement('a');link.href='#videoReviewPanel';link.textContent='查看图片审核状态 / 继续生成视频';link.style.cssText='display:inline-block;margin:12px;font-size:17px';$('mainControls').prepend(link);
 const canonical=v=>JSON.stringify(v,(_,x)=>x&&typeof x==='object'&&!Array.isArray(x)?Object.fromEntries(Object.keys(x).sort().map(k=>[k,x[k]])):x);
 const shot=s=>({id:s.id,start:s.start,end:s.end,frames:s.frames,image_prompt:s.image_prompt,prompt:s.prompt,image_model:s.image_model,refs:(s.revision_refs||[]).map(r=>({kind:r.kind,id:r.id,version:r.version,sha256:r.sha256}))});
 const matches=(d,j)=>canonical(d.source_inputs)===canonical(j.spec.inputs)&&canonical(d.render_settings)===canonical(j.spec.render_settings)&&canonical(d.shots.map(shot))===canonical(j.spec.shots.map(shot));
 const activeStates=new Set(['running','waiting','queued','preparing','submitting','uncertain','pausing','cancelling','recovering']);
 const state={checked:false,checking:false,active:[],error:'',key:null};
 function sync(){
  const d=MTV.draft,j=MAIN.batch,id=d?.main_batch;
  const key=(d?.saved_plan_id||'')+':'+(id||'');if(state.key!==key){state.key=key;$('videoReviewAck').checked=false;$('videoActionError').textContent='';}
  const count=j?.shots?.filter(s=>s.image?.state==='complete'&&s.frame_pin).length||0,total=j?.shots?.length||38;
  button.textContent=`使用这${total}张图片生成视频`;
  $('videoBatchInfo').textContent=j?`批次 ${j.id} · ${j.state} · ${count}/${total} 张图片已保存`:'尚未连接已完成的图片批次。';
  let reason='';
  if(MAIN.busy||state.checking)reason='正在核对状态或处理请求，请稍候。';
  else if(!d?.main_workflow)reason='请先在顶部选择图片审核版本并点击“载入此版本”。';
  else if(d.main_dirty)reason='当前草稿有修改，尚未对应到已审核图片。请保存并生成改动图片，或重新载入原审核版本。';
  else if(!j||j.id!==id)reason='尚未连接匹配的图片批次；请点击“重新检查状态”，或载入名称带“图片审核”的版本。';
  else if(j.spec.revision?.operation==='video')reason='视频任务已创建：'+j.id+'（'+j.state+'）。不会重复提交；视频完成后合成仍需单独操作。';
  else if(j.state!=='images_review')reason='当前批次状态为 '+j.state+'，需要全部图片完成并进入 images_review 后继续。';
  else if(count!==total)reason='图片或来源记录不完整，暂不能继续。';
  else if(!state.checked||state.error)reason='无法确认并发任务状态：'+(state.error||'请重新检查。');
  else if(state.active.length)reason='存在活动任务：'+state.active.map(x=>x.id+' ('+x.state+')').join('，')+'。请等待完成；不会中断其他任务。';
  else if(!$('videoReviewAck').checked)reason='请先勾选上方“我已逐张审核这批图片”。';
  else reason='可以继续：只使用这些已保存图片生成视频片段，不重画图片，不自动合成整首 MV。';
  button.disabled=reason.indexOf('可以继续：')!==0;button.title=reason;$('videoActionReason').textContent=reason;
  const failedVideo=j?.spec.revision?.operation==='video'&&j.state==='failed';videoRetry.hidden=!failedVideo;
  videoRetry.disabled=!failedVideo||MAIN.busy||state.checking||!!d?.main_dirty||!state.checked||!!state.error||state.active.length>0||!$('videoReviewAck').checked;
  if(failedVideo)$('videoActionReason').textContent='视频批次失败：'+(j.error||j.message||'未知原因')+'。'+(!$('videoReviewAck').checked?'先勾选图片审核确认，再点击“重试失败的视频批次”；不会重画图片。':videoRetry.disabled?'当前不可重试：'+reason:'可显式重试该失败批次；复用已保存图片，已完成视频不会重做。');
 }
 const oldButtons=MAIN.buttons.bind(MAIN);MAIN.buttons=function(){oldButtons();sync();};
 function refresh(){
  if(state.pending)return state.pending.then(()=>state.checkedDraft!==MTV.draft?refresh():undefined);
  state.pending=refreshOnce().finally(()=>{state.pending=null;});return state.pending;
 }
 async function refreshOnce(){
  if(state.checking)return;state.checking=true;sync();const draft=MTV.draft;
  try{
   const [revisions,studio,catalog]=await Promise.all([REV.api('list'),fetch('/api/state').then(r=>{if(!r.ok)throw Error('Studio status '+r.status);return r.json();}),MTV.api('catalog')]);
   if(MTV.draft!==draft)return;
   state.checkedDraft=draft;
   state.active=[...revisions.jobs,...studio.jobs,...catalog.jobs].filter(j=>activeStates.has(j.state)).map(j=>({id:j.id,state:j.state}));state.checked=true;state.error='';
   if(draft?.main_workflow&&!draft.main_batch&&!draft.main_dirty){
    const candidates=revisions.jobs.filter(j=>j.state==='images_review'&&j.spec.revision?.operation==='image'&&matches(draft,j)).sort((a,b)=>b.created-a.created);
    if(candidates.length){draft.main_batch=candidates[0].id;MTV.save();MAIN.batch=candidates[0];MAIN.signature=null;}
   }
   if(draft?.main_batch)await MAIN.poll();
  }catch(e){state.checkedDraft=draft;state.checked=false;state.error=e.message||String(e);}
  finally{state.checking=false;sync();}
 }
 const retry=document.createElement('button');retry.type='button';retry.textContent='重新检查状态';retry.onclick=refresh;panel.append(retry);
 $('videoReviewAck').onchange=sync;
 button.onclick=()=>{
  sync();if(button.disabled||MAIN.busy)return;
  const id=MAIN.batch.id;
  MAIN.action(async()=>{
   await refresh();
   if(MTV.draft?.main_batch!==id||MAIN.batch?.state!=='images_review'||MTV.draft.main_dirty||!$('videoReviewAck').checked)throw Error('版本或审核状态已变化，请重新核对。');
   if(!state.checked||state.error)throw Error('无法核对任务状态：'+(state.error||'请重新检查'));
   if(state.active.length)throw Error('存在活动任务：'+state.active.map(x=>x.id+' ('+x.state+')').join('，'));
   try{
    const j=await REV.api('main-videos',{batch_id:id});MTV.draft.main_batch=j.id;MTV.save();MAIN.batch=j;$('videoReviewAck').checked=false;await MAIN.poll();
   }catch(e){$('videoActionError').textContent='未能启动视频：'+(e.message||String(e));throw e;}
  });
 };
 videoRetry.onclick=()=>{
  sync();if(videoRetry.disabled||MAIN.busy)return;const id=MAIN.batch.id;
  MAIN.action(async()=>{await refresh();if(MTV.draft?.main_batch!==id||MAIN.batch?.state!=='failed'||MAIN.batch?.spec.revision?.operation!=='video'||MTV.draft.main_dirty||!$('videoReviewAck').checked)throw Error('重试对象或审核状态已变化。');if(!state.checked||state.error||state.active.length)throw Error('任务状态不允许重试；请重新检查。');try{await REV.api('control',{id,action:'retry'});await MAIN.poll();}catch(e){$('videoActionError').textContent='重试未启动：'+(e.message||String(e));throw e;}});
 };
 const oldLoad=VERSIONS.load.bind(VERSIONS);VERSIONS.load=async function(){await oldLoad();state.checked=false;await refresh();};
 MAIN.videoActionRefresh=refresh;
 window.addEventListener('load',()=>setTimeout(refresh,2800));setInterval(()=>{if(!MAIN.busy)refresh();},15000);sync();
})();

VERSIONS.names["962a092d8db9eae3db7035d4f1768094"]="214\u6210\u90fd\u00b7\u5b89\u6c11\u6cbb\u8700\u00b7\u89c6\u9891\u751f\u6210\u6279\u6b21";

/* Read-only revision progress in the normal main workflow. Never submits jobs. */
(() => {
 const section=$('mtvProgressSection'),panel=REV.node('div');panel.id='batchProgressPanel';
 const label=REV.node('label','当前图片 / 视频批次（只读）'),select=REV.node('select');select.id='batchProgressChoice';label.append(select);
 const status=REV.node('p');status.id='batchProgressStatus';status.setAttribute('role','status');
 const error=REV.node('p');error.id='batchProgressError';error.setAttribute('role','alert');error.style.color='#ffadad';
 const rows=REV.node('div');rows.id='batchProgressRows';
 panel.append(label,status,error,rows);section.querySelector('h2').after(panel);
 const legacy=REV.node('details'),summary=REV.node('summary','其他制作历史与操作（不代表上方批次）');legacy.append(summary);
 for(const node of [...section.children])if(node!==panel&&node.tagName!=='H2')legacy.append(node);
 section.append(legacy);
 let selected=null,manual=false,inflight=false,signature=null,catalogAt=0;
 const valid=id=>typeof id==='string'&&/^[a-f0-9]{32}$/.test(id);
 let query=new URLSearchParams(location.search).get('revision');
 function target(){return manual?selected:valid(query)?query:valid(MTV.draft?.main_batch)?MTV.draft.main_batch:valid(REV.current)?REV.current:selected;}
 const complete=s=>!s.video_stale&&s.video?.state==='complete'&&!!s.clip_pin&&s.clip_pin.id===s.video.job_id;
 const names={complete:'已完成',running:'生成中',queued:'排队中',preparing:'准备中',failed:'失败',cancelled:'已取消',recovering:'恢复核对中'};
 function draw(j){
  const count=j.shots.filter(complete).length,images=j.shots.filter(s=>s.image?.state==='complete'&&s.frame_pin).length;
  status.textContent=`${VERSIONS.names[j.id]||j.spec.folder} · ${j.id}\n视频完成 ${count}/${j.shots.length} · 图片完成 ${images}/${j.shots.length}\n批次状态：${j.state} · ${j.message||''} · 每3秒自动刷新`;
  status.style.whiteSpace='pre-wrap';error.textContent=j.error||'';
  const sig=JSON.stringify([j.id,j.shots.map(s=>[s.id,s.state,s.image,s.video,s.video_stale,s.clip_pin?.id])]);if(sig===signature)return;signature=sig;rows.replaceChildren();
  for(const s of j.shots){
   const row=REV.node('div');row.className='shot';row.dataset.shot=s.id;
   const v=s.video||{},imageDone=s.image?.state==='complete'&&!!s.frame_pin;
   const videoState=complete(s)?'已完成':v.state&&v.state!=='complete'?(names[v.state]||v.state):'待生成';
   row.append(REV.node('h3',s.id),REV.node('p',`图片：${imageDone?'已完成':names[s.image?.state]||'待生成'} · 视频：${videoState}`));
   if(v.state&&v.state!=='complete'){row.append(REV.node('p',(v.message||'')+(v.progress?` · 当前节点进度 ${v.progress.value}/${v.progress.max}`:'')));}
   if(s.video_stale)row.append(REV.node('small','旧视频已过期，不计入本版完成数。'));
   if(v.error||s.image?.error){const e=REV.node('p',v.error||s.image.error);e.style.color='#ffadad';row.append(e);}
   for(const [ok,text,id,type] of [[complete(s),'查看视频',v.job_id,'video'],[imageDone,'查看首帧',s.image?.job_id,'image']])if(ok&&valid(id)){const a=REV.node('a',text);a.href='/result/'+id+'/'+type;a.target='_blank';a.rel='noopener';a.style.marginRight='20px';row.append(a);}
   rows.append(row);
  }
 }
 async function poll(){
  if(inflight||!MTV.token)return;inflight=true;
  try{
   if(Date.now()-catalogAt>15000){const d=await REV.api('list');catalogAt=Date.now();const jobs=[...d.jobs].filter(j=>!$('folder').value||j.spec.folder===$('folder').value).sort((a,b)=>b.created-a.created);select.replaceChildren(REV.node('option','选择只读进度批次'));select.firstChild.value='';for(const j of jobs){const o=REV.node('option',(VERSIONS.names[j.id]||j.spec.folder)+' · '+j.spec.revision.operation+' · '+j.id.slice(0,8));o.value=j.id;select.append(o);}
    if(!target()){const saved=localStorage.getItem('mtvReadOnlyBatch');selected=jobs.some(j=>j.id===saved)?saved:jobs.find(j=>j.state==='running'&&j.spec.revision.operation==='video')?.id||null;}
   }
   const id=target();select.value=id||'';if(!valid(id)){status.textContent='选择批次查看图片与视频的独立状态；这里不会启动生成。';rows.replaceChildren();signature=null;return;}
   const j=await REV.api('job?'+new URLSearchParams({id}));if(id!==target())return;draw(j);
  }catch(e){error.textContent='进度读取失败，将自动重试：'+e.message;}finally{inflight=false;}
 }
 select.onchange=()=>{manual=true;selected=select.value;localStorage.setItem('mtvReadOnlyBatch',selected);signature=null;poll();};
 const oldLoad=VERSIONS.load.bind(VERSIONS);VERSIONS.load=async function(){await oldLoad();manual=false;selected=null;signature=null;await poll();};
 // A running source is valid for read-only viewing; do not invoke edit-source loading.
 if(valid(query)){const oldLoadRevision=REV.load.bind(REV);REV.load=async function(kind,id){if(kind==='revision'&&id===query){REV.current=id;await poll();section.scrollIntoView();return;}return oldLoadRevision(kind,id);};}
 window.addEventListener('load',()=>setTimeout(poll,1500));setInterval(poll,3000);
 window.MTV_BATCH_PROGRESS={poll,complete,target,reset(){selected=null;manual=false;query=null;signature=null;catalogAt=0;localStorage.removeItem('mtvReadOnlyBatch');rows.replaceChildren();select.replaceChildren();status.textContent='';}};
})();

// SONG_CONTEXT_FIX: keep manual source selection separate from version restoration.
const SONG_CONTEXT={key:'mtvSongSelectionV2',folder:null,loading:false,
 backup(){if(!MTV.draft&&!REV.draft&&!$('direction').value&&!$('shotJson').value)return;localStorage.setItem('mtvSongSwitchBackupV2',JSON.stringify({at:Date.now(),plan:MTV.draft,revision:{draft:REV.draft,current:REV.current},song:VERSION_SONG.snapshot,direction:$('direction').value,shotJson:$('shotJson').value}));},
 clear(){
  this.backup();VERSION_SONG.sequence++;VERSION_SONG.snapshot=null;
  if(window.MTV_BATCH_PROGRESS?.reset)window.MTV_BATCH_PROGRESS.reset();
  for(const key of [VERSION_SONG.key,VERSIONS.key,MTV.key,'mtvPlanningJob','mtvAppliedPlanning','mtvPlanningApplyGuard','mtvStudioJob',REV.key])localStorage.removeItem(key);
  MTV.draft=null;MTV.current=null;MTV.planningCurrent=null;MTV.planningResult=null;MTV.timingId=null;MTV.timingReady=false;
  REV.draft=null;REV.current=null;REV.job=null;MAIN.batch=null;MAIN.signature=null;VERSIONS.selected=null;
  for(const id of ['audio','lyrics','translation'])MTV.options($(id),[]);
  for(const id of ['shots','shotStatus','mainResults','revisionShots','revisionProgress','refPreview'])$(id).replaceChildren();
  for(const id of ['direction','shotJson','filter'])$(id).value='';
  for(const id of ['songInfo','status','timingStatus','planningStatus','planningPreview','planningError','planNotice','cueReview','revisionStatus','revisionSource','mainMessage','versionCurrent'])$(id).textContent='';
  for(const o of $('referenceSelect').options)o.selected=false;
  for(const id of ['providerConsent','reviewAck','hdAck','translationAck','videoReviewAck'])if($(id))$(id).checked=false;
  $('applySemantic').disabled=true;
  for(const id of ['songPreview','result','revisionResult']){$(id).pause();$(id).removeAttribute('src');$(id).load();}
  for(const id of ['result','revisionResult','download','revisionDownload','captions'])$(id).hidden=true;
  MTV.renderPlan();MTV.buttons();REV.buttons();MAIN.buttons();
 },
 persist(){if(this.loading)return;localStorage.setItem(this.key,JSON.stringify({folder:$('folder').value,audio:$('audio').value,lyrics:$('lyrics').value,translation:$('translation').value}));},
 async change(folder,restore=null){
  const previous=this.folder||VERSION_SONG.snapshot?.folder||MTV.draft?.folder||'';
  if(MTV.busy||MAIN.busy||REV.busy||VERSIONS.busy){$('folder').value=previous;return;}
  if((MTV.draft||REV.draft?.dirty)&&!restore&&!confirm('切换歌曲将备份当前草稿，并清除当前页面的旧歌曲绑定。继续？')){$('folder').value=previous;return;}
  this.clear();this.folder=folder;$('folder').value=folder;history.replaceState(null,'',location.pathname);if(![...$('versionFolder').options].some(o=>o.value===folder)){const o=document.createElement('option');o.value=folder;o.textContent=folder;$('versionFolder').append(o);}$('versionFolder').value=folder;VERSIONS.draw();this.loading=true;
  const seq=VERSION_SONG.sequence;
  // Persist the new folder immediately so an interrupted load cannot restore another song.
  localStorage.setItem(this.key,JSON.stringify({folder}));
  try{if(folder)await MTV.song(restore);if(seq!==VERSION_SONG.sequence)return;this.loading=false;this.persist();}
  catch(e){if(seq===VERSION_SONG.sequence)MTV.error(e);}
  finally{if(seq===VERSION_SONG.sequence){this.loading=false;MTV.buttons();MAIN.buttons();}}
 },
 matches(d){return !!d&&d.folder===$('folder').value&&d.audio===$('audio').value&&d.lyrics===$('lyrics').value&&(d.translation||'')===($('translation').value||'');},
 assert(d){if(this.loading||!this.matches(d))throw Error('歌曲选择与草稿不一致；已阻止提交。请读取当前歌曲并重新载入对应分镜。');}
};
MTV.song=async function(restore=null){
 const folder=$('folder').value,seq=VERSION_SONG.sequence;
 const data=await this.api('song?'+new URLSearchParams({folder}));
 if(seq!==VERSION_SONG.sequence||$('folder').value!==folder)return;
 const c=VERSION_SONG.snapshot;
 if(c&&c.folder===folder&&!localStorage.getItem(SONG_CONTEXT.key)){VERSION_SONG.apply(c,data);SONG_CONTEXT.folder=folder;return;}
 this.options($('audio'),data.audio,'选择音频');this.options($('lyrics'),data.lyrics,'选择歌词');this.options($('translation'),data.lyrics.filter(x=>x.toLowerCase().endsWith('.txt')),'不加翻译');
 const saved=restore?.folder===folder?restore:null;
 $('audio').value=data.default_audio||(data.audio.includes(saved?.audio)?saved.audio:data.audio.length===1?data.audio[0]:'');
 $('lyrics').value=data.lyrics.includes(saved?.lyrics)?saved.lyrics:data.default_lyrics||'';
 $('translation').value=data.lyrics.includes(saved?.translation)?saved.translation:'';
 SONG_CONTEXT.folder=folder;this.audio();
 $('songInfo').textContent=(data.hold||'')+'\n当前歌曲：'+folder+'\n音频：'+($('audio').value||'请选择')+'\n歌词：'+($('lyrics').value||'请选择')+(data.audio_locked?'\n使用此歌曲 render-audio.txt 指定的正式音源。':'')+'\n字幕时序仍需审核；未自动批准。';
};
const originalSourceRestore=VERSION_SONG.restore.bind(VERSION_SONG);
VERSION_SONG.restore=async function(){
 const saved=JSON.parse(localStorage.getItem(SONG_CONTEXT.key)||'null');
 if(saved&&!MTV.reviewId){
  if(MTV.draft?.folder===saved.folder&&MTV.draft.audio===saved.audio&&MTV.draft.lyrics===saved.lyrics&&(MTV.draft.translation||'')===(saved.translation||'')){
   this.snapshot=null;this.sequence++;await MTV.song(saved);
   if(SONG_CONTEXT.matches(MTV.draft)){SONG_CONTEXT.loading=false;MTV.renderPlan();return;}
  }
  await SONG_CONTEXT.change(saved.folder,saved);return;
 }
 const seq=this.sequence,c=JSON.parse(localStorage.getItem(this.key)||'null');
 if(!c)return;const fresh=await this.prepare(c.source_kind,c.source_id);
 if(seq!==this.sequence||localStorage.getItem(SONG_CONTEXT.key))return;
 await this.sync(fresh,false);SONG_CONTEXT.folder=fresh.folder;
};
const originalSourceSync=VERSION_SONG.sync.bind(VERSION_SONG);
VERSION_SONG.sync=async function(c,remember=true){await originalSourceSync(c,remember);localStorage.removeItem(SONG_CONTEXT.key);SONG_CONTEXT.folder=c.folder;};
$('folder').onchange=()=>SONG_CONTEXT.change($('folder').value);
$('loadSong').onclick=()=>SONG_CONTEXT.change($('folder').value);
for(const id of ['audio','lyrics','translation']){const old=$(id).onchange;$(id).onchange=()=>{old();SONG_CONTEXT.persist();};}
const originalSourceButtons=MTV.buttons.bind(MTV);
MTV.buttons=function(){originalSourceButtons();const d=this.draft;if(d&&!SONG_CONTEXT.loading&&!SONG_CONTEXT.matches(d)&&d.folder===$('folder').value){for(const [id,v] of [['audio',d.audio],['lyrics',d.lyrics],['translation',d.translation||'']])if([...$(id).options].some(o=>o.value===v))$(id).value=v;}const ok=!SONG_CONTEXT.loading&&SONG_CONTEXT.matches(d);if(!ok)$('start').disabled=true;const hint=$('submitStatus');const why=!this.token?'未连接本地 Studio：请刷新页面（Ctrl+F5）。':this.busy?'正在处理上一个操作，请稍候…':!d?'尚未载入分镜：在“载入已有分镜”或顶部“已保存版本”中选择分镜并载入。':(d.review_only||d.planning?.review_only)?'已修改尺寸（或这是审核用草稿）。请在下方“审核通过后创建独立生产版”中：① 勾选“我已审核全部镜头…”，② 改了高清尺寸时勾选“我理解高清显存适配…”，③ 选择“第二行翻译字幕”，然后点“审核通过，创建生产版”，本按钮即可使用。':SONG_CONTEXT.loading?'正在读取歌曲文件…':!ok?`上方“1 · 歌曲”的选择与当前分镜不一致。请选择 歌曲文件夹「${d.folder}」、音频「${d.audio}」、歌词「${d.lyrics}」。`:'';if(why)hint.textContent='无法开始：'+why;else if(hint.textContent.startsWith('无法开始：'))hint.textContent='';};
const originalSourceApi=MTV.api.bind(MTV);
MTV.api=async function(route,data){if(['start','revisions/main-images','revisions/main-save'].includes(route))SONG_CONTEXT.assert(data?.draft||data);return originalSourceApi(route,data);};
// Pending old job responses cannot repaint the new song's editor after a switch.

// Disable generation during source restoration and when an editor belongs to another song.
SONG_CONTEXT.loading=!!localStorage.getItem(SONG_CONTEXT.key);
const sourceMainButtons=MAIN.buttons.bind(MAIN);
MAIN.buttons=function(){sourceMainButtons();if(SONG_CONTEXT.loading||!SONG_CONTEXT.matches(MTV.draft))for(const id of ['mainImages','mainSave','mainVideos','mainRetry'])$(id).disabled=true;};
const sourceMainVideos=$('mainVideos').onclick;
$('mainVideos').onclick=()=>{try{SONG_CONTEXT.assert(MTV.draft);if(MAIN.batch?.spec?.folder!==$('folder').value)throw Error('图片批次属于另一首歌曲；已阻止提交。');return sourceMainVideos();}catch(e){MTV.error(e);}};
