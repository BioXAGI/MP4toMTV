const frameKey='frameEditDraftV1',frameFields=['startPrompt','startNegative','endPrompt','endNegative','resolution','steps','cfg','seed','endInputMode'];
$('endInputMode').value='derived';
let frameDraft=Studio.read(frameKey,{refs:[null,null,null],parent:null,startSelection:null,endSelection:null}),frameJobs=[];
for(const k of frameFields)if(frameDraft[k]!==undefined)$(k).value=frameDraft[k];
frameDraft.model=frameDraft.model==='klein'?'klein':'qwen';$('frameModel').value=frameDraft.model;Studio.model=frameDraft.model;
const modelSettingFields=['resolution','steps','cfg','seed'];
function modelSettings(){return Object.fromEntries(modelSettingFields.map(k=>[k,$(k).value]));}

function saveFrame(){for(const k of frameFields)frameDraft[k]=$(k).value;Studio.save(frameKey,frameDraft);}
const refreshRefs=[0,1,2].map(i=>Studio.card('references','Reference '+(i+1),i,i=>frameDraft.refs[i],(i,m)=>{frameDraft.refs[i]=m;saveFrame();}));
function activeFrameRefs(){return frameDraft.model==='klein'&&frameDraft.kleinTwoRefs?frameDraft.refs.slice(0,2):frameDraft.refs;}
function frameResult(which,j){$(which+'Result').hidden=!j;$(which+'Download').hidden=!j;$(which+'Path').textContent=j?j.output:'';if(j){$(which+'Result').src='/result/'+j.id+'/image';$(which+'Download').href='/result/'+j.id+'/image';}}
function frameUpdate(){frameJobs=Studio.jobs;
 if(Studio.current&&Studio.active.includes(Studio.current.state))frameDraft.pendingJob=Studio.current.id;
 const finished=frameJobs.find(j=>j.id===frameDraft.pendingJob&&j.state==='complete');
 if(finished){if(finished.parameters.stage==='start')frameDraft.startSelection=finished.id;else if(finished.parameters.parent_job===frameDraft.parent)frameDraft.endSelection=finished.id;delete frameDraft.pendingJob;}
 localStorage.setItem(frameKey,JSON.stringify(frameDraft));
const starts=frameJobs.filter(j=>j.state==='complete'&&j.parameters.stage==='start');if(!starts.some(j=>j.id===frameDraft.startSelection))frameDraft.startSelection=starts[0]?.id||null;Studio.options('startHistory',starts,frameDraft.startSelection);const start=starts.find(j=>j.id===frameDraft.startSelection);frameResult('start',start);$('useStart').disabled=!start||Studio.loading>0;
 $('syncEndStart').disabled=!start||frameDraft.parent===start.id||Studio.loading>0||Studio.busy;$('endBindingNotice').textContent=$('endInputMode').value==='current'?'Current uploads are the end image inputs; the selected saved start is used only for pairing and canvas size.':start&&frameDraft.parent!==start.id?'Selected start '+start.id.slice(0,8)+' is NOT the end input yet. Click Use currently selected start frame to update the end input.':'End input is bound to the selected start job. Replacing an uploaded reference does not regenerate a saved start image.';
 const parent=frameJobs.find(j=>j.id===frameDraft.parent&&j.state==='complete');const originals=$('endInputMode').value==='originals',currentRefs=$('endInputMode').value==='current',directRefs=originals||currentRefs;
 $('parentPreview').hidden=!parent||directRefs;$('endOriginalRefs').hidden=!parent||!directRefs;
 $('endModeInfo').textContent=currentRefs?'Uses the active current reference selections above. Replacing an image updates this end input. Full-image fit with black padding; no crop. Independent generation may change camera/layout.':originals?'Historical snapshot: uses the saved start job references. Replacing images above DOES NOT change these inputs; select Use current Reference 1 / 2 / 3 to use replacements. Full-image fit; no crop.':'Uses the saved start output as <image1> plus current Reference 2/3.';
 if(parent&&directRefs){const refs=currentRefs?activeFrameRefs().filter(Boolean):parent.parameters.references,box=$('endOriginalRefs'),signature=JSON.stringify([parent.id,currentRefs,refs.map(r=>r.id)]);if(box.dataset.parent!==signature){box.replaceChildren(...refs.map((ref,i)=>{const card=document.createElement('div'),label=document.createElement('p'),img=document.createElement('img');card.className='reference';label.textContent='<image'+(i+1)+'> · '+(currentRefs?'current ':'historical ')+(ref.name||ref.id);img.src=currentRefs?'/media/'+ref.id+'/frame-preview?width='+parent.parameters.width+'&height='+parent.parameters.height:'/result/'+parent.id+'/reference/'+(i+1);img.alt=(currentRefs?'Current end reference ':'Original start reference ')+(i+1);card.append(label,img);return card;}));box.dataset.parent=signature;}}
 if(parent){$('parentPreview').src='/result/'+parent.id+'/image';$('parentInfo').textContent=(currentRefs?'Pairing start job (not an image input): ':originals?'Original inputs from start job: ':'Actual end input: ')+parent.id+' · '+parent.parameters.width+' × '+parent.parameters.height+' (canvas matches selected start job)';}
 const ends=frameJobs.filter(j=>j.state==='complete'&&j.parameters.stage==='end'&&j.parameters.parent_job===frameDraft.parent);if(!ends.some(j=>j.id===frameDraft.endSelection))frameDraft.endSelection=ends[0]?.id||null;Studio.options('endHistory',ends,frameDraft.endSelection);const end=ends.find(j=>j.id===frameDraft.endSelection);frameResult('end',end);$('endResultMode').textContent=end?'Displayed end result input mode: '+(end.parameters.end_input_mode==='current'?'current reference selections':end.parameters.end_input_mode==='originals'?'historical start references':'saved start image'):'';$('sendPair').hidden=!parent||!end;if(parent&&end)$('sendPair').href='/first-last?start='+parent.id+'&end='+end.id;
 const isKlein=frameDraft.model==='klein',pendingModel=$('frameModel').value!==frameDraft.model;
 const startCount=activeFrameRefs().filter(Boolean).length,endCount=parent?(originals?parent.parameters.references.length:currentRefs?startCount:1+activeFrameRefs().slice(1).filter(Boolean).length):0;
 $('modelInfo').textContent=isKlein?'FLUX.2 Klein 4B Base FP8 · exactly two ordered references. Image 1 is the scene/edit target; image 2 is the appearance reference. Use image 1 / image 2 in your own text. No prompt enhancer. Pose and identity preservation are not guaranteed.':'Qwen Image 2.1 INT8 · 1–3 references. Use <image1>, <image2>, <image3>. No hidden prompt changes.';
 $('samplingInfo').textContent=isKlein?'Euler / Flux2Scheduler, full denoise, native ordered ReferenceLatent conditioning on both CFG branches. Base defaults: 20 steps, CFG 5; not the distilled 4-step model. References are full-image fitted to the selected canvas. End canvas matches the paired start.':'Euler/simple, full denoise. Qwen baseline: 25 steps, CFG 1 (negative ignored at CFG 1). End canvas matches the paired start.';
 $('modelStatus').textContent=pendingModel?'Not applied. Apply restores saved settings, or first-use defaults: '+($('frameModel').value==='klein'?'1360 × 768, 20 steps, CFG 5, seed 42.':'1024 × 576, 25 steps, CFG 1, seed 42.')+' Prompts and images stay unchanged. No render starts.':'Applied: '+(isKlein?'Klein 4B Base':'Qwen 2.1')+' · '+$('steps').value+' steps · CFG '+$('cfg').value+' · seed '+$('seed').value+(isKlein?' · Requires exactly two references; no third reference is silently discarded.':'');
 $('loadTestedStart').disabled=isKlein;$('undoTestedStart').disabled=isKlein;
 $('applyFrameModel').disabled=Studio.busy||Studio.loading>0||Studio.submitting;
 $('useKleinTwo').hidden=!isKlein||!!frameDraft.kleinTwoRefs;
 $('useKleinTwo').disabled=!frameDraft.refs[0]||!frameDraft.refs[1]||Studio.loading>0||Studio.submitting;
 $('restoreKleinRefs').hidden=!isKlein||!frameDraft.kleinTwoRefs;
 $('kleinRefsInfo').textContent=isKlein?(frameDraft.kleinTwoRefs?'Explicit two-reference selection active: Reference 1 + 2 only. Reference 3 remains saved and is not sent. For derived end editing: saved start + Reference 2. Historical mode still uses the original job snapshot.':'Klein requires exactly two inputs. If you have three, click Use Reference 1 + 2 above to keep Reference 3 saved without sending it.') : '';
 function reason(stage){
  if(pendingModel)return 'Apply the selected model first using the Apply button above.';
  if(Studio.loading)return 'Wait for the reference image to finish loading.';
  if(Studio.submitting)return 'Submission in progress; wait to avoid a duplicate.';
  if(Studio.busy)return 'Another Studio job is active. Wait for it to finish.';
  if(!Studio.token)return 'Studio connection unavailable; reconnecting.';
  if(!Studio.ready)return 'Model/ComfyUI preflight is not ready. See the exact status under Progress.';
  if(stage==='end'&&!parent)return 'Select a saved start image, then click Use as end-frame input.';
  const count=stage==='start'?startCount:endCount;
  if(isKlein&&count!==2)return 'Klein needs exactly 2 references; this '+stage+' request currently has '+count+'. '+(stage==='end'&&originals?'Historical references are fixed. Choose current references or a two-reference start job.':'Use Reference 1 + 2 above to keep Reference 3 saved, or choose the missing reference.');
  if((stage==='start'||currentRefs)&&!frameDraft.refs[0])return 'Choose Reference 1.';
  if(!$(stage+'Prompt').value.trim())return 'Enter the '+stage+' positive prompt.';
  if($(stage+'Negative').value&&Number($('cfg').value)===1)return 'Negative text requires CFG above 1, or clear the negative text.';
  if(!isKlein&&(stage==='start'?$('resolution').value==='1360x768':parent.parameters.width%32||parent.parameters.height%32))return 'This canvas is incompatible with Qwen. Choose a Qwen canvas or use Klein.';
  return '';
 }
 for(const stage of ['start','end']){const why=reason(stage);$(stage+'RunReason').textContent=why||'Ready to create '+stage+' frame with '+(isKlein?'Klein':'Qwen')+'.';$('run'+(stage==='start'?'Start':'End')).disabled=!!why;}
}

for(const k of frameFields)$(k).oninput=()=>{saveFrame();frameUpdate();};
$('startHistory').onchange=()=>{frameDraft.startSelection=$('startHistory').value;saveFrame();frameUpdate();};$('endHistory').onchange=()=>{frameDraft.endSelection=$('endHistory').value;saveFrame();frameUpdate();};
$('useStart').onclick=()=>{const j=frameJobs.find(j=>j.id===frameDraft.startSelection&&j.state==='complete');if(!j)return;frameDraft.parent=j.id;frameDraft.endSelection=null;saveFrame();frameUpdate();};
function framePayload(stage){const parent=frameJobs.find(j=>j.id===frameDraft.parent);const size=stage==='end'?[parent.parameters.width,parent.parameters.height]:$('resolution').value.split('x').map(Number);return {model:frameDraft.model,stage,parent_job:stage==='end'?parent.id:null,...(stage==='end'?{end_input_mode:$('endInputMode').value}:{}),references:stage==='end'?($('endInputMode').value==='originals'?parent.parameters.references:$('endInputMode').value==='current'?activeFrameRefs().filter(Boolean):[{kind:'job',id:parent.id},...activeFrameRefs().slice(1).filter(Boolean)]):activeFrameRefs().filter(Boolean),prompt:$(stage+'Prompt').value,negative_prompt:$(stage+'Negative').value,width:size[0],height:size[1],steps:$('steps').value,cfg:$('cfg').value,seed:$('seed').value};}
$('runStart').onclick=()=>{if(!$('runStart').disabled)Studio.run(framePayload('start'));};$('runEnd').onclick=()=>{if(!$('runEnd').disabled)Studio.run(framePayload('end'));};
$('preset').onclick=async()=>{try{const p=await Studio.api('/api/frame/preset');frameDraft.presetBackup={startPrompt:$('startPrompt').value,endPrompt:$('endPrompt').value};$('startPrompt').value=p.start;$('endPrompt').value=p.end;$('undoPreset').hidden=false;saveFrame();frameUpdate();}catch(e){Studio.error(e);}};
$('undoPreset').hidden=!frameDraft.presetBackup;$('undoPreset').onclick=()=>{if(!frameDraft.presetBackup)return;for(const k of ['startPrompt','endPrompt'])$(k).value=frameDraft.presetBackup[k];delete frameDraft.presetBackup;$('undoPreset').hidden=true;saveFrame();frameUpdate();};
Studio.submitted=j=>{frameDraft.pendingJob=j.id;localStorage.setItem(frameKey,JSON.stringify(frameDraft));};
Studio.init('frame_edit',frameUpdate);

$('loadRequestedEnd').onclick=async()=>{try{const p=await Studio.api('/api/frame/preset');if(typeof p.requested_end!=='string')throw Error('Saved end prompt unavailable.');frameDraft.requestedEndBackup=$('endPrompt').value;$('endPrompt').value=p.requested_end;$('undoRequestedEnd').hidden=false;saveFrame();frameUpdate();}catch(e){Studio.error(e);}};
$('undoRequestedEnd').hidden=typeof frameDraft.requestedEndBackup!=='string';$('undoRequestedEnd').onclick=()=>{if(typeof frameDraft.requestedEndBackup!=='string')return;$('endPrompt').value=frameDraft.requestedEndBackup;delete frameDraft.requestedEndBackup;$('undoRequestedEnd').hidden=true;saveFrame();frameUpdate();};

const testedStartFields=['startPrompt','startNegative','resolution','steps','cfg','seed'];
function startSetupSnapshot(){return {refs:JSON.parse(JSON.stringify(frameDraft.refs)),...Object.fromEntries(testedStartFields.map(k=>[k,$(k).value]))};}
function applyStartSetup(p){frameDraft.refs=JSON.parse(JSON.stringify(p.refs));for(const k of testedStartFields)$(k).value=p[k];for(const refresh of refreshRefs)refresh();saveFrame();frameUpdate();}
$('undoTestedStart').hidden=!frameDraft.testedStartBackup;
$('loadTestedStart').onclick=async()=>{if(frameDraft.model==='klein'||Studio.loading||Studio.submitting||Studio.busy)return;Studio.loading++;frameUpdate();try{const p=(await Studio.api('/api/frame/preset')).tested_start;if(!p||!Array.isArray(p.refs)||p.refs.length!==3||!testedStartFields.every(k=>typeof p[k]==='string'))throw Error('Tested start setup unavailable.');if(!frameDraft.testedStartBackup)frameDraft.testedStartBackup=startSetupSnapshot();applyStartSetup(p);$('undoTestedStart').hidden=false;$('testedStartStatus').textContent='Loaded exact diagnostic 74c7fdcc setup: Guan Yu + woman with braids, red top and white skirt; 1024 × 576, 25 steps, CFG 1, seed 42. No render started. Matching may depend on the detailed appearance text; not a general Reference 2 guarantee.';}catch(e){Studio.error(e);}finally{Studio.loading--;frameUpdate();}};
$('undoTestedStart').onclick=()=>{if(Studio.loading||Studio.submitting||Studio.busy||!frameDraft.testedStartBackup)return;const previous=frameDraft.testedStartBackup;delete frameDraft.testedStartBackup;applyStartSetup(previous);$('undoTestedStart').hidden=true;$('testedStartStatus').textContent='Previous start setup restored. No render started.';};

$('syncEndStart').onclick=()=>{if(!$('syncEndStart').disabled)$('useStart').onclick();};

$('frameModel').onchange=()=>frameUpdate();
$('applyFrameModel').onclick=async()=>{
 if(Studio.busy||Studio.loading||Studio.submitting)return;
 const next=$('frameModel').value;if(!['qwen','klein'].includes(next))return;
 if(next===frameDraft.model)return;
 frameDraft.modelSettings=frameDraft.modelSettings||{};
 frameDraft.modelSettings[frameDraft.model]=modelSettings();
 const defaults=next==='klein'?{resolution:'1360x768',steps:'20',cfg:'5',seed:'42'}:{resolution:'1024x576',steps:'25',cfg:'1',seed:'42'};
 const settings=frameDraft.modelSettings[next]||defaults;
 frameDraft.model=next;Studio.model=next;Studio.ready=false;
 for(const k of modelSettingFields)$(k).value=settings[k];
 saveFrame();frameUpdate();await Studio.check();
};

$('useKleinTwo').onclick=()=>{if($('useKleinTwo').disabled)return;frameDraft.kleinTwoRefs=true;saveFrame();frameUpdate();};
$('restoreKleinRefs').onclick=()=>{frameDraft.kleinTwoRefs=false;saveFrame();frameUpdate();};
